/**
 * OptiChek - activacion automatica de pagos con Mercado Pago (Orders API)
 * =======================================================================
 *
 * Este archivo se pega en un proyecto de Google Apps Script y se publica como
 * "Web app". No necesita Blaze ni servidor propio.
 *
 * Hace cuatro cosas:
 *   1. Crea una order de pago por cada cuenta (el pago queda ligado al UID).
 *   2. Recibe el webhook de Mercado Pago y valida la firma.
 *   3. Si el pago esta aprobado, extiende la licencia en Firestore y avisa al
 *      administrador por email (y opcionalmente por Telegram).
 *   4. Cuando la app pide "verificar", consulta la ultima order de la cuenta
 *      directamente en Mercado Pago. Asi la activacion no depende de que el
 *      webhook llegue (Apps Script responde con un redirect 302 que Mercado
 *      Pago a veces no acepta al validar la URL).
 *
 * Usa la API nueva de Orders (Checkout Pro via Orders API). La API vieja de
 * Preferences sera descontinuada por Mercado Pago, por eso no se usa.
 *
 * Instalacion (detallada en docs/FIREBASE.md):
 *   1. script.google.com -> Nuevo proyecto.
 *   2. Configuracion del proyecto -> "Mostrar appsscript.json" y pegar el
 *      manifiesto de backend/appsscript.json.
 *   3. Pegar este archivo como Codigo.gs.
 *   4. Configuracion del proyecto -> Propiedades de la secuencia de comandos:
 *        MP_ACCESS_TOKEN    (obligatorio)
 *        MP_WEBHOOK_SECRET  (recomendado)
 *        ADMIN_EMAIL        (obligatorio para las alertas)
 *        FIREBASE_PROJECT_ID (default: opticheck-934d0)
 *        MP_PRICE           (default: 29990)
 *        DIAS_LICENCIA      (default: 365)
 *        PUBLIC_URL         (la URL /exec del despliegue, recomendado)
 *        TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID (opcional)
 *   5. Implementar -> Nueva implementacion -> Aplicacion web
 *        Ejecutar como: yo
 *        Quien tiene acceso: cualquier persona
 *   6. Copiar la URL /exec en PUBLIC_URL y en firebase_config.py
 *      (OPTICHEK_URL_CHECKOUT).
 *
 * Seguridad: el webhook solo acredita pagos "approved" de Mercado Pago. La
 * creacion de checkout no expone datos: solo genera un link de pago para el UID
 * indicado. El secreto del webhook evita notificaciones falsas.
 */

var ESTADOS_INACTIVOS = ['inactivo', 'inactiva', 'suspendido', 'suspendida', 'bloqueado', 'bloqueada', 'baja'];

function cfg(nombre, porDefecto) {
  var valor = PropertiesService.getScriptProperties().getProperty(nombre);
  return valor === null || valor === '' ? (porDefecto || '') : valor;
}

function responder(obj, codigo) {
  var salida = ContentService.createTextOutput(JSON.stringify(obj));
  salida.setMimeType(ContentService.MimeType.JSON);
  return salida;
}

function scriptUrl() {
  return cfg('PUBLIC_URL') || ScriptApp.getService().getUrl();
}

function hoyISO() {
  return Utilities.formatDate(new Date(), 'America/Argentina/Buenos_Aires', 'yyyy-MM-dd');
}

function sumarDias(vence, dias) {
  var hoy = hoyISO();
  var base = (vence && /^\d{4}-\d{2}-\d{2}$/.test(vence) && vence > hoy) ? vence : hoy;
  var fecha = new Date(base + 'T12:00:00Z');
  fecha.setUTCDate(fecha.getUTCDate() + Number(dias || 365));
  return fecha.toISOString().slice(0, 10);
}

// ---------------------------------------------------------------------------
// Entrada HTTP
// ---------------------------------------------------------------------------

function doGet(e) {
  var params = (e && e.parameter) || {};

  if (params.pago) {
    return HtmlService.createHtmlOutput(paginaPago(params.pago));
  }

  return responder({
    ok: true,
    servicio: 'optichek-webhook',
    version: '2.3',
    api: 'orders',
    ahora: new Date().toISOString()
  });
}

