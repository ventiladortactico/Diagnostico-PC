// OptiChek: backend de cuentas, licencias y pagos sobre Firebase.
//
// Endpoints HTTPS (todos en southamerica-east1):
//   POST /checkoutUser   -> crea preferencia de Mercado Pago y devuelve init_point
//   POST /checkoutQr     -> crea orden QR dinamica y devuelve qr_data
//   POST /mpWebhook      -> webhook de Mercado Pago (sin auth, con firma)
//   GET  /pagoResultado  -> pagina simple de vuelta desde Mercado Pago
//   POST /canjearClave   -> canjea una clave de activacion (requiere sesion)
//
// Secretos:
//   MP_ACCESS_TOKEN    (obligatorio)
//   MP_WEBHOOK_SECRET  (obligatorio para validar la firma del webhook)
// Parametros:
//   MP_PRICE  (default 29990)
//   MP_POS_ID (default vacio: el QR queda deshabilitado hasta configurarlo)

import { createHmac, randomUUID, timingSafeEqual } from "crypto";
import { initializeApp } from "firebase-admin/app";
import { getAuth } from "firebase-admin/auth";
import { FieldValue, getFirestore } from "firebase-admin/firestore";
import { onRequest } from "firebase-functions/v2/https";
import { defineSecret, defineString } from "firebase-functions/params";

initializeApp();

const db = getFirestore();
const REGION = "southamerica-east1";
const DIAS_LICENCIA = 365;
const MP_ACCESS_TOKEN = defineSecret("MP_ACCESS_TOKEN");
const MP_WEBHOOK_SECRET = defineSecret("MP_WEBHOOK_SECRET");
const MP_PRICE = defineString("MP_PRICE", { default: "29990" });
const MP_POS_ID = defineString("MP_POS_ID", { default: "" });
// Opcionales: si estan cargados en functions/.env, se avisa al admin por Telegram.
const TELEGRAM_BOT_TOKEN = defineString("TELEGRAM_BOT_TOKEN", { default: "" });
const TELEGRAM_CHAT_ID = defineString("TELEGRAM_CHAT_ID", { default: "" });

function projectId(): string {
  return process.env.GCLOUD_PROJECT || process.env.GCP_PROJECT || "opticheck-934d0";
}

function baseUrl(): string {
  return `https://${REGION}-${projectId()}.cloudfunctions.net`;
}

function enviar(res: any, status: number, obj: any) {
  return res.status(status).json(obj);
}

async function mp(path: string, body?: any, extraHeaders?: Record<string, string>) {
  const headers: Record<string, string> = {
    Authorization: `Bearer ${MP_ACCESS_TOKEN.value()}`,
    "Content-Type": "application/json",
    ...(extraHeaders || {}),
  };
  const r = await fetch(`https://api.mercadopago.com${path}`, {
    method: body ? "POST" : "GET",
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const texto = await r.text();
  let datos: any = {};
  try {
    datos = texto ? JSON.parse(texto) : {};
  } catch {
    datos = { raw: texto };
  }
  if (!r.ok) {
    console.error("Mercado Pago error", r.status, texto.slice(0, 1000));
  }
  return datos;
}

async function avisarPago(uid: string, monto: number, origen: string): Promise<void> {
  const tokenTelegram = TELEGRAM_BOT_TOKEN.value();
  const chatTelegram = TELEGRAM_CHAT_ID.value();
  if (!tokenTelegram || !chatTelegram) return;
  let email = uid;
  let vence = "";
  try {
    const snap = await db.doc(`tecnicos/${uid}`).get();
    email = String(snap.get("email") || uid);
    vence = String(snap.get("vence") || "");
  } catch (e) {
    console.error("avisarPago perfil", e);
  }
  const texto = [
    `Pago acreditado (${origen})`,
    `Cuenta: ${email}`,
    `Monto: $${Number(monto || 0).toLocaleString("es-AR")}`,
    `Vence: ${vence || "(sin fecha)"}`,
  ].join("\n");
  try {
    const r = await fetch(
      `https://api.telegram.org/bot${tokenTelegram}/sendMessage`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          chat_id: chatTelegram,
          text: texto,
          disable_web_page_preview: true,
        }),
      },
    );
    if (!r.ok) {
      console.error("Telegram", r.status, (await r.text()).slice(0, 300));
    }
  } catch (e) {
    console.error("Telegram", e);
  }
}

