<?php
/**
 * RÍO Caja QR · DEV-CAJA-01 · pruebas unitarias offline (sin PHPUnit, sin WordPress real).
 *
 * Ejecutar desde la carpeta del plugin:   php tests/run-tests.php
 * Sale con código 0 si todo pasa y 1 si algo falla.
 *
 * @package RioCajaQr
 */

require __DIR__ . '/bootstrap.php';

$plugin_dir = dirname( __DIR__ );
require $plugin_dir . '/rio-caja-qr.php';
rio_caja_qr_bootstrap(); // Simula plugins_loaded con WC_Payment_Gateway presente.

$results = array();

function check( $cond, $msg ) {
	if ( ! $cond ) {
		throw new Exception( $msg );
	}
}

function same( $expected, $actual, $msg ) {
	if ( $expected !== $actual ) {
		throw new Exception( $msg . ' · esperado ' . var_export( $expected, true ) . ', obtenido ' . var_export( $actual, true ) );
	}
}

function run_case( $name, callable $fn ) {
	global $results;
	rio_test_reset();
	try {
		$fn();
		$results[] = array( $name, 'PASS', '' );
	} catch ( Throwable $e ) {
		$results[] = array( $name, 'FAIL', $e->getMessage() );
	}
}

function demo_gateway( array $options = array() ) {
	$GLOBALS['rio_test']['options'][ Rio_Caja_Gateway::GATEWAY_ID ] = array_merge(
		array( 'enabled' => 'yes', 'demo_ack' => 'yes' ),
		$options
	);
	return new Rio_Caja_Gateway();
}

function intent_of( $order ) {
	return json_decode( $order->get_meta( Rio_Caja_Intents::META_KEY ), true );
}

function clock( &$t ) {
	return static function () use ( &$t ) {
		return $t;
	};
}

function hexgen( $seed ) {
	$n = 0;
	return static function () use ( $seed, &$n ) {
		$n++;
		return substr( hash( 'sha256', $seed . $n ), 0, 32 );
	};
}

// ---------- Debe correr ANTES de definir RIO_CAJA_FIXTURE_HARNESS ----------
run_case( '00 harness de confirmación deshabilitado sin la constante', function () {
	$order = new Rio_Test_Order( 900, '100.00' );
	$t     = 1000;
	$svc   = new Rio_Caja_Intents( clock( $t ), hexgen( 'a' ) );
	$i     = $svc->create_or_get( $order )['intent'];
	$r     = Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 10000, 'MXN', 'evt_00000001' );
	same( 'FIXTURE_DISABLED', $r['error'], 'sin constante' );
	same( Rio_Caja_Intents::STATE_PENDING, intent_of( $order )['state'], 'intento intacto' );
} );

define( 'RIO_CAJA_FIXTURE_HARNESS', true );

run_case( '01 registro: sin webhooks, REST, AJAX ni endpoints públicos', function () {
	rio_caja_qr_bootstrap();
	$gw    = demo_gateway();
	$hooks = array_map( function ( $h ) { return $h[1]; }, $GLOBALS['rio_test']['hooks'] );
	check( in_array( 'woocommerce_payment_gateways', $hooks, true ), 'registra la pasarela' );
	foreach ( $hooks as $h ) {
		foreach ( array( 'rest_api_init', 'wp_ajax', 'woocommerce_api_', 'admin_post', 'parse_request', 'template_redirect', 'init' ) as $bad ) {
			check( 0 !== strpos( $h, $bad ), 'hook público prohibido: ' . $h );
		}
	}
	same( array( 'Rio_Caja_Gateway' ), rio_caja_qr_register_gateway( array() ), 'filtro' );
	same( 'rio_caja_qr_demo', $gw->id, 'id' );
} );