function doPost(e) {
  try {
    var params = (e && e.parameter) || {};
    var cuerpo = {};
    if (e && e.postData && e.postData.contents) {
      try { cuerpo = JSON.parse(e.postData.contents); } catch (ignorado) { cuerpo = {}; }
    }

    if (params.action === 'checkout' || cuerpo.action === 'checkout') {
      return crearCheckout(params, cuerpo);
    }

    // Verificacion a pedido de la app: consulta la ultima orden de la cuenta
    // directamente contra Mercado Pago. Sirve cuando el webhook no llega
    // (por ejemplo, si Mercado Pago no acepta la URL por el redirect de
    // Google Apps Script).
    if (params.action === 'verificar' || cuerpo.action === 'verificar') {
      return verificarCuenta(params, cuerpo);
    }

    return recibirWebhook(e, params, cuerpo);
  } catch (error) {
    avisarAdmin(
      'Error en el webhook de OptiChek',
      'Ocurrio un error procesando una notificacion de Mercado Pago.\n\n' +
        String(error) + '\n\n' +
        (e && e.postData ? e.postData.contents : '')
    );
    return responder({ ok: false, error: String(error) });
  }
}

// ---------------------------------------------------------------------------
// Checkout por cuenta (Orders API - Checkout Pro)
// ---------------------------------------------------------------------------

function crearCheckout(params, cuerpo) {
  var token = cfg('MP_ACCESS_TOKEN');
  if (!token) return responder({ ok: false, error: 'Falta configurar MP_ACCESS_TOKEN en Apps Script.' });

  var uid = String(cuerpo.uid || params.uid || '').trim();
  var email = String(cuerpo.email || params.email || '').trim();
  if (!/^[A-Za-z0-9_-]{6,64}$/.test(uid)) {
    return responder({ ok: false, error: 'UID invalido.' });
  }

  var precio = Number(cfg('MP_PRICE', '29990'));
  if (!(precio > 0)) return responder({ ok: false, error: 'Precio invalido.' });

  var url = scriptUrl();
  var monto = precio.toFixed(2);

  var orden = {
    type: 'online',
    processing_mode: 'manual',
    capture_mode: 'automatic_async',
    total_amount: monto,
    external_reference: uid,
    description: 'Suscripcion OptiChek - 1 anio',
    items: [{
      title: 'Suscripcion OptiChek - 1 anio',
      quantity: 1,
      unit_price: monto
    }],
    config: {
      online: {
        success_url: url + '?pago=ok',
        pending_url: url + '?pago=pendiente',
        failure_url: url + '?pago=error',
        auto_return: 'approved'
      }
    }
  };

  if (email) orden.payer = { email: email };

  var datos = mpPost('/v1/orders', orden, token, {
    'X-Idempotency-Key': Utilities.getUuid()
  });

  var initPoint = datos.checkout_url || datos.init_point;
  if (!initPoint) {
    return responder({
      ok: false,
      error: 'Mercado Pago no devolvio un link de pago.',
      detalle: datos
    });
  }

  // Guardamos el id de la order en la cuenta para que la app pueda consultar
  // el pago sin depender del webhook. Si falla, el checkout igual funciona.
  if (datos.id) {
    try {
      actualizarDoc(cfg('FIREBASE_PROJECT_ID', 'opticheck-934d0'), 'tecnicos/' + uid, {
        ultima_orden: String(datos.id),
        ultima_orden_creada: new Date().toISOString()
      });
    } catch (error) {
      console.error('No se pudo guardar ultima_orden: ' + error);
    }
  }

  return responder({
    ok: true,
    init_point: initPoint,
    checkout_url: initPoint,
    orden_id: datos.id || '',
    precio: precio
  });
}

function paginaPago(estado) {
  var titulo = 'Pago recibido';
  var texto = 'OptiChek se activa automaticamente. Volve a la app: en unos segundos vas a ver el modo tecnico habilitado.';
  if (estado === 'error') {
    titulo = 'El pago no se completo';
    texto = 'Mercado Pago rechazo o cancelo el pago. Volve a OptiChek e intenta de nuevo.';
  } else if (estado === 'pendiente') {
    titulo = 'Pago pendiente';
    texto = 'Mercado Pago todavia esta procesando el pago. Cuando se acredite, OptiChek se activa solo.';
  }
  return '<!doctype html><html lang="es"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1">' +
    '<title>' + titulo + '</title>' +
    '<style>body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#0b0f17;color:#f8fafc;' +
    'display:flex;align-items:center;justify-content:center;min-height:100vh}' +
    '.caja{background:#111827;border:1px solid #334155;border-radius:16px;padding:32px;max-width:440px;' +
    'margin:20px;text-align:center}h1{font-size:22px;margin:0 0 12px;color:#3b82f6}' +
    'p{color:#94a3b8;line-height:1.6;margin:0}</style></head><body><div class="caja">' +
    '<h1>' + titulo + '</h1><p>' + texto + '</p></div></body></html>';
}

