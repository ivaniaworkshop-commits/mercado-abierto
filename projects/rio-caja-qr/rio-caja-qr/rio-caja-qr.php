<?php
/**
 * Plugin Name:       RÍO Caja QR (DEMO)
 * Description:       Método de pago de DEMOSTRACIÓN para WooCommerce: pedido pendiente con intento de cobro en centavos MXN, sin cobro, sin QR bancario y sin conexión a proveedores. Desactivado por defecto.
 * Version:           0.1.0-dev-caja-01
 * Requires at least: 6.0
 * Requires PHP:      7.4
 * Author:            RÍO · Ivania Workshop
 * Text Domain:       rio-caja-qr
 * WC requires at least: 7.0
 *
 * No se declara compatibilidad con HPOS ni con Checkout Blocks: no se han probado en un
 * WooCommerce real (ver README). El código usa solo la API de WC_Order para la meta del pedido.
 *
 * @package RioCajaQr
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

define( 'RIO_CAJA_QR_VERSION', '0.1.0-dev-caja-01' );
define( 'RIO_CAJA_QR_DIR', __DIR__ );

/**
 * Carga las clases cuando WooCommerce está presente y registra el método.
 */
function rio_caja_qr_bootstrap() {
	if ( ! class_exists( 'WC_Payment_Gateway' ) ) {
		return; // Sin WooCommerce no se registra nada.
	}
	require_once RIO_CAJA_QR_DIR . '/includes/class-rio-caja-intents.php';
	require_once RIO_CAJA_QR_DIR . '/includes/class-rio-caja-gateway.php';
	require_once RIO_CAJA_QR_DIR . '/includes/class-rio-caja-fixture.php';
	add_filter( 'woocommerce_payment_gateways', 'rio_caja_qr_register_gateway' );
}
add_action( 'plugins_loaded', 'rio_caja_qr_bootstrap', 11 );

/**
 * @param array $gateways Pasarelas registradas.
 * @return array
 */
function rio_caja_qr_register_gateway( $gateways ) {
	$gateways[] = 'Rio_Caja_Gateway';
	return $gateways;
}