run_case( '02 método deshabilitado por defecto y solo DEMO en entorno no productivo', function () {
	$gw = new Rio_Caja_Gateway(); // sin opciones guardadas
	same( false, $gw->is_available(), 'desactivado por defecto' );
	same( 'no', $gw->get_option( 'enabled' ), 'enabled=no' );
	same( 'no', $gw->get_option( 'demo_ack' ), 'demo_ack=no' );
	same( false, demo_gateway( array( 'demo_ack' => 'no' ) )->is_available(), 'sin reconocimiento DEMO' );
	same( true, demo_gateway()->is_available(), 'activado + reconocido + MXN + local' );
	$GLOBALS['rio_test']['env'] = 'production';
	same( false, demo_gateway()->is_available(), 'producción' );
	$GLOBALS['rio_test']['env'] = 'staging';
	same( true, demo_gateway()->is_available(), 'staging permitido' );
	$GLOBALS['rio_test']['currency'] = 'USD';
	same( false, demo_gateway()->is_available(), 'tienda en USD' );
	$GLOBALS['rio_test']['currency'] = 'MXN';
	unset( $GLOBALS['rio_test']['options'][ Rio_Caja_Gateway::GATEWAY_ID ] ); // vuelve a los valores por defecto
	$order = new Rio_Test_Order( 1, '50.00' );
	$r     = ( new Rio_Caja_Gateway() )->process_payment( 1 );
	same( 'failure', $r['result'], 'process_payment con método apagado' );
	same( '', $order->get_meta( Rio_Caja_Intents::META_KEY ), 'sin intento' );
	same( 'error', $GLOBALS['rio_test']['notices'][0][0], 'aviso de error' );
} );

run_case( '03 estado pendiente: crea intento en centavos, no cobra ni marca pagado', function () {
	$order = new Rio_Test_Order( 2, '1234.56' );
	$r     = demo_gateway()->process_payment( 2 );
	same( 'success', $r['result'], 'resultado' );
	same( 'https://tienda.example.test/checkout/order-received/2/', $r['redirect'], 'redirect' );
	$i = intent_of( $order );
	same( 123456, $i['amount_minor'], 'centavos exactos' );
	same( 'MXN', $i['currency'], 'moneda' );
	same( Rio_Caja_Intents::STATE_PENDING, $i['state'], 'PENDING' );
	same( 900, $i['expires_at'] - $i['created_at'], 'vigencia por defecto' );
	same( 'pending', $order->get_status(), 'pedido pendiente' );
	same( 0, $order->payment_complete_calls, 'payment_complete nunca' );
	same( 1, count( $order->notes ), 'una nota' );
	check( false !== strpos( $order->notes[0], 'Sin cobro' ), 'nota indica sin cobro' );
} );

run_case( '04 idempotencia de creación: mismo intento en reintentos', function () {
	$order = new Rio_Test_Order( 3, '99.90' );
	$gw    = demo_gateway();
	$gw->process_payment( 3 );
	$first = intent_of( $order )['id'];
	$gw->process_payment( 3 );
	$gw->process_payment( 3 );
	same( $first, intent_of( $order )['id'], 'ID estable' );
	same( 1, intent_of( $order )['version'], 'sin reescrituras' );
	same( 1, count( $order->notes ), 'una sola nota' );
	check( (bool) preg_match( '/^rcq_[0-9a-f]{32}$/', $first ), 'formato de ID' );
} );

run_case( '05 importes exactos sin floats', function () {
	$cases = array(
		array( '1234.56', 123456 ), array( '1234.5', 123450 ), array( '1234', 123400 ), array( '0.29', 29 ),
		array( ' 12.30 ', 1230 ), array( '0.01', 1 ), array( 0.29, 29 ), array( 1234.56, 123456 ), array( 15, 1500 ),
		array( '1234.567', null ), array( '1e3', null ), array( '-1', null ), array( '12,30', null ), array( '', null ),
		array( 'abc', null ), array( '.5', null ), array( '1.', null ), array( 1.0E+25, null ), array( 0.1 + 0.2, null ),
		array( '999999999999.99', null ), array( null, null ), array( array(), null ), array( true, null ),
	);
	foreach ( $cases as $c ) {
		same( $c[1], Rio_Caja_Money::to_minor( $c[0] ), 'to_minor(' . var_export( $c[0], true ) . ')' );
	}
	same( '$1,234.56 MXN', Rio_Caja_Money::format( 123456 ), 'formato' );
	same( '$0.05 MXN', Rio_Caja_Money::format( 5 ), 'formato centavos' );
	$order = new Rio_Test_Order( 4, '0.00' );
	same( 'AMOUNT_INVALID', ( new Rio_Caja_Intents() )->create_or_get( $order )['error'], 'total cero' );
	$order->total = '10.005';
	same( 'AMOUNT_INVALID', ( new Rio_Caja_Intents() )->create_or_get( $order )['error'], '3 decimales' );
} );

