<?php
/**
 * RÍO Caja QR · DEV-CAJA-01 · stubs mínimos de WordPress/WooCommerce para pruebas unitarias offline.
 *
 * NO es WordPress ni WooCommerce: solo reproduce las funciones y clases que usa el plugin,
 * con el comportamiento documentado necesario para las pruebas. Las pruebas E2E en un
 * WooCommerce real quedan NOT_RUN.
 *
 * @package RioCajaQr
 */

define( 'ABSPATH', __DIR__ . '/' );

$GLOBALS['rio_test'] = array(
	'hooks'    => array(),
	'notices'  => array(),
	'orders'   => array(),
	'options'  => array(),
	'currency' => 'MXN',
	'env'      => 'local',
);

function rio_test_reset() {
	$GLOBALS['rio_test']['hooks']    = array();
	$GLOBALS['rio_test']['notices']  = array();
	$GLOBALS['rio_test']['orders']   = array();
	$GLOBALS['rio_test']['options']  = array();
	$GLOBALS['rio_test']['currency'] = 'MXN';
	$GLOBALS['rio_test']['env']      = 'local';
}

function add_action( $hook, $callback, $priority = 10, $args = 1 ) {
	$GLOBALS['rio_test']['hooks'][] = array( 'action', $hook, $callback );
	return true;
}

function add_filter( $hook, $callback, $priority = 10, $args = 1 ) {
	$GLOBALS['rio_test']['hooks'][] = array( 'filter', $hook, $callback );
	return true;
}

function __( $text, $domain = 'default' ) {
	return $text;
}

function esc_html( $text ) {
	return htmlspecialchars( (string) $text, ENT_QUOTES, 'UTF-8' );
}

function esc_html__( $text, $domain = 'default' ) {
	return esc_html( $text );
}

function wp_get_environment_type() {
	return $GLOBALS['rio_test']['env'];
}

function get_woocommerce_currency() {
	return $GLOBALS['rio_test']['currency'];
}

function wc_add_notice( $message, $type = 'success' ) {
	$GLOBALS['rio_test']['notices'][] = array( $type, $message );
}

function wc_get_order( $id ) {
	return isset( $GLOBALS['rio_test']['orders'][ $id ] ) ? $GLOBALS['rio_test']['orders'][ $id ] : false;
}

/**
 * Subconjunto de WC_Settings_API / WC_Payment_Gateway.
 */
abstract class WC_Payment_Gateway {
	public $id;
	public $title;
	public $description;
	public $method_title;
	public $method_description;
	public $has_fields = false;
	public $supports   = array();
	public $form_fields = array();
	public $settings    = array();
	public $enabled     = 'no';

	public function init_settings() {
		$stored         = isset( $GLOBALS['rio_test']['options'][ $this->id ] ) ? $GLOBALS['rio_test']['options'][ $this->id ] : array();
		$this->settings = $stored;
		foreach ( $this->form_fields as $key => $field ) {
			if ( ! array_key_exists( $key, $this->settings ) ) {
				$this->settings[ $key ] = isset( $field['default'] ) ? $field['default'] : '';
			}
		}
		$this->enabled = ( isset( $this->settings['enabled'] ) && 'yes' === $this->settings['enabled'] ) ? 'yes' : 'no';
	}

	public function get_option( $key, $empty_value = null ) {
		return array_key_exists( $key, $this->settings ) ? $this->settings[ $key ] : $empty_value;
	}

	public function is_available() {
		return 'yes' === $this->enabled;
	}

	public function get_return_url( $order = null ) {
		return 'https://tienda.example.test/checkout/order-received/' . ( $order ? $order->get_id() : 0 ) . '/';
	}

	public function process_admin_options() {
		return true;
	}
}

/**
 * Pedido falso con la API de WC_Order que usa el plugin.
 */
class Rio_Test_Order {
	public $id;
	public $total;
	public $currency;
	public $payment_method;
	public $status = 'pending';
	public $meta   = array();
	public $notes  = array();
	public $saves  = 0;
	public $payment_complete_calls = 0;
	public $billing = array(
		'email'   => 'ana.cliente@example.test',
		'name'    => 'Ana Cliente',
		'address' => 'Av. Siempre Viva 742',
		'phone'   => '+52 55 0000 0000',
	);

	public function __construct( $id, $total, $currency = 'MXN', $payment_method = 'rio_caja_qr_demo' ) {
		$this->id             = $id;
		$this->total          = $total;
		$this->currency       = $currency;
		$this->payment_method = $payment_method;
		$GLOBALS['rio_test']['orders'][ $id ] = $this;
	}

	public function get_id() { return $this->id; }
	public function get_total( $context = 'view' ) { return $this->total; }
	public function get_currency() { return $this->currency; }
	public function get_payment_method() { return $this->payment_method; }
	public function get_status() { return $this->status; }
	public function get_billing_email() { return $this->billing['email']; }
	public function get_meta( $key, $single = true ) { return isset( $this->meta[ $key ] ) ? $this->meta[ $key ] : ''; }
	public function update_meta_data( $key, $value ) { $this->meta[ $key ] = $value; }
	public function save() { $this->saves++; return $this->id; }
	public function add_order_note( $note ) { $this->notes[] = $note; return count( $this->notes ); }
	public function update_status( $status, $note = '' ) { $this->status = $status; }
	public function payment_complete( $transaction_id = '' ) { $this->payment_complete_calls++; $this->status = 'processing'; return true; }
}
