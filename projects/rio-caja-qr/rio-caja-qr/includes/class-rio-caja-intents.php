<?php
/**
 * RÍO Caja QR · DEV-CAJA-01 · dominio de intentos de cobro (DEMO).
 *
 * Lógica pura sin dependencias de WordPress: importes en centavos (enteros, sin floats),
 * intento estable por pedido, idempotencia de creación, expiración, estados y
 * confirmación FICTICIA (solo invocable desde Rio_Caja_Fixture, nunca desde una ruta pública).
 *
 * El pedido se manipula solo a través de la API de WC_Order (get_meta/update_meta_data/save),
 * compatible con el almacenamiento clásico y con HPOS, sin SQL directo.
 *
 * @package RioCajaQr
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

/**
 * Conversión exacta de importes decimales a centavos.
 */
final class Rio_Caja_Money {

	const MAX_MINOR = 99999999999; // 999,999,999.99 MXN: tope defensivo.

	/**
	 * Convierte un importe decimal en texto ("1234.5", "1234.56", "1234") a centavos.
	 * Nunca usa floats: un importe con más de 2 decimales o en notación científica se rechaza.
	 *
	 * @param mixed $value Importe tal como lo entrega WooCommerce (texto o número).
	 * @return int|null Centavos, o null si el formato no es exacto.
	 */
	public static function to_minor( $value ) {
		if ( is_int( $value ) ) {
			$value = (string) $value;
		} elseif ( is_float( $value ) ) {
			// Si WooCommerce entrega un float, se toma su representación textual más corta
			// (json_encode, serialize_precision = -1) y se valida como texto: sin aritmética
			// de floats ni redondeo. "1234.5600001" o "1.0E+25" se rechazan abajo.
			if ( ! is_finite( $value ) ) {
				return null;
			}
			$value = json_encode( $value );
		}
		if ( ! is_string( $value ) ) {
			return null;
		}
		$value = trim( $value );
		if ( ! preg_match( '/^([0-9]{1,12})(?:\.([0-9]{1,2}))?$/', $value, $m ) ) {
			return null;
		}
		$cents = isset( $m[2] ) ? str_pad( $m[2], 2, '0' ) : '00';
		$digits = ltrim( $m[1] . $cents, '0' );
		$minor  = '' === $digits ? 0 : (int) $digits;
		if ( $minor > self::MAX_MINOR ) {
			return null;
		}
		return $minor;
	}

	/**
	 * Formatea centavos como "$1,234.56 MXN" sin floats.
	 *
	 * @param int $minor Centavos.
	 * @return string
	 */
	public static function format( $minor ) {
		if ( ! is_int( $minor ) || $minor < 0 ) {
			return '—';
		}
		$pesos = intdiv( $minor, 100 );
		$cents = $minor % 100;
		return '$' . number_format( $pesos, 0, '.', ',' ) . '.' . str_pad( (string) $cents, 2, '0', STR_PAD_LEFT ) . ' MXN';
	}
}

/**
 * Servicio de intentos de cobro DEMO almacenados en la meta del pedido.
 */
final class Rio_Caja_Intents {

	const META_KEY         = '_rio_caja_intent';
	const SCHEMA           = 'rio.caja.intent.v1';
	const CURRENCY         = 'MXN';
	const TTL_MIN          = 360;   // Mínimo observado en el cliente pey interno (expiration 0 o >= 360 s).
	const TTL_MAX          = 3600;
	const TTL_DEFAULT      = 900;
	const STATE_PENDING    = 'PENDING';
	const STATE_EXPIRED    = 'EXPIRED';
	const STATE_SUPERSEDED = 'SUPERSEDED';
	const STATE_CONFIRMED  = 'CONFIRMED_FIXTURE';
	const ID_PATTERN       = '/^rcq_[0-9a-f]{32}$/';
	const EVENT_PATTERN    = '/^[A-Za-z0-9_-]{8,64}$/';
	const MAX_EVENTS       = 20;

	/** @var callable */
	private $now;

	/** @var callable */
	private $random_hex;

	/** @var int */
	private $ttl;

	/**
	 * @param callable|null $now        Reloj: devuelve segundos Unix (int).
	 * @param callable|null $random_hex Generador: devuelve 32 caracteres hex.
	 * @param int           $ttl        Vigencia del intento en segundos (se acota a 360–3600).
	 */
	public function __construct( $now = null, $random_hex = null, $ttl = self::TTL_DEFAULT ) {
		$this->now        = is_callable( $now ) ? $now : static function () {
			return time();
		};
		$this->random_hex = is_callable( $random_hex ) ? $random_hex : static function () {
			return bin2hex( random_bytes( 16 ) );
		};
		$this->ttl        = self::clamp_ttl( $ttl );
	}