run_case( '06 monto alterado: confirmación con importe distinto se rechaza', function () {
	$t     = 5000;
	$svc   = new Rio_Caja_Intents( clock( $t ), hexgen( 'b' ) );
	$order = new Rio_Test_Order( 5, '250.00' );
	$i     = $svc->create_or_get( $order )['intent'];
	foreach ( array( 24999, 25001, '25000', 25000.0, 0, -25000 ) as $bad ) {
		same( 'AMOUNT_MISMATCH', Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], $bad, 'MXN', 'evt_amount01' )['error'], 'importe ' . var_export( $bad, true ) );
	}
	same( Rio_Caja_Intents::STATE_PENDING, intent_of( $order )['state'], 'sigue pendiente' );
	same( true, Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 25000, 'MXN', 'evt_amount02' )['ok'], 'importe exacto' );
} );

run_case( '07 moneda: pedidos y confirmaciones fuera de MXN se rechazan', function () {
	$order = new Rio_Test_Order( 6, '100.00', 'USD' );
	$r     = demo_gateway()->process_payment( 6 );
	same( 'failure', $r['result'], 'pedido en USD' );
	check( false !== strpos( $GLOBALS['rio_test']['notices'][0][1], 'MXN' ), 'mensaje de moneda' );
	$t   = 100;
	$svc = new Rio_Caja_Intents( clock( $t ), hexgen( 'c' ) );
	$ok  = new Rio_Test_Order( 7, '100.00' );
	$i   = $svc->create_or_get( $ok )['intent'];
	foreach ( array( 'USD', 'mxn', '', null ) as $cur ) {
		same( 'CURRENCY_MISMATCH', Rio_Caja_Fixture::confirm( $svc, $ok, $i['id'], 10000, $cur, 'evt_currency' )['error'], 'moneda ' . var_export( $cur, true ) );
	}
	$ok->currency = 'USD'; // el pedido cambió de moneda tras emitir el intento
	same( 'CURRENCY_MISMATCH', Rio_Caja_Fixture::confirm( $svc, $ok, $i['id'], 10000, 'MXN', 'evt_currency' )['error'], 'pedido ya no es MXN' );
} );

run_case( '08 pedido ajeno: un intento no sirve para otro pedido', function () {
	$t   = 100;
	$svc = new Rio_Caja_Intents( clock( $t ), hexgen( 'd' ) );
	$a   = new Rio_Test_Order( 10, '100.00' );
	$b   = new Rio_Test_Order( 11, '100.00' );
	$c   = new Rio_Test_Order( 12, '100.00' );
	$ia  = $svc->create_or_get( $a )['intent'];
	$svc->create_or_get( $b );
	same( 'INTENT_MISMATCH', Rio_Caja_Fixture::confirm( $svc, $b, $ia['id'], 10000, 'MXN', 'evt_foreign1' )['error'], 'intento de A en B' );
	same( 'INTENT_MISMATCH', Rio_Caja_Fixture::confirm( $svc, $c, $ia['id'], 10000, 'MXN', 'evt_foreign2' )['error'], 'pedido sin intento' );
	same( 'INTENT_MISMATCH', Rio_Caja_Fixture::confirm( $svc, $a, 'rcq_xyz', 10000, 'MXN', 'evt_foreign3' )['error'], 'ID mal formado' );
	// Copiar la meta de A en B no la vuelve válida (order_id ligado)
	$b->meta[ Rio_Caja_Intents::META_KEY ] = $a->meta[ Rio_Caja_Intents::META_KEY ];
	same( 'INTENT_CORRUPT', Rio_Caja_Fixture::confirm( $svc, $b, $ia['id'], 10000, 'MXN', 'evt_foreign4' )['error'], 'meta copiada' );
	$other = new Rio_Test_Order( 13, '100.00', 'MXN', 'bacs' );
	same( 'ORDER_NOT_DEMO', Rio_Caja_Fixture::confirm( $svc, $other, $ia['id'], 10000, 'MXN', 'evt_foreign5' )['error'], 'pedido de otro método' );
	same( Rio_Caja_Intents::STATE_PENDING, intent_of( $a )['state'], 'A intacto' );
} );