// ---------------------------------------------------------------------------
// Webhook de Mercado Pago
// ---------------------------------------------------------------------------

function recibirWebhook(e, params, cuerpo) {
  var token = cfg('MP_ACCESS_TOKEN');
  if (!token) return responder({ ok: false, error: 'Falta configurar MP_ACCESS_TOKEN.' });

  var secreto = cfg('MP_WEBHOOK_SECRET');
  var topic = String(
    params.type || params.topic || cuerpo.type || cuerpo.topic || cuerpo.action || ''
  ).toLowerCase();
  // El id del recurso viaja en data.id (webhooks nuevos) o en id (IPN viejo).
  // Nunca uses el "id" del cuerpo: ese es el id del evento, no el del pago.
  var dataId = String(
    (cuerpo.data && cuerpo.data.id) || params['data.id'] || params.id || ''
  );

  if (!dataId) return responder({ ok: true, nota: 'sin_id' });

  if (secreto && !firmaValida(e, secreto, dataId)) {
    return responder({ ok: false, error: 'FIRMA_INVALIDA' });
  }

  var pid = cfg('FIREBASE_PROJECT_ID', 'opticheck-934d0');
  var precio = Number(cfg('MP_PRICE', '29990'));
  var dias = Number(cfg('DIAS_LICENCIA', '365'));

  // Mercado Pago puede mandar el webhook como "order", "orders" u "order.updated".
  if (topic === 'order' || topic === 'orders' || topic.indexOf('order.') === 0) {
    return procesarOrden(dataId, pid, token, precio, dias);
  }

  // Compatibilidad con la API vieja de merchant orders.
  if (topic.indexOf('merchant_order') === 0) {
    var ordenVieja = mpGet('/merchant_orders/' + encodeURIComponent(dataId), token);
    var pagos = (ordenVieja && ordenVieja.payments) || [];
    for (var i = 0; i < pagos.length; i++) {
      if (pagos[i] && pagos[i].status === 'approved') {
        return procesarPago(String(pagos[i].id), pid, token, precio, dias, 'orden');
      }
    }
    return responder({ ok: true, nota: 'orden_sin_pago' });
  }

  // Por defecto se procesa como pago (payment.created / payment.updated).
  return procesarPago(dataId, pid, token, precio, dias, 'checkout');
}

// ---------------------------------------------------------------------------
// Activacion a partir de una order (Orders API)
// ---------------------------------------------------------------------------

function procesarOrden(ordenId, pid, token, precio, dias) {
  return responder(evaluarOrden(ordenId, pid, token, precio, dias));
}

