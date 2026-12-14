/*
 * Devuelve un access token de la sesion de Firebase CLI.
 *
 * Lo usa admin/admin_gui.py cuando no hay service-account.json.
 * No imprime nada mas que el token (sin saltos de linea) para que Python
 * pueda leerlo directamente.
 *
 * Requiere:
 *   - Node.js
 *   - firebase-tools instalado globalmente
 *   - haber hecho "firebase login" en esta PC
 */

const path = require('path');
const { execSync } = require('child_process');

(async () => {
  try {
    const root = execSync('npm root -g', { encoding: 'utf8' }).trim();
    const auth = require(path.join(root, 'firebase-tools/lib/auth'));
    const cuenta = auth.getGlobalDefaultAccount();
    if (!cuenta) {
      throw new Error('No hay sesion de Firebase CLI. Ejecuta: firebase login');
    }
    const token = await auth.getAccessToken(cuenta.tokens.refresh_token, []);
    if (!token || !token.access_token) {
      throw new Error('Firebase CLI no devolvio un access token.');
    }
    process.stdout.write(token.access_token);
  } catch (e) {
    console.error(e && e.message ? e.message : String(e));
    process.exit(1);
  }
})();