run_case( '09 replay: el mismo evento no se aplica dos veces', function () {
	$t     = 100;
	$svc   = new Rio_Caja_Intents( clock( $t ), hexgen( 'e' ) );
	$order = new Rio_Test_Order( 20, '75.50' );
	$i     = $svc->create_or_get( $order )['intent'];
	$r1    = Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 7550, 'MXN', 'evt_replay_01' );
	same( true, $r1['ok'], 'primera' );
	same( false, $r1['duplicate'], 'no duplicado' );
	$version = intent_of( $order )['version'];
	$notes   = count( $order->notes );
	$r2      = Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 7550, 'MXN', 'evt_replay_01' );
	same( true, $r2['ok'], 'replay idempotente' );
	same( true, $r2['duplicate'], 'marcado duplicado' );
	same( $version, intent_of( $order )['version'], 'sin reescritura' );
	same( $notes, count( $order->notes ), 'sin nota nueva' );
	same( array( hash( 'sha256', 'evt_replay_01' ) ), intent_of( $order )['events'], 'evento guardado como hash' );
	foreach ( array( 'short', str_repeat( 'a', 65 ), 'evt con espacio', 12345678, null ) as $bad ) {
		same( 'EVENT_INVALID', Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 7550, 'MXN', $bad )['error'], 'evento ' . var_export( $bad, true ) );
	}
} );

run_case( '10 conflicto: segundo evento, pedido modificado e intento reemplazado', function () {
	$t     = 100;
	$svc   = new Rio_Caja_Intents( clock( $t ), hexgen( 'f' ) );
	$order = new Rio_Test_Order( 30, '300.00' );
	$i     = $svc->create_or_get( $order )['intent'];
	Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 30000, 'MXN', 'evt_conf_0001' );
	same( 'ALREADY_CONFIRMED_CONFLICT', Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 30000, 'MXN', 'evt_conf_0002' )['error'], 'otro evento tras confirmar' );
	same( false, $svc->create_or_get( $order )['created'], 'confirmado no se reemplaza' );

	$o2 = new Rio_Test_Order( 31, '300.00' );
	$i2 = $svc->create_or_get( $o2 )['intent'];
	$o2->total = '350.00'; // alguien cambió el pedido tras emitir el intento
	same( 'AMOUNT_MISMATCH', Rio_Caja_Fixture::confirm( $svc, $o2, $i2['id'], 35000, 'MXN', 'evt_conf_0003' )['error'], 'importe nuevo no coincide con intento' );
	same( 'ORDER_CHANGED_CONFLICT', Rio_Caja_Fixture::confirm( $svc, $o2, $i2['id'], 30000, 'MXN', 'evt_conf_0004' )['error'], 'pedido modificado' );
	$n = $svc->create_or_get( $o2 );
	same( true, $n['created'], 'nuevo intento' );
	same( 35000, $n['intent']['amount_minor'], 'importe recalculado del servidor' );
	same( array( array( 'id' => $i2['id'], 'state' => 'SUPERSEDED' ) ), $n['intent']['history'], 'historial' );
	same( 'INTENT_MISMATCH', Rio_Caja_Fixture::confirm( $svc, $o2, $i2['id'], 30000, 'MXN', 'evt_conf_0005' )['error'], 'intento viejo' );
} );

run_case( '11 expiración', function () {
	$t     = 10000;
	$svc   = new Rio_Caja_Intents( clock( $t ), hexgen( 'g' ), 600 );
	$order = new Rio_Test_Order( 40, '40.00' );
	$i     = $svc->create_or_get( $order )['intent'];
	same( 10600, $i['expires_at'], 'vence a los 600 s' );
	$t = 10599;
	same( Rio_Caja_Intents::STATE_PENDING, $svc->expire_if_due( $order )['intent']['state'], 'aún vigente' );
	$t = 10600;
	same( 'EXPIRED', Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 4000, 'MXN', 'evt_expire_01' )['error'], 'vencido' );
	same( Rio_Caja_Intents::STATE_EXPIRED, intent_of( $order )['state'], 'estado EXPIRED guardado' );
	same( 'STATE_CONFLICT', Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 4000, 'MXN', 'evt_expire_02' )['error'], 'no revive' );
	$n = $svc->create_or_get( $order );
	same( true, $n['created'], 'nuevo intento tras vencer' );
	check( $n['intent']['id'] !== $i['id'], 'ID distinto' );
	same( 360, Rio_Caja_Intents::clamp_ttl( 10 ), 'mínimo 360' );
	same( 3600, Rio_Caja_Intents::clamp_ttl( 99999 ), 'máximo 3600' );
	same( 900, Rio_Caja_Intents::clamp_ttl( 'abc' ), 'defecto' );
	same( 900, ( new Rio_Caja_Gateway() )->intents()->ttl(), 'vigencia por defecto de la pasarela' );
	$gw = demo_gateway( array( 'ttl_seconds' => '30' ) );
	same( 360, $gw->intents()->ttl(), 'ajuste fuera de rango se acota' );
} );