// Devuelve un objeto (no un ContentService) para poder reutilizarlo desde el
// webhook y desde la verificacion que pide la app.
function evaluarOrden(ordenId, pid, token, precio, dias) {
  if (!ordenId) return { ok: true, nota: 'sin_orden' };

  var orden = mpGet('/v1/orders/' + encodeURIComponent(ordenId), token);
  var estado = String(orden.status || '');
  var detalle = String(orden.status_detail || '');

  // En Orders, status "processed" significa que la order se proceso, pero el
  // detalle indica si el dinero se acredito. Sin este chequeo se activaria una
  // cuenta con un pago rechazado o devuelto. Solo vale "accredited":
  // "partially_refunded" significa que devolvieron parte de la plata.
  if (estado !== 'processed' ||
      (detalle && detalle !== 'accredited')) {
    return {
      ok: true,
      nota: 'orden_no_acreditada',
      estado: estado,
      detalle: detalle,
      monto: Number(orden.total_paid_amount || 0)
    };
  }

  var pagado = Number(orden.total_paid_amount || orden.total_amount || 0);
  var marca = 'orden_' + ordenId;

  // Si la orden ya se acredito, no se vuelve a evaluar. Evita mandar alertas
  // de "monto menor" si despues se cambia el precio de la licencia.
  if (existeDoc(pid, 'pagos/' + marca)) {
    return { ok: true, nota: 'ya_acreditado', monto: pagado };
  }

  var moneda = String(orden.currency || orden.currency_id || 'ARS').toUpperCase();
  if (moneda && moneda !== 'ARS') {
    avisarAdmin('Pago OptiChek en otra moneda', 'Orden ' + ordenId + ' en ' + moneda);
    return { ok: false, nota: 'moneda_incorrecta' };
  }

  if (precio > 0 && pagado + 0.01 < precio) {
    avisarAdmin(
      'Pago OptiChek con monto menor',
      'Orden ' + ordenId + ' por $' + pagado + ' (esperado $' + precio + ')'
    );
    return { ok: false, nota: 'monto_incorrecto', monto: pagado };
  }

  var uid = String(orden.external_reference || '');
  var emailPagador = String((orden.payer && orden.payer.email) || '');

  var cuenta = null;
  if (uid) cuenta = leerCuenta(pid, uid);
  if (!cuenta && emailPagador) cuenta = buscarCuentaPorEmail(pid, emailPagador);

  if (!cuenta) {
    avisarAdmin(
      'Pago OptiChek sin cuenta asociada',
      'Se acredito un pago pero no pudimos encontrar la cuenta.\n\n' +
        'Pagador: ' + (emailPagador || '(sin email)') + '\n' +
        'Monto: $' + pagado + '\n' +
        'Orden ID: ' + ordenId + '\n\n' +
        'Revisalo en Mercado Pago y activa la cuenta a mano si corresponde.'
    );
    return { ok: true, nota: 'sin_cuenta', monto: pagado };
  }

  if (activacionReciente(cuenta, marca)) {
    return { ok: true, nota: 'activacion_reciente', uid: cuenta.uid, monto: pagado };
  }

  var nueva = sumarDias(cuenta.vence, dias);
  actualizarDoc(pid, 'tecnicos/' + cuenta.uid, {
    vence: nueva,
    estado: 'activa',
    ultima_activacion: new Date().toISOString(),
    ultimo_pago: marca
  });
  crearDoc(pid, 'pagos/' + marca, {
    uid: cuenta.uid,
    email: cuenta.email || emailPagador,
    monto: pagado,
    origen: 'orders',
    orden_id: ordenId,
    creado: new Date().toISOString()
  });

  avisarAdmin(
    'Pago OptiChek acreditado',
    'Cuenta: ' + (cuenta.email || cuenta.uid) + '\n' +
      'Monto: $' + pagado.toLocaleString('es-AR') + '\n' +
      'Vence: ' + nueva + '\n' +
      'Orden ID: ' + ordenId + '\n' +
      'Origen: Checkout Pro (Orders)\n' +
      'Activacion: automatica'
  );

  return { ok: true, nota: 'acreditado', uid: cuenta.uid, vence: nueva, monto: pagado };
}

// ---------------------------------------------------------------------------
// Verificacion a pedido de la app (sin depender del webhook)
// ---------------------------------------------------------------------------