function sumarDias(fecha: string, dias: number): string {
  const d = new Date(`${fecha}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + dias);
  return d.toISOString().slice(0, 10);
}

function hoy(): string {
  // Fecha local de Argentina (no UTC), para no adelantar/atrasar un dia
  // cuando el pago entra cerca de la medianoche.
  const partes = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Argentina/Buenos_Aires",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const valor = (tipo: string) => partes.find((p) => p.type === tipo)?.value || "";
  return `${valor("year")}-${valor("month")}-${valor("day")}`;
}

function firmaWebhookValida(req: any, dataId: string): boolean {
  const secreto = MP_WEBHOOK_SECRET.value();
  if (!secreto) {
    console.error("MP_WEBHOOK_SECRET vacio: no se puede validar la firma");
    return false;
  }
  const firma = String(req.headers["x-signature"] || "");
  const requestId = String(req.headers["x-request-id"] || "");

  // Las notificaciones IPN viejas no traen firma. Igual validamos el pago
  // contra la API de Mercado Pago con nuestro token y usamos idempotencia,
  // asi que no se puede inventar una acreditacion.
  if (!firma) return true;

  const partes: Record<string, string> = {};
  for (const trozo of firma.split(",")) {
    const [clave, valor] = trozo.split("=");
    if (clave && valor) partes[clave.trim()] = valor.trim();
  }
  const ts = partes["ts"];
  const v1 = partes["v1"];
  if (!ts || !v1) return false;

  // Manifiesto oficial: se omiten los valores que no vinieron y el data.id
  // alfanumerico va siempre en minusculas.
  const trozos: string[] = [];
  if (dataId) trozos.push(`id:${dataId.toLowerCase()}`);
  if (requestId) trozos.push(`request-id:${requestId}`);
  trozos.push(`ts:${ts}`);
  const manifiesto = trozos.join(";") + ";";

  const esperado = createHmac("sha256", secreto).update(manifiesto).digest("hex");
  const a = Buffer.from(esperado);
  const b = Buffer.from(v1);
  return a.length === b.length && timingSafeEqual(a, b);
}

async function uidDeToken(req: any): Promise<string> {
  const token = String(req.headers.authorization || "").replace(/^Bearer\s+/i, "").trim();
  if (!token) return "";
  try {
    const datos = await getAuth().verifyIdToken(token);
    return datos.uid;
  } catch {
    return "";
  }
}

async function acreditarLicencia(uid: string, marca: string, monto: number): Promise<boolean> {
  const pagoRef = db.doc(`pagos/${marca}`);
  const tecRef = db.doc(`tecnicos/${uid}`);
  return db.runTransaction(async (tx) => {
    const pagoSnap = await tx.get(pagoRef);
    if (pagoSnap.exists) return false;

    const tecSnap = await tx.get(tecRef);
    if (!tecSnap.exists) throw new Error("TECNICO_NO_EXISTE");

    const actual = String(tecSnap.get("vence") || "");
    const base = actual && actual > hoy() ? actual : hoy();
    const nueva = sumarDias(base, DIAS_LICENCIA);

    tx.set(pagoRef, {
      uid,
      marca,
      monto,
      creado_en: FieldValue.serverTimestamp(),
    });
    tx.update(tecRef, { vence: nueva, estado: "activa" });
    tx.set(db.collection("suscripciones").doc(), {
      tecnico_id: uid,
      vence: nueva,
      estado: "renovada",
      creado_en: FieldValue.serverTimestamp(),
    });
    return true;
  });
}

export const canjearClave = onRequest(
  { region: REGION, cors: false },
  async (req, res) => {
    if (req.method !== "POST") return enviar(res, 405, { error: "METODO_NO_PERMITIDO" });

    const uid = await uidDeToken(req);
    if (!uid) return enviar(res, 401, { error: "AUTH_REQUERIDA" });

    const clave = String(req.body?.clave || "").trim().toUpperCase();
    if (!clave) return enviar(res, 400, { error: "CLAVE_REQUERIDA" });

    const claveRef = db.doc(`claves_activacion/${clave}`);
    const tecRef = db.doc(`tecnicos/${uid}`);

    try {
      const nueva = await db.runTransaction(async (tx) => {
        const claveSnap = await tx.get(claveRef);
        if (!claveSnap.exists) throw new Error("CLAVE_INVALIDA_O_USADA");

        const datos = claveSnap.data() || {};
        if (datos.canjeara === true || datos.canjeada === true) {
          throw new Error("CLAVE_INVALIDA_O_USADA");
        }
        const dias = Number(datos.dias) || DIAS_LICENCIA;

        const tecSnap = await tx.get(tecRef);
        if (!tecSnap.exists) throw new Error("TECNICO_NO_EXISTE");

        const actual = String(tecSnap.get("vence") || "");
        const base = actual && actual > hoy() ? actual : hoy();
        const nuevaFecha = sumarDias(base, dias);

        tx.update(claveRef, {
          canjeada: true,
          canjeada_por: uid,
          canjeada_en: FieldValue.serverTimestamp(),
        });
        tx.update(tecRef, { vence: nuevaFecha, estado: "activa" });
        tx.set(db.collection("suscripciones").doc(), {
          tecnico_id: uid,
          vence: nuevaFecha,
          estado: "canjeada",
          creado_en: FieldValue.serverTimestamp(),
        });
        return nuevaFecha;
      });
      return enviar(res, 200, { ok: true, vence: nueva });
    } catch (e: any) {
      const msg = String(e?.message || "");
      if (msg === "CLAVE_INVALIDA_O_USADA") return enviar(res, 400, { error: msg });
      if (msg === "TECNICO_NO_EXISTE") return enviar(res, 404, { error: msg });
      console.error("canjearClave", e);
      return enviar(res, 500, { error: "DB_ERROR" });
    }
  },
);

export const checkoutUser = onRequest(
  { region: REGION, cors: false, secrets: [MP_ACCESS_TOKEN] },
  async (req, res) => {
    if (req.method !== "POST") return enviar(res, 405, { error: "METODO_NO_PERMITIDO" });

    const uid = await uidDeToken(req);
    if (!uid) return enviar(res, 401, { error: "AUTH_REQUERIDA" });

    const precio = Number(MP_PRICE.value());
    if (!(precio > 0)) return enviar(res, 500, { error: "PRICE_NO_CONFIGURADO" });

    const pref = await mp("/checkout/preferences", {
      items: [
        {
          title: "Suscripcion OptiChek - 1 anio",
          quantity: 1,
          currency_id: "ARS",
          unit_price: precio,
        },
      ],
      external_reference: uid,
      metadata: { tecnico_id: uid },
      notification_url: `${baseUrl()}/mpWebhook`,
      auto_return: "approved",
      back_urls: {
        success: `${baseUrl()}/pagoResultado`,
        pending: `${baseUrl()}/pagoResultado`,
        failure: `${baseUrl()}/pagoResultado`,
      },
    });

    if (!pref.init_point) {
      console.error("MP preferencia", JSON.stringify(pref).slice(0, 1000));
      return enviar(res, 502, {
        error: "MP_ERROR",
        detail: String(pref.message || pref.error || "").slice(0, 500),
      });
    }
    return enviar(res, 200, { init_point: pref.init_point, precio });
  },
);

export const checkoutQr = onRequest(
  { region: REGION, cors: false, secrets: [MP_ACCESS_TOKEN] },
  async (req, res) => {
    if (req.method !== "POST") return enviar(res, 405, { error: "METODO_NO_PERMITIDO" });

    const uid = await uidDeToken(req);
    if (!uid) return enviar(res, 401, { error: "AUTH_REQUERIDA" });

    const precio = Number(MP_PRICE.value());
    if (!(precio > 0)) return enviar(res, 500, { error: "PRICE_NO_CONFIGURADO" });

    const posId = MP_POS_ID.value();
    if (!posId) return enviar(res, 500, { error: "POS_NO_CONFIGURADO" });

    const extRef = `oc_${uid}_${randomUUID().replace(/-/g, "").slice(0, 12)}`;
    const body = {
      type: "qr",
      total_amount: String(precio),
      description: "Suscripcion OptiChek - 1 anio",
      external_reference: extRef,
      expiration_time: "PT30M",
      config: { qr: { external_pos_id: posId, mode: "dynamic" } },
      transactions: { payments: [{ amount: String(precio) }] },
    };

    const datos = await mp("/v1/orders", body, { "X-Idempotency-Key": randomUUID() });
    const qrData = datos?.type_response?.qr_data;
    const orderId = datos?.id;
    if (!qrData || !orderId) {
      console.error("MP orden QR", JSON.stringify(datos).slice(0, 1000));
      return enviar(res, 502, {
        error: "MP_ERROR",
        detail: JSON.stringify(datos).slice(0, 500),
      });
    }

    // Sin este mapa el webhook no puede saber a que tecnico acreditarle el QR.
    await db.doc(`ordenes/${orderId}`).set({
      tecnico_id: uid,
      external_reference: extRef,
      creado_en: FieldValue.serverTimestamp(),
    });

    return enviar(res, 200, {
      qr_data: qrData,
      order_id: orderId,
      external_reference: extRef,
      precio,
    });
  },
);

export const mpWebhook = onRequest(
  { region: REGION, cors: false, secrets: [MP_ACCESS_TOKEN, MP_WEBHOOK_SECRET] },
  async (req, res) => {
    if (req.method !== "POST") return enviar(res, 405, { error: "METODO_NO_PERMITIDO" });

    const cuerpo: any = req.body || {};
    // Los webhooks nuevos mandan ?type=..., los viejos ?topic=...
    const topic = String(req.query.type || req.query.topic || cuerpo.type || cuerpo.topic || "");
    const dataId = String(
      req.query["data.id"] || req.query.id || cuerpo?.data?.id || cuerpo?.id || "",
    );

    if (!firmaWebhookValida(req, dataId)) {
      return enviar(res, 401, { ok: false, error: "FIRMA_INVALIDA" });
    }

    const precio = Number(MP_PRICE.value());

    if (topic === "payment" || (!topic && cuerpo?.data?.id)) {
      const pagoId = dataId;
      if (!pagoId) return enviar(res, 200, { ok: true });

      const pago = await mp(`/v1/payments/${pagoId}`);
      if (pago.status !== "approved") {
        return enviar(res, 200, { ok: true, nota: "no_aprobado" });
      }
      if (pago.currency_id && String(pago.currency_id).toUpperCase() !== "ARS") {
        console.error("Pago en moneda distinta a ARS", pagoId, pago.currency_id);
        return enviar(res, 200, { ok: false, nota: "moneda_incorrecta" });
      }

      const uid = String(pago?.metadata?.tecnico_id || pago?.external_reference || "");
      if (!uid) return enviar(res, 200, { ok: false, nota: "sin_referencia" });
      // Un pago de QR trae la referencia oc_...; lo acredita el webhook de orden.
      if (uid.startsWith("oc_")) return enviar(res, 200, { ok: true, nota: "orden_qr" });

      if (precio > 0 && Number(pago.transaction_amount) + 0.01 < precio) {
        console.error("Pago con monto menor al precio", pagoId, pago.transaction_amount, precio);
        return enviar(res, 200, { ok: false, nota: "monto_incorrecto" });
      }

      const marca = `pago_${pagoId}`;
      try {
        const nuevo = await acreditarLicencia(uid, marca, Number(pago.transaction_amount) || 0);
        if (nuevo) {
          await avisarPago(uid, Number(pago.transaction_amount) || 0, "tarjeta / checkout");
        }
        return enviar(res, 200, { ok: true, nota: nuevo ? "acreditado" : "ya_acreditado" });
      } catch (e: any) {
        if (String(e?.message || "") === "TECNICO_NO_EXISTE") {
          return enviar(res, 200, { ok: false, nota: "tecnico_no_existe" });
        }
        console.error("acreditar pago", e);
        return enviar(res, 500, { ok: false, error: "DB_ERROR" });
      }
    }

    if (topic === "order") {
      const orderId = dataId;
      if (!orderId) return enviar(res, 200, { ok: true });

      const order = await mp(`/v1/orders/${orderId}`);
      // La Orders API marca las ordenes pagadas como "processed".
      if (order.status !== "processed" && order.status !== "paid") {
        return enviar(res, 200, { ok: true, nota: "order_not_paid" });
      }
      if (precio > 0 && Number(order.total_amount) + 0.01 < precio) {
        console.error("Orden con monto menor al precio", orderId, order.total_amount, precio);
        return enviar(res, 200, { ok: false, nota: "monto_incorrecto" });
      }

      const pagos = order?.transactions?.payments || [];
      let uid = "";

      const ordenSnap = await db.doc(`ordenes/${orderId}`).get();
      if (ordenSnap.exists) uid = String(ordenSnap.get("tecnico_id") || "");

      if (!uid) {
        const extRef = String(order.external_reference || "");
        const m = extRef.match(/^oc_([^_]+)_/);
        if (m) uid = m[1];
      }

      if (!uid && pagos.length > 0 && pagos[0].id) {
        const pago = await mp(`/v1/payments/${pagos[0].id}`);
        uid = String(pago?.metadata?.tecnico_id || pago?.external_reference || "");
      }

      if (!uid || uid.startsWith("oc_")) {
        return enviar(res, 200, { ok: false, nota: "sin_referencia" });
      }

      const marca = pagos.length > 0 && pagos[0].id ? `pago_${pagos[0].id}` : `order_${orderId}`;
      try {
        const nuevo = await acreditarLicencia(uid, marca, Number(order.total_amount) || 0);
        if (nuevo) {
          await avisarPago(uid, Number(order.total_amount) || 0, "QR / orden");
        }
        return enviar(res, 200, { ok: true, nota: nuevo ? "acreditado" : "ya_acreditado" });
      } catch (e: any) {
        if (String(e?.message || "") === "TECNICO_NO_EXISTE") {
          return enviar(res, 200, { ok: false, nota: "tecnico_no_existe" });
        }
        console.error("acreditar orden", e);
        return enviar(res, 500, { ok: false, error: "DB_ERROR" });
      }
    }

    return enviar(res, 200, { ok: true });
  },
);

export const pagoResultado = onRequest(
  { region: REGION, cors: false },
  async (req, res) => {
    const estado = String(req.query.status || req.query.collection_status || "");
    let titulo = "Pago acreditado";
    let texto = "OptiChek se activa automáticamente. Volvé a la app: en unos segundos vas a ver el modo técnico habilitado.";
    if (estado === "failure" || estado === "rejected") {
      titulo = "El pago no se completó";
      texto = "Mercado Pago rechazó o canceló el pago. Volvé a OptiChek e intentá de nuevo.";
    } else if (estado === "pending" || estado === "in_process") {
      titulo = "Pago pendiente";
      texto = "Mercado Pago todavía está procesando el pago. Cuando se acredite, OptiChek se activa solo.";
    }
    res.status(200).send(`<!doctype html>
<html lang="es">
<head><meta charset="utf-8"><title>OptiChek - Pago</title>
<style>
  body{font-family:Segoe UI,Arial,sans-serif;background:#0b0f17;color:#f8fafc;
       display:flex;align-items:center;justify-content:center;height:100vh;margin:0}
  .caja{background:#111827;border:1px solid #334155;border-radius:14px;padding:34px 40px;text-align:center}
  h1{font-size:22px;margin:0 0 10px} p{color:#94a3b8;margin:0 0 18px}
</style></head>
<body><div class="caja">
<h1>${titulo}</h1>
<p>${texto}</p>
<p style="font-size:13px">Podes cerrar esta pestaña.</p>
</div></body></html>`);
  },
);