run_case( '12 harness: solo con la constante y en entorno local/development', function () {
	$t     = 100;
	$svc   = new Rio_Caja_Intents( clock( $t ), hexgen( 'h' ) );
	$order = new Rio_Test_Order( 50, '10.00' );
	$i     = $svc->create_or_get( $order )['intent'];
	foreach ( array( 'production', 'staging' ) as $env ) {
		$GLOBALS['rio_test']['env'] = $env;
		same( false, Rio_Caja_Fixture::harness_enabled(), 'harness en ' . $env );
		same( 'FIXTURE_DISABLED', Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 1000, 'MXN', 'evt_harness1' )['error'], $env );
	}
	$GLOBALS['rio_test']['env'] = 'development';
	same( true, Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 1000, 'MXN', 'evt_harness2' )['ok'], 'development' );
} );

run_case( '13 nunca marca pagado: confirmación ficticia deja el pedido pendiente', function () {
	$order = new Rio_Test_Order( 60, '520.00' );
	demo_gateway()->process_payment( 60 );
	$i   = intent_of( $order );
	$svc = new Rio_Caja_Intents();
	$r   = Rio_Caja_Fixture::confirm( $svc, $order, $i['id'], 52000, 'MXN', 'evt_never_paid' );
	same( true, $r['ok'], 'confirmado' );
	same( Rio_Caja_Intents::STATE_CONFIRMED, intent_of( $order )['state'], 'CONFIRMED_FIXTURE' );
	same( 'pending', $order->get_status(), 'sigue pendiente' );
	same( 0, $order->payment_complete_calls, 'sin payment_complete' );
	check( false !== strpos( end( $order->notes ), 'FICTICIA' ), 'nota FICTICIA' );
} );

run_case( '14 protección de datos: sin datos del cliente en intento, notas ni página', function () {
	$order = new Rio_Test_Order( 70, '88.00' );
	$gw    = demo_gateway();
	$gw->process_payment( 70 );
	$svc = new Rio_Caja_Intents();
	Rio_Caja_Fixture::confirm( $svc, $order, intent_of( $order )['id'], 8800, 'MXN', 'evt_privacy_1' );
	ob_start();
	$gw->thankyou_page( 70 );
	$html = ob_get_clean();
	$blob = $order->get_meta( Rio_Caja_Intents::META_KEY ) . implode( ' ', $order->notes ) . $html;
	foreach ( $order->billing as $value ) {
		check( false === strpos( $blob, $value ), 'aparece dato del cliente: ' . $value );
	}
	same( array( 'schema', 'id', 'order_id', 'amount_minor', 'currency', 'state', 'created_at', 'expires_at', 'version', 'events', 'history' ), array_keys( intent_of( $order ) ), 'claves del intento' );
	check( false === strpos( $blob, 'evt_privacy_1' ), 'el ID de evento no se guarda en claro' );
	$tainted          = intent_of( $order );
	$tainted['email'] = 'x@example.test';
	same( false, Rio_Caja_Intents::is_valid_intent( $tainted ), 'clave extra rechazada' );
} );