function verificarCuenta(params, cuerpo) {
  var token = cfg('MP_ACCESS_TOKEN');
  if (!token) return responder({ ok: false, error: 'Falta configurar MP_ACCESS_TOKEN.' });

  var uid = String(cuerpo.uid || params.uid || '').trim();
  if (!/^[A-Za-z0-9_-]{6,64}$/.test(uid)) {
    return responder({ ok: false, error: 'UID invalido.' });
  }

  var pid = cfg('FIREBASE_PROJECT_ID', 'opticheck-934d0');
  var precio = Number(cfg('MP_PRICE', '29990'));
  var dias = Number(cfg('DIAS_LICENCIA', '365'));

  var cuenta = leerCuenta(pid, uid);
  if (!cuenta) return responder({ ok: false, nota: 'sin_cuenta', uid: uid });

  var nota = 'sin_orden';
  var monto = null;

  // Se consulta la ultima orden creada. Si esa todavia no se pago, tambien se
  // mira la orden del ultimo pago acreditado: el cliente pudo haber pagado una
  // orden anterior y despues abrir el checkout otra vez sin pagar.
  var candidatas = [];
  var ordenId = String(cuenta.ultima_orden || '').trim();
  if (ordenId) candidatas.push(ordenId);
  var pagoPrevio = String(cuenta.ultimo_pago || '').trim();
  if (pagoPrevio.indexOf('orden_') === 0) {
    var ordenPrevia = pagoPrevio.slice('orden_'.length).trim();
    if (ordenPrevia && candidatas.indexOf(ordenPrevia) < 0) candidatas.push(ordenPrevia);
  }

  for (var i = 0; i < candidatas.length; i++) {
    try {
      var resultado = evaluarOrden(candidatas[i], pid, token, precio, dias);
      nota = resultado.nota || '';
      if (resultado.monto !== undefined) monto = resultado.monto;
      // Si esta orden se acredito (ahora o antes), no hace falta mirar otras.
      if (nota === 'acreditado' || nota === 'ya_acreditado' ||
          nota === 'activacion_reciente') {
        break;
      }
    } catch (error) {
      // Orden vieja o inexistente: no se avisa al admin para no llenarlo de
      // emails cada vez que la app consulta.
      if (!nota || nota === 'sin_orden') nota = 'orden_error';
      console.error('No se pudo consultar la orden ' + candidatas[i] + ': ' + error);
    }
  }

  var despues = leerCuenta(pid, uid) || cuenta;
  return responder({
    ok: true,
    nota: nota,
    uid: uid,
    activo: cuentaVigente(despues),
    vence: despues.vence || '',
    precio: precio,
    monto: monto
  });
}

function cuentaVigente(cuenta) {
  if (!cuenta || !cuenta.vence) return false;
  if (ESTADOS_INACTIVOS.indexOf(String(cuenta.estado || '').toLowerCase()) >= 0) return false;
  return String(cuenta.vence) >= hoyISO();
}

// ---------------------------------------------------------------------------
// Activacion a partir de un pago (payment.created / payment.updated)
// ---------------------------------------------------------------------------

function procesarPago(pagoId, pid, token, precio, dias, origen) {
  if (!pagoId) return responder({ ok: true, nota: 'sin_pago' });

  var pago = mpGet('/v1/payments/' + encodeURIComponent(pagoId), token);
  if (!pago || String(pago.status) !== 'approved') {
    return responder({ ok: true, nota: 'no_aprobado', estado: pago && pago.status });
  }
  // Un pago con devolucion parcial sigue figurando como "approved". Si ya se
  // devolvio parte de la plata, no se acredita la licencia.
  if (Number(pago.transaction_amount_refunded || 0) > 0) {
    avisarAdmin(
      'Pago OptiChek con devolucion',
      'Pago ' + pagoId + ' con $' + pago.transaction_amount_refunded + ' devueltos'
    );
    return responder({ ok: true, nota: 'pago_devuelto', estado: pago.status });
  }

  // Si el pago ya se acredito, no se vuelve a evaluar (evita alertas de monto
  // si despues cambia el precio de la licencia).
  var marca = 'pago_' + pagoId;
  if (existeDoc(pid, 'pagos/' + marca)) {
    return responder({ ok: true, nota: 'ya_acreditado' });
  }

  if (pago.currency_id && String(pago.currency_id).toUpperCase() !== 'ARS') {
    avisarAdmin('Pago OptiChek en otra moneda', 'Pago ' + pagoId + ' en ' + pago.currency_id);
    return responder({ ok: false, nota: 'moneda_incorrecta' });
  }
  if (precio > 0 && Number(pago.transaction_amount) + 0.01 < precio) {
    avisarAdmin(
      'Pago OptiChek con monto menor',
      'Pago ' + pagoId + ' por $' + pago.transaction_amount + ' (esperado $' + precio + ')'
    );
    return responder({ ok: false, nota: 'monto_incorrecto' });
  }

  var uid = String(
    (pago.metadata && pago.metadata.tecnico_id) || pago.external_reference || ''
  );
  if (uid.indexOf('oc_') === 0) uid = '';
  var emailPagador = String((pago.payer && pago.payer.email) || '');

  var cuenta = null;
  if (uid) cuenta = leerCuenta(pid, uid);
  if (!cuenta && emailPagador) cuenta = buscarCuentaPorEmail(pid, emailPagador);

  if (!cuenta) {
    avisarAdmin(
      'Pago OptiChek sin cuenta asociada',
      'Se acredito un pago pero no pudimos encontrar la cuenta.\n\n' +
        'Pagador: ' + (emailPagador || '(sin email)') + '\n' +
        'Monto: $' + pago.transaction_amount + '\n' +
        'Pago ID: ' + pagoId + '\n\n' +
        'Revisalo en Mercado Pago y activa la cuenta a mano si corresponde.'
    );
    return responder({ ok: true, nota: 'sin_cuenta' });
  }

  if (activacionReciente(cuenta, marca)) {
    return responder({ ok: true, nota: 'activacion_reciente', uid: cuenta.uid });
  }

  var nueva = sumarDias(cuenta.vence, dias);
  actualizarDoc(pid, 'tecnicos/' + cuenta.uid, {
    vence: nueva,
    estado: 'activa',
    ultima_activacion: new Date().toISOString(),
    ultimo_pago: marca
  });
  crearDoc(pid, 'pagos/' + marca, {
    uid: cuenta.uid,
    email: cuenta.email || emailPagador,
    monto: Number(pago.transaction_amount) || 0,
    origen: origen,
    pago_id: pagoId,
    creado: new Date().toISOString()
  });

  avisarAdmin(
    'Pago OptiChek acreditado',
    'Cuenta: ' + (cuenta.email || cuenta.uid) + '\n' +
      'Monto: $' + Number(pago.transaction_amount || 0).toLocaleString('es-AR') + '\n' +
      'Vence: ' + nueva + '\n' +
      'Pago ID: ' + pagoId + '\n' +
      'Origen: ' + origen + '\n' +
      'Activacion: automatica'
  );

  return responder({ ok: true, nota: 'acreditado', uid: cuenta.uid, vence: nueva });
}