	/**
	 * @param mixed $ttl Valor de configuración.
	 * @return int
	 */
	public static function clamp_ttl( $ttl ) {
		$n = is_numeric( $ttl ) ? (int) $ttl : self::TTL_DEFAULT;
		if ( $n < self::TTL_MIN ) {
			return self::TTL_MIN;
		}
		if ( $n > self::TTL_MAX ) {
			return self::TTL_MAX;
		}
		return $n;
	}

	/**
	 * @return int
	 */
	public function ttl() {
		return $this->ttl;
	}

	/**
	 * Importe del pedido en centavos, derivado del servidor (total del pedido), nunca del navegador.
	 *
	 * @param object $order WC_Order.
	 * @return int|null
	 */
	public static function order_amount_minor( $order ) {
		return Rio_Caja_Money::to_minor( $order->get_total( 'edit' ) );
	}

	/**
	 * Lee el intento guardado. Devuelve ['ok'=>true,'intent'=>array|null] o error si está dañado.
	 *
	 * @param object $order WC_Order.
	 * @return array
	 */
	public function read( $order ) {
		$raw = $order->get_meta( self::META_KEY, true );
		if ( '' === $raw || null === $raw || false === $raw ) {
			return array( 'ok' => true, 'intent' => null );
		}
		$data = is_string( $raw ) ? json_decode( $raw, true ) : null;
		if ( ! self::is_valid_intent( $data ) || (int) $data['order_id'] !== (int) $order->get_id() ) {
			return self::fail( 'INTENT_CORRUPT' );
		}
		return array( 'ok' => true, 'intent' => $data );
	}

	/**
	 * Crea el intento o devuelve el vigente (idempotente).
	 *
	 * - Pendiente, vigente, mismo importe y moneda: se devuelve el mismo intento (created = false).
	 * - Pendiente con importe/moneda distintos: se marca SUPERSEDED y se crea uno nuevo.
	 * - Pendiente vencido: se marca EXPIRED y se crea uno nuevo.
	 * - Confirmado (fixture): se devuelve sin cambios; no se crea otro.
	 * - Meta dañada: falla cerrado (INTENT_CORRUPT), requiere revisión.
	 *
	 * @param object $order WC_Order.
	 * @return array
	 */
	public function create_or_get( $order ) {
		if ( self::CURRENCY !== $order->get_currency() ) {
			return self::fail( 'CURRENCY_UNSUPPORTED' );
		}
		$amount = self::order_amount_minor( $order );
		if ( null === $amount || $amount <= 0 ) {
			return self::fail( 'AMOUNT_INVALID' );
		}
		$current = $this->read( $order );
		if ( ! $current['ok'] ) {
			return $current;
		}
		$now      = (int) call_user_func( $this->now );
		$existing = $current['intent'];
		$history  = array();

		if ( null !== $existing ) {
			if ( self::STATE_CONFIRMED === $existing['state'] ) {
				return array( 'ok' => true, 'intent' => $existing, 'created' => false );
			}
			if ( self::STATE_PENDING === $existing['state'] ) {
				if ( $now >= $existing['expires_at'] ) {
					$history[] = array( 'id' => $existing['id'], 'state' => self::STATE_EXPIRED );
				} elseif ( $existing['amount_minor'] !== $amount || self::CURRENCY !== $existing['currency'] ) {
					$history[] = array( 'id' => $existing['id'], 'state' => self::STATE_SUPERSEDED );
				} else {
					return array( 'ok' => true, 'intent' => $existing, 'created' => false );
				}
			} else {
				$history[] = array( 'id' => $existing['id'], 'state' => $existing['state'] );
			}
			$history = array_slice( array_merge( $existing['history'], $history ), -self::MAX_EVENTS );
		}

		$hex = (string) call_user_func( $this->random_hex );
		$id  = 'rcq_' . $hex;
		if ( ! preg_match( self::ID_PATTERN, $id ) ) {
			return self::fail( 'ID_GENERATION_FAILED' );
		}
		$intent = array(
			'schema'       => self::SCHEMA,
			'id'           => $id,
			'order_id'     => (int) $order->get_id(),
			'amount_minor' => $amount,
			'currency'     => self::CURRENCY,
			'state'        => self::STATE_PENDING,
			'created_at'   => $now,
			'expires_at'   => $now + $this->ttl,
			'version'      => null === $existing ? 1 : $existing['version'] + 1,
			'events'       => array(),
			'history'      => $history,
		);
		$this->write( $order, $intent );
		return array( 'ok' => true, 'intent' => $intent, 'created' => true );
	}

	/**
	 * Marca como vencido un intento pendiente cuya vigencia terminó.
	 *
	 * @param object $order WC_Order.
	 * @return array
	 */
	public function expire_if_due( $order ) {
		$current = $this->read( $order );
		if ( ! $current['ok'] || null === $current['intent'] ) {
			return $current;
		}
		$intent = $current['intent'];
		if ( self::STATE_PENDING === $intent['state'] && (int) call_user_func( $this->now ) >= $intent['expires_at'] ) {
			$intent['state']    = self::STATE_EXPIRED;
			$intent['version'] += 1;
			$this->write( $order, $intent );
		}
		return array( 'ok' => true, 'intent' => $intent );
	}

