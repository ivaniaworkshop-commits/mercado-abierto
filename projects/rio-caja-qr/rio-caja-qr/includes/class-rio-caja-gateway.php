<?php
/**
 * RÍO Caja QR · DEV-CAJA-01 · método de pago DEMO para WooCommerce (checkout clásico).
 *
 * - Desactivado por defecto; además exige reconocer que es DEMO y un entorno no productivo.
 * - No cobra, no genera QR bancario, no contacta APIs: deja el pedido en "pendiente"
 *   con un intento de cobro DEMO con importe derivado del servidor, en centavos MXN.
 * - No registra webhooks, rutas REST ni endpoints AJAX.
 *
 * @package RioCajaQr
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

/**
 * Pasarela DEMO.
 */
class Rio_Caja_Gateway extends WC_Payment_Gateway {

	const GATEWAY_ID = 'rio_caja_qr_demo';

	/**
	 * Constructor.
	 */
	public function __construct() {
		$this->id                 = self::GATEWAY_ID;
		$this->method_title       = __( 'RÍO Caja QR (DEMO)', 'rio-caja-qr' );
		$this->method_description = __( 'Método de DEMOSTRACIÓN: no cobra, no genera QR bancario y no se conecta a ningún proveedor. Desactivado por defecto.', 'rio-caja-qr' );
		$this->has_fields         = false;
		$this->supports           = array( 'products' );

		$this->init_form_fields();
		$this->init_settings();

		$this->title       = $this->get_option( 'title' );
		$this->description = $this->get_option( 'description' );

		add_action( 'woocommerce_update_options_payment_gateways_' . $this->id, array( $this, 'process_admin_options' ) );
		add_action( 'woocommerce_thankyou_' . $this->id, array( $this, 'thankyou_page' ) );
	}

	/**
	 * Ajustes del método.
	 */
	public function init_form_fields() {
		$this->form_fields = array(
			'enabled'     => array(
				'title'   => __( 'Activar', 'rio-caja-qr' ),
				'type'    => 'checkbox',
				'label'   => __( 'Activar RÍO Caja QR (DEMO)', 'rio-caja-qr' ),
				'default' => 'no',
			),
			'demo_ack'    => array(
				'title'   => __( 'Reconocimiento', 'rio-caja-qr' ),
				'type'    => 'checkbox',
				'label'   => __( 'Entiendo que este método es una DEMOSTRACIÓN: no cobra y ningún pedido queda pagado.', 'rio-caja-qr' ),
				'default' => 'no',
			),
			'title'       => array(
				'title'   => __( 'Título', 'rio-caja-qr' ),
				'type'    => 'text',
				'default' => __( 'Pago con QR (DEMOSTRACIÓN, no cobra)', 'rio-caja-qr' ),
			),
			'description' => array(
				'title'   => __( 'Descripción', 'rio-caja-qr' ),
				'type'    => 'textarea',
				'default' => __( 'Demostración: el pedido queda pendiente y no se realiza ningún cobro.', 'rio-caja-qr' ),
			),
			'ttl_seconds' => array(
				'title'       => __( 'Vigencia del intento (segundos)', 'rio-caja-qr' ),
				'type'        => 'number',
				'default'     => (string) Rio_Caja_Intents::TTL_DEFAULT,
				'description' => __( 'Entre 360 y 3600. Valores fuera de rango se ajustan.', 'rio-caja-qr' ),
			),
		);
	}

	/**
	 * Servicio de intentos con la vigencia configurada.
	 *
	 * @return Rio_Caja_Intents
	 */
	public function intents() {
		return new Rio_Caja_Intents( null, null, $this->get_option( 'ttl_seconds' ) );
	}

	/**
	 * Disponible solo si: activado + reconocido como DEMO + tienda en MXN + entorno no productivo.
	 *
	 * @return bool
	 */
	public function is_available() {
		if ( 'yes' !== $this->get_option( 'enabled' ) || 'yes' !== $this->get_option( 'demo_ack' ) ) {
			return false;
		}
		if ( Rio_Caja_Intents::CURRENCY !== get_woocommerce_currency() ) {
			return false;
		}
		$env = function_exists( 'wp_get_environment_type' ) ? wp_get_environment_type() : 'production';
		if ( 'production' === $env ) {
			return false;
		}
		return parent::is_available();
	}