// Evita acreditar dos veces la misma compra cuando Mercado Pago manda tanto la
// notificacion de la order (orden_<id>) como la del pago (pago_<id>).
// Solo frena marcas de distinto tipo: dos orders distintas pagadas con pocos
// minutos de diferencia (por ejemplo, renovar dos veces seguidas) se acreditan
// las dos.
function activacionReciente(cuenta, marca) {
  var ultima = Date.parse(cuenta.ultima_activacion || '');
  if (!ultima) return false;
  if (Date.now() - ultima > 15 * 60 * 1000) return false;
  if (!cuenta.ultimo_pago || cuenta.ultimo_pago === marca) return false;
  var tipoNuevo = String(marca).split('_')[0];
  var tipoUltimo = String(cuenta.ultimo_pago).split('_')[0];
  return tipoNuevo !== tipoUltimo;
}

function firmaValida(e, secreto, dataId) {
  var cabeceras = (e && e.headers) || {};
  var firma = cabeceras['x-signature'] || cabeceras['X-Signature'] || '';
  var requestId = cabeceras['x-request-id'] || cabeceras['X-Request-Id'] || '';
  if (!firma) return false;

  var partes = {};
  firma.split(',').forEach(function (trozo) {
    var i = trozo.indexOf('=');
    if (i > 0) partes[trozo.slice(0, i).trim()] = trozo.slice(i + 1).trim();
  });
  if (!partes.ts || !partes.v1) return false;

  // Mercado Pago puede mandar el id en minusculas en la query y en mayusculas
  // en el cuerpo (las orders usan ORD...). Se prueba con el id tal cual y en
  // minusculas para no rechazar notificaciones validas.
  var candidatos = [String(dataId), String(dataId).toLowerCase()];
  for (var i = 0; i < candidatos.length; i++) {
    var manifiesto = 'id:' + candidatos[i] + ';request-id:' + requestId + ';ts:' + partes.ts + ';';
    var bytes = Utilities.computeHmacSha256Signature(manifiesto, secreto);
    var hex = bytes.map(function (b) {
      return ('0' + (b & 0xff).toString(16)).slice(-2);
    }).join('');
    if (hex === partes.v1) return true;
  }
  return false;
}

// ---------------------------------------------------------------------------
// Mercado Pago
// ---------------------------------------------------------------------------

function mpGet(ruta, token) {
  var respuesta = UrlFetchApp.fetch('https://api.mercadopago.com' + ruta, {
    method: 'get',
    headers: { Authorization: 'Bearer ' + token },
    muteHttpExceptions: true
  });
  var texto = respuesta.getContentText();
  var datos = {};
  try { datos = JSON.parse(texto); } catch (ignorado) { datos = { raw: texto }; }
  if (respuesta.getResponseCode() >= 300) {
    throw new Error('Mercado Pago ' + respuesta.getResponseCode() + ': ' + texto.slice(0, 300));
  }
  return datos;
}