run_case( '15 página de pedido: DEMO no pagable, salida escapada, solo pedidos del método', function () {
	$order = new Rio_Test_Order( 80, '1500.00' );
	$gw    = demo_gateway();
	$gw->process_payment( 80 );
	ob_start();
	$gw->thankyou_page( 80 );
	$html = ob_get_clean();
	check( false !== strpos( $html, 'DEMOSTRACION - NO PAGABLE' ), 'aviso no pagable' );
	check( false !== strpos( $html, '$1,500.00 MXN' ), 'importe' );
	check( false !== strpos( $html, 'No se realizó ningún cobro' ), 'sin cobro' );
	$lt = chr( 60 ); // se arma por partes: el sanitizador de GitHub reescribe ciertos literales HTML
	check( false === stripos( $html, 'codi://' ) && false === stripos( $html, 'http' ) && false === stripos( $html, $lt . 'img' ), 'sin QR ni enlaces' );
	$order->meta[ Rio_Caja_Intents::META_KEY ] = '{"id":"' . $lt . 'script>alert(1)' . $lt . '/script>"}';
	ob_start();
	$gw->thankyou_page( 80 );
	$bad = ob_get_clean();
	check( false === strpos( $bad, $lt . 'script>' ), 'meta hostil no se imprime' );
	check( false !== strpos( $bad, 'No hay un intento' ), 'aviso de intento inválido' );
	new Rio_Test_Order( 81, '10.00', 'MXN', 'bacs' );
	ob_start();
	$gw->thankyou_page( 81 );
	same( '', ob_get_clean(), 'otro método: nada' );
} );

run_case( '16 meta dañada: falla cerrado', function () {
	$order = new Rio_Test_Order( 90, '10.00' );
	foreach ( array( '{', '[]', 'null', '{"schema":"rio.caja.intent.v1"}', json_encode( array( 'x' => 1 ) ) ) as $raw ) {
		$order->meta[ Rio_Caja_Intents::META_KEY ] = $raw;
		same( 'INTENT_CORRUPT', ( new Rio_Caja_Intents() )->create_or_get( $order )['error'], 'meta ' . $raw );
	}
	same( 'failure', demo_gateway()->process_payment( 90 )['result'], 'process_payment' );
	check( false !== strpos( end( $GLOBALS['rio_test']['notices'] )[1], 'revisión' ), 'mensaje de revisión' );
} );

run_case( '17 generación de ID: rechaza un generador defectuoso', function () {
	$order = new Rio_Test_Order( 95, '10.00' );
	$svc   = new Rio_Caja_Intents( null, function () { return 'zz'; } );
	same( 'ID_GENERATION_FAILED', $svc->create_or_get( $order )['error'], 'ID inválido' );
	same( '', $order->get_meta( Rio_Caja_Intents::META_KEY ), 'nada guardado' );
} );

run_case( '18 estático: sin red, sin webhooks, sin cobro real ni compatibilidad declarada', function () use ( $plugin_dir ) {
	$src = '';
	foreach ( array( 'rio-caja-qr.php', 'includes/class-rio-caja-intents.php', 'includes/class-rio-caja-gateway.php', 'includes/class-rio-caja-fixture.php' ) as $f ) {
		$src .= file_get_contents( $plugin_dir . '/' . $f );
	}
	$banned = array(
		'wp_remote_', 'wp_safe_remote', 'curl_', 'fsockopen', 'stream_socket', 'file_get_contents', 'fopen(',
		'register_rest_route', 'wp_ajax', 'woocommerce_api_', 'admin_post', 'payment_complete(',
		"'processing'", "'completed'", 'api.pey.mx', 'declare_compatibility', '$wpdb', 'eval(', 'unserialize(',
		'api_key', 'Bearer',
	);
	foreach ( $banned as $b ) {
		check( false === strpos( $src, $b ), 'fuente contiene ' . $b );
	}
	check( 1 === substr_count( $src, "if ( ! class_exists( 'WC_Payment_Gateway' ) )" ), 'carga condicionada a WooCommerce' );
	same( 4, substr_count( $src, "if ( ! defined( 'ABSPATH' ) )" ), 'guardas ABSPATH' );
	same( array( 'ok' => false, 'error' => 'LIVE_DISABLED' ), ( new Rio_Caja_Live_Provider_Disabled() )->create_qr(), 'vivo deshabilitado' );
} );

// ---------- Reporte ----------
$fail = 0;
foreach ( $results as $r ) {
	echo $r[1] . '  ' . $r[0] . ( 'FAIL' === $r[1] ? '  → ' . $r[2] : '' ) . PHP_EOL;
	if ( 'FAIL' === $r[1] ) {
		$fail++;
	}
}
echo PHP_EOL . 'TOTAL ' . count( $results ) . ' · PASS ' . ( count( $results ) - $fail ) . ' · FAIL ' . $fail . PHP_EOL;
exit( $fail ? 1 : 0 );
