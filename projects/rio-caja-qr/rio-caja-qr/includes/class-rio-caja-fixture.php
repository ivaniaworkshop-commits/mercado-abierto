<?php
/**
 * RÍO Caja QR · DEV-CAJA-01 · adaptadores de proveedor y harness de confirmación FICTICIA.
 *
 * - Rio_Caja_Fixture_Provider: "QR" de demostración NO pagable (texto, nunca una URI de pago).
 * - Rio_Caja_Live_Provider_Disabled: proveedor vivo deshabilitado; no contiene código de red.
 * - Rio_Caja_Fixture: confirmación ficticia invocable solo desde código de pruebas con
 *   RIO_CAJA_FIXTURE_HARNESS === true y entorno 'local' o 'development'. No hay ruta REST,
 *   AJAX, webhook ni acción pública que la alcance.
 *
 * @package RioCajaQr
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

/**
 * Proveedor de demostración. Equivale a MockPeyGateway del cliente pey interno:
 * su "display" es un texto que no puede escanearse para pagar.
 */
final class Rio_Caja_Fixture_Provider {

	const DISPLAY = 'DEMOSTRACION - NO PAGABLE';

	/**
	 * @param array $intent Intento pendiente.
	 * @return array
	 */
	public function create_qr( array $intent ) {
		return array(
			'ok'          => true,
			'kind'        => 'FIXTURE',
			'provider_id' => 'DEMO_' . $intent['id'],
			'display'     => self::DISPLAY,
		);
	}
}

/**
 * Proveedor vivo (pey CoDi): deshabilitado. Ver README, sección "Contrato futuro pey".
 * No hay credenciales, cliente HTTP ni endpoint configurables en este plugin.
 */
final class Rio_Caja_Live_Provider_Disabled {

	/**
	 * @return array
	 */
	public function create_qr() {
		return array( 'ok' => false, 'error' => 'LIVE_DISABLED' );
	}
}

/**
 * Harness de confirmación ficticia para pruebas locales.
 */
final class Rio_Caja_Fixture {

	/**
	 * ¿Está habilitado el harness? Requiere la constante y un entorno no productivo.
	 *
	 * @return bool
	 */
	public static function harness_enabled() {
		if ( ! defined( 'RIO_CAJA_FIXTURE_HARNESS' ) || true !== RIO_CAJA_FIXTURE_HARNESS ) {
			return false;
		}
		$env = function_exists( 'wp_get_environment_type' ) ? wp_get_environment_type() : 'production';
		return in_array( $env, array( 'local', 'development' ), true );
	}

	/**
	 * Aplica una confirmación ficticia a un pedido de prueba.
	 * Deja el pedido en su estado (no lo marca pagado) y añade una nota "FICTICIA".
	 *
	 * @param Rio_Caja_Intents $intents      Servicio de intentos.
	 * @param object           $order        WC_Order de prueba.
	 * @param string           $intent_id    ID del intento.
	 * @param mixed            $amount_minor Centavos (int).
	 * @param string           $currency     Moneda.
	 * @param string           $event_id     ID único del evento ficticio.
	 * @return array
	 */
	public static function confirm( Rio_Caja_Intents $intents, $order, $intent_id, $amount_minor, $currency, $event_id ) {
		if ( ! self::harness_enabled() ) {
			return Rio_Caja_Intents::fail( 'FIXTURE_DISABLED' );
		}
		if ( ! is_object( $order ) || Rio_Caja_Gateway::GATEWAY_ID !== $order->get_payment_method() ) {
			return Rio_Caja_Intents::fail( 'ORDER_NOT_DEMO' );
		}
		$result = $intents->confirm_fixture( $order, $intent_id, $amount_minor, $currency, $event_id );
		if ( $result['ok'] && empty( $result['duplicate'] ) ) {
			$order->add_order_note(
				sprintf(
					/* translators: %s: intent id */
					__( 'RÍO Caja QR · confirmación FICTICIA (fixture) del intento %s. No hubo cobro; el pedido no se marca como pagado.', 'rio-caja-qr' ),
					$result['intent']['id']
				)
			);
		}
		return $result;
	}
}