function mpPost(ruta, cuerpo, token, cabecerasExtra) {
  var cabeceras = { Authorization: 'Bearer ' + token };
  if (cabecerasExtra) {
    Object.keys(cabecerasExtra).forEach(function (clave) {
      cabeceras[clave] = cabecerasExtra[clave];
    });
  }
  var respuesta = UrlFetchApp.fetch('https://api.mercadopago.com' + ruta, {
    method: 'post',
    contentType: 'application/json',
    headers: cabeceras,
    payload: JSON.stringify(cuerpo),
    muteHttpExceptions: true
  });
  var texto = respuesta.getContentText();
  var datos = {};
  try { datos = JSON.parse(texto); } catch (ignorado) { datos = { raw: texto }; }
  if (respuesta.getResponseCode() >= 300) {
    throw new Error('Mercado Pago ' + respuesta.getResponseCode() + ': ' + texto.slice(0, 500));
  }
  return datos;
}

// ---------------------------------------------------------------------------
// Firestore (REST con el token del dueno del proyecto, sin service account)
// ---------------------------------------------------------------------------

function fsBase(pid) {
  return 'https://firestore.googleapis.com/v1/projects/' + pid + '/databases/(default)/documents/';
}

function fsCabeceras() {
  return { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() };
}

function leerCuenta(pid, uid) {
  var respuesta = UrlFetchApp.fetch(fsBase(pid) + 'tecnicos/' + encodeURIComponent(uid), {
    method: 'get',
    headers: fsCabeceras(),
    muteHttpExceptions: true
  });
  if (respuesta.getResponseCode() !== 200) return null;
  var doc = JSON.parse(respuesta.getContentText());
  var campos = doc.fields || {};
  return {
    uid: uid,
    email: campoTexto(campos, 'email'),
    vence: campoTexto(campos, 'vence'),
    estado: campoTexto(campos, 'estado'),
    ultima_activacion: campoTexto(campos, 'ultima_activacion'),
    ultimo_pago: campoTexto(campos, 'ultimo_pago'),
    ultima_orden: campoTexto(campos, 'ultima_orden')
  };
}

function buscarCuentaPorEmail(pid, email) {
  if (!email) return null;
  var consulta = {
    structuredQuery: {
      from: [{ collectionId: 'tecnicos' }],
      where: {
        fieldFilter: {
          field: { fieldPath: 'email' },
          op: 'EQUAL',
          value: { stringValue: email }
        }
      },
      limit: 1
    }
  };
  var respuesta = UrlFetchApp.fetch(fsBase(pid) + ':runQuery', {
    method: 'post',
    contentType: 'application/json',
    headers: fsCabeceras(),
    payload: JSON.stringify(consulta),
    muteHttpExceptions: true
  });
  if (respuesta.getResponseCode() !== 200) return null;
  var filas = JSON.parse(respuesta.getContentText()) || [];
  for (var i = 0; i < filas.length; i++) {
    var doc = filas[i] && filas[i].document;
    if (!doc) continue;
    var campos = doc.fields || {};
    return {
      uid: doc.name.split('/').pop(),
      email: campoTexto(campos, 'email'),
      vence: campoTexto(campos, 'vence'),
      estado: campoTexto(campos, 'estado'),
      ultima_activacion: campoTexto(campos, 'ultima_activacion'),
      ultimo_pago: campoTexto(campos, 'ultimo_pago'),
      ultima_orden: campoTexto(campos, 'ultima_orden')
    };
  }
  return null;
}

function existeDoc(pid, ruta) {
  var respuesta = UrlFetchApp.fetch(fsBase(pid) + ruta, {
    method: 'get',
    headers: fsCabeceras(),
    muteHttpExceptions: true
  });
  return respuesta.getResponseCode() === 200;
}

