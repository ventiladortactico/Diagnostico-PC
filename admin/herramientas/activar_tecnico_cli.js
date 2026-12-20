/*
 * Herramienta de PRUEBA para licencias usando la sesion de Firebase CLI.
 *
 * No necesita service-account.json. Solo sirve en una PC donde ya hayas hecho:
 *
 *     firebase login
 *
 * Uso:
 *
 *     node admin/herramientas/activar_tecnico_cli.js prueba@email.com 30
 *     node admin/herramientas/activar_tecnico_cli.js prueba@email.com 2027-12-31
 *     node admin/herramientas/activar_tecnico_cli.js prueba@email.com --ver
 *     node admin/herramientas/activar_tecnico_cli.js prueba@email.com --quitar
 *     node admin/herramientas/activar_tecnico_cli.js prueba@email.com --deshabilitar
 *     node admin/herramientas/activar_tecnico_cli.js prueba@email.com --habilitar
 *     node admin/herramientas/activar_tecnico_cli.js prueba@email.com --inactivar
 *     node admin/herramientas/activar_tecnico_cli.js prueba@email.com --reactivar
 *
 * Modos:
 *   (sin flag)      activa/renueva la licencia (dias o fecha YYYY-MM-DD)
 *   --ver           muestra email, UID, vencimiento y si el acceso esta deshabilitado
 *   --quitar        deja la cuenta sin licencia (vence vacio)
 *   --deshabilitar  bloquea el inicio de sesion de la cuenta (Firebase Auth)
 *   --habilitar     vuelve a permitir el inicio de sesion
 *   --inactivar     marca la licencia como inactiva sin borrar el vencimiento
 *   --reactivar     vuelve a marcar la licencia como activa
 *
 * Para clientes reales usa activar_licencia.py con la service account.
 */

const path = require('path');
const { execSync } = require('child_process');

const PROJECT = 'opticheck-934d0';
const [, , emailArg, tiempoArg] = process.argv;

if (!emailArg) {
  console.error('Uso: node admin/herramientas/activar_tecnico_cli.js email [dias|YYYY-MM-DD|--ver|--quitar|--deshabilitar|--habilitar]');
  process.exit(2);
}

const email = emailArg.trim().toLowerCase();
const opcion = String(tiempoArg || '365').trim();
const MODOS = new Set(['--ver', '--quitar', '--deshabilitar', '--habilitar', '--inactivar', '--reactivar']);
const modo = MODOS.has(opcion.toLowerCase()) ? opcion.toLowerCase() : 'activar';
const tiempo = modo === 'activar' ? opcion : '365';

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

async function leerTecnico(uid, token) {
  const docUrl = `https://firestore.googleapis.com/v1/projects/${PROJECT}/databases/(default)/documents/tecnicos/${uid}`;
  const res = await fetch(docUrl, { headers: { Authorization: 'Bearer ' + token } });
  if (!res.ok) return { existe: false, vence: '', estado: '' };
  const data = await res.json();
  const fields = (data && data.fields) || {};
  return {
    existe: true,
    vence: (fields.vence && fields.vence.stringValue) || '',
    estado: (fields.estado && fields.estado.stringValue) || '',
  };
}

async function guardarTecnico(uid, fields, token) {
  const docUrl = `https://firestore.googleapis.com/v1/projects/${PROJECT}/databases/(default)/documents/tecnicos/${uid}`;
  const mask = Object.keys(fields).map((k) => 'updateMask.fieldPaths=' + k).join('&');
  try {
    await api(`${docUrl}?${mask}`, 'PATCH', { fields }, token);
  } catch (e) {
    if (e.status !== 404) throw e;
    await api(docUrl, 'PATCH', { fields }, token);
  }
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
    const doc = await leerTecnico(uid, token);
    const deshabilitada = !!user.disabled;

    if (modo === '--ver') {
      console.log('');
      console.log('ESTADO DE LA CUENTA');
      console.log('  Email:        ' + email);
      console.log('  UID:          ' + uid);
      console.log('  Nombre:       ' + nombre);
      console.log('  Vence:        ' + (doc.vence || '(sin licencia)'));
      console.log('  Estado:       ' + (doc.estado || '(sin estado)'));
      console.log('  Deshabilitada: ' + (deshabilitada ? 'SI' : 'no'));
      console.log('');
      return;
    }

    if (modo === '--deshabilitar' || modo === '--habilitar') {
      const bloquear = modo === '--deshabilitar';
      await api(
        `https://identitytoolkit.googleapis.com/v1/projects/${PROJECT}/accounts:update`,
        'POST',
        { localId: uid, disableUser: bloquear },
        token
      );
      console.log('');
      console.log(bloquear ? 'CUENTA DESHABILITADA' : 'CUENTA HABILITADA');
      console.log('  Email: ' + email);
      console.log('  UID:   ' + uid);
      if (bloquear) {
        console.log('');
        console.log('La cuenta ya no puede iniciar sesion ni renovar el token.');
        console.log('La app puede seguir abierta con la sesion en cache hasta la proxima validacion.');
      }
      console.log('');
      return;
    }

    if (modo === '--inactivar' || modo === '--reactivar') {
      const nuevoEstado = modo === '--inactivar' ? 'inactivo' : 'activa';
      await guardarTecnico(uid, { estado: { stringValue: nuevoEstado } }, token);
      console.log('');
      console.log('ESTADO DE LICENCIA ACTUALIZADO');
      console.log('  Email:  ' + email);
      console.log('  UID:    ' + uid);
      console.log('  Vence:  ' + (doc.vence || '(sin licencia)'));
      console.log('  Estado: ' + nuevoEstado);
      console.log('');
      return;
    }

    if (modo === '--quitar') {
      await guardarTecnico(
        uid,
        {
          vence: { stringValue: '' },
          estado: { stringValue: '' },
        },
        token
      );
      console.log('');
      console.log('LICENCIA QUITADA');
      console.log('  Email: ' + email);
      console.log('  UID:   ' + uid);
      console.log('  Antes: ' + (doc.vence || '(sin licencia)'));
      console.log('');
      console.log('En la app, "Ya pague, verificar" debe dejar la cuenta sin modo tecnico.');
      console.log('');
      return;
    }

    if (!user.emailVerified) {
      await api(
        `https://identitytoolkit.googleapis.com/v1/projects/${PROJECT}/accounts:update`,
        'POST',
        { localId: uid, emailVerified: true },
        token
      );
    }

    const vence = fechaVence();
    const fields = {
      email: { stringValue: email },
      vence: { stringValue: vence },
      estado: { stringValue: 'activa' },
    };
    if (!doc.existe) {
      fields.nombre = { stringValue: nombre };
      fields.whatsapp = { stringValue: '' };
      fields.logo_url = { stringValue: '' };
      fields.color = { stringValue: '#2563eb' };
      fields.creado_en = { timestampValue: new Date().toISOString() };
    }

    await guardarTecnico(uid, fields, token);

    console.log('');
    console.log('TECNICO DE PRUEBA ACTIVADO');
    console.log('  Email:  ' + email);
    console.log('  Nombre: ' + nombre);
    console.log('  Vence:  ' + vence);
    console.log('  Email verificado: si');
    console.log('');
    console.log('En la app, "Ya pague, verificar" debe activar el modo tecnico.');
    console.log('');
  } catch (e) {
    console.error('ERROR', e && e.message ? e.message : e);
    process.exit(1);
  }
})();
