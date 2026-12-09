/*
 * Activa una licencia de prueba usando la sesion de Firebase CLI.
 *
 * No necesita service-account.json. Solo sirve en una PC donde ya hayas hecho:
 *
 *     firebase login
 *
 * Uso:
 *
 *     node admin/herramientas/activar_tecnico_cli.js prueba@email.com 30
 *     node admin/herramientas/activar_tecnico_cli.js prueba@email.com 2027-12-31
 *
 * Hace tres cosas:
 *   1. Busca la cuenta por email en Firebase Auth.
 *   2. Marca el email como verificado (para que pueda entrar sin confirmar).
 *   3. Escribe vence y estado=activa en Firestore.
 *
 * Es solo para pruebas. Para clientes reales usa activar_licencia.py con la
 * service account y sin --verificar.
 */

const path = require('path');
const { execSync } = require('child_process');

const PROJECT = 'opticheck-934d0';
const [, , emailArg, tiempoArg] = process.argv;

if (!emailArg) {
  console.error('Uso: node admin/herramientas/activar_tecnico_cli.js email [dias|YYYY-MM-DD]');
  process.exit(2);
}

const email = emailArg.trim().toLowerCase();
const tiempo = String(tiempoArg || '365').trim();

function fechaVence() {
  if (/^\d{4}-\d{2}-\d{2}$/.test(tiempo)) return tiempo;
  const dias = Number(tiempo);
  const d = new Date();
  d.setDate(d.getDate() + (Number.isFinite(dias) && dias > 0 ? dias : 365));
  return d.toISOString().slice(0, 10);
}

async function getToken() {
  const root = execSync('npm root -g', { encoding: 'utf8' }).trim();
  const auth = require(path.join(root, 'firebase-tools/lib/auth'));
  const acct = auth.getGlobalDefaultAccount();
  if (!acct) {
    throw new Error('No hay sesion de Firebase CLI. Ejecuta: firebase login');
  }
  const tok = await auth.getAccessToken(acct.tokens.refresh_token, []);
  if (!tok || !tok.access_token) {
    throw new Error('No se pudo obtener el token de Firebase CLI.');
  }
  return tok.access_token;
}

async function api(url, method, body, token) {
  const res = await fetch(url, {
    method,
    headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (_) { data = text; }
  if (!res.ok) {
    const err = new Error('HTTP ' + res.status + ': ' + (typeof data === 'string' ? data : JSON.stringify(data)));
    err.status = res.status;
    throw err;
  }
  return data;
}

(async () => {
  try {
    const token = await getToken();

    const lookup = await api(
      `https://identitytoolkit.googleapis.com/v1/projects/${PROJECT}/accounts:lookup`,
      'POST',
      { email: [email] },
      token
    );
    if (!lookup.users || !lookup.users.length) {
      console.error('ERROR: no existe una cuenta con ese email.');
      console.error('La persona tiene que registrarse desde la app primero.');
      process.exit(1);
    }

    const user = lookup.users[0];
    const uid = user.localId;
    const nombre = user.displayName || 'Tecnico';

    if (!user.emailVerified) {
      await api(
        `https://identitytoolkit.googleapis.com/v1/projects/${PROJECT}/accounts:update`,
        'POST',
        { localId: uid, emailVerified: true },
        token
      );
    }

    const vence = fechaVence();
    const docUrl = `https://firestore.googleapis.com/v1/projects/${PROJECT}/databases/(default)/documents/tecnicos/${uid}`;
    const getRes = await fetch(docUrl, { headers: { Authorization: 'Bearer ' + token } });
    const existe = getRes.ok;

    const fields = {
      email: { stringValue: email },
      vence: { stringValue: vence },
      estado: { stringValue: 'activa' },
    };
    if (!existe) {
      fields.nombre = { stringValue: nombre };
      fields.whatsapp = { stringValue: '' };
      fields.logo_url = { stringValue: '' };
      fields.color = { stringValue: '#2563eb' };
      fields.creado_en = { timestampValue: new Date().toISOString() };
    }

    const mask = Object.keys(fields).map((k) => 'updateMask.fieldPaths=' + k).join('&');
    try {
      await api(`${docUrl}?${mask}`, 'PATCH', { fields }, token);
    } catch (e) {
      if (e.status !== 404) throw e;
      await api(docUrl, 'PATCH', { fields }, token);
    }

    console.log('');
    console.log('TECNICO DE PRUEBA ACTIVADO');
    console.log('  Email:  ' + email);
    console.log('  Nombre: ' + nombre);
    console.log('  Vence:  ' + vence);
    console.log('  Email verificado: si');
    console.log('');
    console.log('La persona ya puede iniciar sesion en la app.');
  } catch (e) {
    console.error('ERROR', e && e.message ? e.message : e);
    process.exit(1);
  }
})();