	/**
	 * Crea (o reutiliza) el intento DEMO y deja el pedido pendiente. No cobra.
	 *
	 * @param int $order_id ID del pedido.
	 * @return array
	 */
	public function process_payment( $order_id ) {
		$order = wc_get_order( $order_id );
		if ( ! $order || ! $this->is_available() ) {
			wc_add_notice( __( 'Este método de demostración no está disponible.', 'rio-caja-qr' ), 'error' );
			return array( 'result' => 'failure' );
		}
		$result = $this->intents()->create_or_get( $order );
		if ( ! $result['ok'] ) {
			wc_add_notice( $this->error_message( $result['error'] ), 'error' );
			return array( 'result' => 'failure' );
		}
		if ( $result['created'] ) {
			$order->add_order_note(
				sprintf(
					/* translators: 1: intent id, 2: amount */
					__( 'RÍO Caja QR (DEMO): intento %1$s por %2$s. Sin cobro; pedido pendiente.', 'rio-caja-qr' ),
					$result['intent']['id'],
					Rio_Caja_Money::format( $result['intent']['amount_minor'] )
				)
			);
		}
		return array(
			'result'   => 'success',
			'redirect' => $this->get_return_url( $order ),
		);
	}

	/**
	 * Página de "pedido recibido": muestra el aviso DEMO, el intento y la vigencia. Todo escapado.
	 *
	 * @param int $order_id ID del pedido.
	 */
	public function thankyou_page( $order_id ) {
		$order = wc_get_order( $order_id );
		if ( ! $order || self::GATEWAY_ID !== $order->get_payment_method() ) {
			return;
		}
		$state = $this->intents()->expire_if_due( $order );
		if ( ! $state['ok'] || null === $state['intent'] ) {
			echo '<p class="rio-caja-qr__notice">' . esc_html__( 'No hay un intento de demostración válido para este pedido.', 'rio-caja-qr' ) . '</p>';
			return;
		}
		$intent   = $state['intent'];
		$provider = new Rio_Caja_Fixture_Provider();
		$qr       = $provider->create_qr( $intent );
		$labels   = array(
			Rio_Caja_Intents::STATE_PENDING    => __( 'Pendiente (demostración)', 'rio-caja-qr' ),
			Rio_Caja_Intents::STATE_EXPIRED    => __( 'Vencido', 'rio-caja-qr' ),
			Rio_Caja_Intents::STATE_SUPERSEDED => __( 'Reemplazado', 'rio-caja-qr' ),
			Rio_Caja_Intents::STATE_CONFIRMED  => __( 'Confirmación ficticia de prueba (sin cobro)', 'rio-caja-qr' ),
		);
		echo '<section class="rio-caja-qr" aria-labelledby="rio-caja-qr-title">';
		echo '<h2 id="rio-caja-qr-title">' . esc_html__( 'RÍO Caja QR · DEMOSTRACIÓN', 'rio-caja-qr' ) . '</h2>';
		echo '<p><strong>' . esc_html( $qr['display'] ) . '</strong></p>';
		echo '<ul>';
		echo '<li>' . esc_html__( 'Intento:', 'rio-caja-qr' ) . ' <code>' . esc_html( $intent['id'] ) . '</code></li>';
		echo '<li>' . esc_html__( 'Importe:', 'rio-caja-qr' ) . ' ' . esc_html( Rio_Caja_Money::format( $intent['amount_minor'] ) ) . '</li>';
		echo '<li>' . esc_html__( 'Estado:', 'rio-caja-qr' ) . ' ' . esc_html( $labels[ $intent['state'] ] ) . '</li>';
		echo '<li>' . esc_html__( 'Vigente hasta (UTC):', 'rio-caja-qr' ) . ' ' . esc_html( gmdate( 'Y-m-d H:i:s', $intent['expires_at'] ) ) . '</li>';
		echo '</ul>';
		echo '<p>' . esc_html__( 'No se realizó ningún cobro. Este pedido no está pagado.', 'rio-caja-qr' ) . '</p>';
		echo '</section>';
	}

	/**
	 * @param string $code Código de error del dominio.
	 * @return string
	 */
	private function error_message( $code ) {
		$messages = array(
			'CURRENCY_UNSUPPORTED' => __( 'Este método de demostración solo acepta pedidos en pesos mexicanos (MXN).', 'rio-caja-qr' ),
			'AMOUNT_INVALID'       => __( 'El importe del pedido no es válido para este método.', 'rio-caja-qr' ),
			'INTENT_CORRUPT'       => __( 'El pedido tiene datos de pago inconsistentes; requiere revisión.', 'rio-caja-qr' ),
		);
		return isset( $messages[ $code ] ) ? $messages[ $code ] : __( 'No se pudo preparar la demostración.', 'rio-caja-qr' );
	}
}