	/**
	 * Confirmación FICTICIA. Solo la invoca Rio_Caja_Fixture (harness de pruebas).
	 * Nunca marca el pedido como pagado ni invoca el cierre de pago de WooCommerce.
	 *
	 * @param object $order        WC_Order.
	 * @param string $intent_id    ID del intento presentado.
	 * @param mixed  $amount_minor Importe presentado en centavos (int).
	 * @param string $currency     Moneda presentada.
	 * @param string $event_id     ID único del evento ficticio (antirreplay).
	 * @return array
	 */
	public function confirm_fixture( $order, $intent_id, $amount_minor, $currency, $event_id ) {
		if ( ! is_string( $event_id ) || ! preg_match( self::EVENT_PATTERN, $event_id ) ) {
			return self::fail( 'EVENT_INVALID' );
		}
		if ( ! is_string( $intent_id ) || ! preg_match( self::ID_PATTERN, $intent_id ) ) {
			return self::fail( 'INTENT_MISMATCH' );
		}
		$current = $this->read( $order );
		if ( ! $current['ok'] ) {
			return $current;
		}
		$intent = $current['intent'];
		if ( null === $intent || ! hash_equals( $intent['id'], $intent_id ) ) {
			return self::fail( 'INTENT_MISMATCH' ); // Pedido ajeno o intento desconocido.
		}
		$event_hash = hash( 'sha256', $event_id );
		if ( in_array( $event_hash, $intent['events'], true ) ) {
			return array( 'ok' => true, 'duplicate' => true, 'intent' => $intent ); // Replay: sin efectos.
		}
		if ( self::STATE_CONFIRMED === $intent['state'] ) {
			return self::fail( 'ALREADY_CONFIRMED_CONFLICT' );
		}
		if ( self::STATE_PENDING !== $intent['state'] ) {
			return self::fail( 'STATE_CONFLICT' );
		}
		if ( (int) call_user_func( $this->now ) >= $intent['expires_at'] ) {
			$intent['state']    = self::STATE_EXPIRED;
			$intent['version'] += 1;
			$this->write( $order, $intent );
			return self::fail( 'EXPIRED' );
		}
		if ( ! is_string( $currency ) || self::CURRENCY !== $currency || self::CURRENCY !== $order->get_currency() ) {
			return self::fail( 'CURRENCY_MISMATCH' );
		}
		if ( ! is_int( $amount_minor ) || $amount_minor !== $intent['amount_minor'] ) {
			return self::fail( 'AMOUNT_MISMATCH' );
		}
		if ( self::order_amount_minor( $order ) !== $intent['amount_minor'] ) {
			return self::fail( 'ORDER_CHANGED_CONFLICT' ); // El pedido cambió después de emitir el intento.
		}
		$intent['state']    = self::STATE_CONFIRMED;
		$intent['version'] += 1;
		$intent['events'][] = $event_hash;
		$this->write( $order, $intent );
		return array( 'ok' => true, 'duplicate' => false, 'intent' => $intent );
	}

	/**
	 * @param object $order  WC_Order.
	 * @param array  $intent Intento.
	 */
	private function write( $order, array $intent ) {
		$order->update_meta_data( self::META_KEY, json_encode( $intent, JSON_UNESCAPED_SLASHES ) );
		$order->save();
	}

	/**
	 * Valida la forma del intento: solo claves conocidas y tipos exactos (sin datos personales).
	 *
	 * @param mixed $d Datos decodificados.
	 * @return bool
	 */
	public static function is_valid_intent( $d ) {
		$keys = array( 'schema', 'id', 'order_id', 'amount_minor', 'currency', 'state', 'created_at', 'expires_at', 'version', 'events', 'history' );
		if ( ! is_array( $d ) || array_keys( $d ) !== $keys ) {
			return false;
		}
		$states = array( self::STATE_PENDING, self::STATE_EXPIRED, self::STATE_SUPERSEDED, self::STATE_CONFIRMED );
		return self::SCHEMA === $d['schema']
			&& is_string( $d['id'] ) && preg_match( self::ID_PATTERN, $d['id'] )
			&& is_int( $d['order_id'] ) && $d['order_id'] > 0
			&& is_int( $d['amount_minor'] ) && $d['amount_minor'] > 0
			&& self::CURRENCY === $d['currency']
			&& in_array( $d['state'], $states, true )
			&& is_int( $d['created_at'] ) && is_int( $d['expires_at'] ) && $d['expires_at'] > $d['created_at']
			&& is_int( $d['version'] ) && $d['version'] >= 1
			&& is_array( $d['events'] ) && is_array( $d['history'] );
	}

	/**
	 * @param string $code Código de error.
	 * @return array
	 */
	public static function fail( $code ) {
		return array( 'ok' => false, 'error' => $code );
	}
}