function actualizarDoc(pid, ruta, valores) {
  var campos = valoresAFirestore(valores);
  var mascara = Object.keys(valores).map(function (clave) {
    return 'updateMask.fieldPaths=' + encodeURIComponent(clave);
  }).join('&');
  var respuesta = UrlFetchApp.fetch(fsBase(pid) + ruta + '?' + mascara, {
    method: 'patch',
    contentType: 'application/json',
    headers: fsCabeceras(),
    payload: JSON.stringify({ fields: campos }),
    muteHttpExceptions: true
  });
  if (respuesta.getResponseCode() >= 300) {
    throw new Error('Firestore update ' + respuesta.getResponseCode() + ': ' + respuesta.getContentText().slice(0, 300));
  }
}

function crearDoc(pid, ruta, valores) {
  var respuesta = UrlFetchApp.fetch(fsBase(pid) + ruta, {
    method: 'patch',
    contentType: 'application/json',
    headers: fsCabeceras(),
    payload: JSON.stringify({ fields: valoresAFirestore(valores) }),
    muteHttpExceptions: true
  });
  if (respuesta.getResponseCode() >= 300) {
    throw new Error('Firestore create ' + respuesta.getResponseCode() + ': ' + respuesta.getContentText().slice(0, 300));
  }
}

function valoresAFirestore(valores) {
  var campos = {};
  Object.keys(valores).forEach(function (clave) {
    var valor = valores[clave];
    if (typeof valor === 'number') {
      campos[clave] = { doubleValue: valor };
    } else if (typeof valor === 'boolean') {
      campos[clave] = { booleanValue: valor };
    } else {
      campos[clave] = { stringValue: String(valor === null || valor === undefined ? '' : valor) };
    }
  });
  return campos;
}

function campoTexto(campos, nombre) {
  var campo = campos[nombre];
  if (!campo) return '';
  if (campo.stringValue !== undefined) return String(campo.stringValue);
  if (campo.timestampValue !== undefined) return String(campo.timestampValue).slice(0, 10);
  return '';
}

// ---------------------------------------------------------------------------
// Alertas al administrador
// ---------------------------------------------------------------------------

function avisarAdmin(asunto, texto) {
  var email = cfg('ADMIN_EMAIL');
  if (email) {
    try {
      MailApp.sendEmail(email, asunto, texto);
    } catch (error) {
      console.error('No se pudo enviar el email: ' + error);
    }
  }

  var tokenTelegram = cfg('TELEGRAM_BOT_TOKEN');
  var chatTelegram = cfg('TELEGRAM_CHAT_ID');
  if (tokenTelegram && chatTelegram) {
    try {
      UrlFetchApp.fetch('https://api.telegram.org/bot' + tokenTelegram + '/sendMessage', {
        method: 'post',
        contentType: 'application/json',
        payload: JSON.stringify({
          chat_id: chatTelegram,
          text: asunto + '\n\n' + texto,
          disable_web_page_preview: true
        }),
        muteHttpExceptions: true
      });
    } catch (error) {
      console.error('No se pudo enviar el Telegram: ' + error);
    }
  }
}

// ---------------------------------------------------------------------------
// Diagnostico (ejecutar a mano desde el editor de Apps Script)
// ---------------------------------------------------------------------------

function diagnosticoMP() {
  var token = cfg('MP_ACCESS_TOKEN');
  if (!token) {
    Logger.log('Falta MP_ACCESS_TOKEN en las propiedades.');
    return;
  }
  Logger.log('Token: ' + token.slice(0, 9) + '... (largo ' + token.length + ')');

  var me = UrlFetchApp.fetch('https://api.mercadopago.com/users/me', {
    headers: { Authorization: 'Bearer ' + token },
    muteHttpExceptions: true
  });
  Logger.log('users/me ' + me.getResponseCode() + ': ' + me.getContentText().slice(0, 500));

  var monto = '10.00';
  var orden = {
    type: 'online',
    processing_mode: 'manual',
    capture_mode: 'automatic_async',
    total_amount: monto,
    external_reference: 'diagnostico_optichek',
    description: 'Prueba OptiChek',
    items: [{ title: 'Prueba OptiChek', quantity: 1, unit_price: monto }]
  };
  var r = UrlFetchApp.fetch('https://api.mercadopago.com/v1/orders', {
    method: 'post',
    contentType: 'application/json',
    headers: {
      Authorization: 'Bearer ' + token,
      'X-Idempotency-Key': Utilities.getUuid()
    },
    payload: JSON.stringify(orden),
    muteHttpExceptions: true
  });
  Logger.log('orders ' + r.getResponseCode() + ': ' + r.getContentText().slice(0, 800));
}
