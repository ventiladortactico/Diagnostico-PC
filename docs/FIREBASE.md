# Backend Firebase de OptiChek

La app usa **Firebase Auth** para las cuentas y **Firestore** para perfiles y
licencias. Los datos de los escaneos siguen siendo locales.

Hay dos modos:

| Modo | `MODO_MANUAL` | Requiere Blaze | Activación |
|---|---|---|---|
| Manual (actual) | `True` | No | El creador corre `activar_licencia.py` |
| Automático | `False` | Sí | Cloud Functions + Mercado Pago |

En modo manual no se usan Cloud Functions: el cliente paga por el link de
Mercado Pago y el creador activa la licencia a mano. Todo lo de Cloud Functions
que aparece en esta guía queda como referencia para el modo automático.

## 1. Proyecto

- Proyecto: `opticheck-934d0`
- Región de las funciones: `southamerica-east1`
- Los valores públicos están en `firebase_config.py`. Se pueden sobreescribir
  sin recompilar con `OPTICHEK_FIREBASE_API_KEY`, `OPTICHEK_FIREBASE_PROJECT_ID`
  y `OPTICHEK_FIREBASE_REGION`.

**Modo actual: manual (sin Blaze).** `firebase_config.py` tiene
`MODO_MANUAL = True`: la app no llama a Cloud Functions. El cliente paga por el
link de Mercado Pago y el creador activa la licencia con `activar_licencia.py`.
Si más adelante activás Blaze, poné `MODO_MANUAL = False` y desplegá las
funciones para volver al pago automático.

## 2. Habilitar en la consola de Firebase

1. **Authentication → Sign-in method**: habilitar *Email/Password*.
2. **Authentication → Templates**: revisar los emails de verificación y de
   restablecimiento de contraseña.
3. **Firestore Database**: crear la base en modo producción.
4. **Authentication → Settings → Authorized domains**: agregar el dominio del
   proyecto (`opticheck-934d0.firebaseapp.com`).
5. Plan **Blaze** solo si vas a usar Cloud Functions (pago automático). En
   `MODO_MANUAL = True` no hace falta.

## 3. Reglas e índices

```bat
firebase deploy --only firestore:rules,firestore:indexes
```

`firestore.rules` deja que cada técnico lea y edite **solo su perfil**, y
bloquea por completo `claves_activacion`, `pagos` y `ordenes`. La licencia
(`vence`) solo la escribe el backend.

## 4. Secretos y variables de las funciones (solo con Blaze)

Si estás en modo manual, salteá esta sección.

```bat
firebase functions:secrets:set MP_ACCESS_TOKEN
firebase functions:secrets:set MP_WEBHOOK_SECRET
```

`MP_WEBHOOK_SECRET` es la clave secreta del webhook de Mercado Pago (la misma
que se configura en el panel de MP). Sin ella el webhook rechaza todo.

Variables no secretas (en `functions/.env`, copiar de `.env.example`):

| Variable | Default | Descripción |
|---|---|---|
| `MP_PRICE` | `29990` | Precio de la licencia anual en ARS |
| `MP_POS_ID` | vacío | `external_pos_id` de la caja QR. Vacío = QR deshabilitado |

## 5. Desplegar (solo con Blaze)

Esta sección es solo para el modo automático. Si `MODO_MANUAL = True`, salteala.

```bat
cd functions
npm install
npm run build
cd ..
firebase deploy --only functions
```

Endpoints desplegados:

| Función | Uso |
|---|---|
| `canjearClave` | Canjea una clave de activación (requiere sesión) |
| `checkoutUser` | Crea la preferencia de pago con tarjeta y devuelve `init_point` |
| `checkoutQr` | Crea la orden QR dinámica y guarda `ordenes/{orderId}` |
| `mpWebhook` | Webhook de Mercado Pago (firma + idempotencia) |
| `pagoResultado` | Página de vuelta desde Mercado Pago |

## 6. Activar licencias

### Modo manual (sin Blaze)

El cliente paga por el link de Mercado Pago, te envía su email y vos corrés:

```bat
pip install -r admin/requirements-admin.txt
set FIREBASE_SERVICE_ACCOUNT=C:\ruta\service-account.json

python admin/activar_licencia.py cliente@email.com 365
python admin/activar_licencia.py cliente@email.com --vence 2027-12-08
python admin/activar_licencia.py cliente@email.com --ver
python admin/activar_licencia.py cliente@email.com --quitar
python admin/activar_licencia.py cliente@email.com --deshabilitar
python admin/activar_licencia.py cliente@email.com --habilitar
python admin/activar_licencia.py cliente@email.com --inactivar
python admin/activar_licencia.py cliente@email.com --reactivar
```

Para obtener la service account (no requiere Blaze):

1. Consola de Firebase → ⚙️ **Configuración del proyecto** → **Cuentas de servicio**.
2. **Generar nueva clave privada** → se descarga un `.json`.
3. Guardalo fuera del repositorio y apuntá `FIREBASE_SERVICE_ACCOUNT` a esa ruta.

Después, el cliente presiona **“Ya pagué, verificar”** en la app y se activa.
El email de contacto y el link de pago se configuran en `firebase_config.py`
(`CONTACTO_EMAIL`, `LINK_PAGO`, `PRECIO_TEXTO`).

### Licencias de prueba gratis

Un "técnico" es simplemente una cuenta con `vence` en el futuro. No hay un rol
aparte ni hace falta pagar: el script de activación no cobra nada, solo escribe
la fecha.

Flujo para probar con varias personas:

1. La persona abre `OptiChek.exe` y crea su cuenta desde **Modo técnico →
   Crear cuenta** (email, contraseña y nombre).
2. Te pasa su email.
3. Vos activás su licencia:
   - **`admin/Hacer_Tecnico.bat`** (recomendado): pide email, días y si querés
     verificar el email. Requiere `service-account.json` en la carpeta `admin` (junto a los `.bat`)
     proyecto.
   - **`admin/Hacer_Tecnico_Sin_Service_Account.bat`**: usa la sesión de
     `firebase login` de esta PC. Sirve para pruebas rápidas, sin descargar la
     service account. Requiere Node.js y la CLI de Firebase logueada; solo
     funciona en la PC del creador.
4. La persona inicia sesión y ya entra como técnico.

Para cuentas de prueba, respondé **s** cuando pregunte si marcar el email como
verificado: así pueden entrar sin confirmar el correo. Para clientes reales,
dejá **n** y que confirmen su email normalmente.

Para dar de baja una licencia de prueba:

```bat
python admin/activar_licencia.py email@ejemplo.com --quitar
```

Con la sesión de Firebase CLI (sin service account):

```bat
node admin/herramientas/activar_tecnico_cli.js email@ejemplo.com --ver
node admin/herramientas/activar_tecnico_cli.js email@ejemplo.com --quitar
node admin/herramientas/activar_tecnico_cli.js email@ejemplo.com --deshabilitar
node admin/herramientas/activar_tecnico_cli.js email@ejemplo.com --habilitar
node admin/herramientas/activar_tecnico_cli.js email@ejemplo.com --inactivar
node admin/herramientas/activar_tecnico_cli.js email@ejemplo.com --reactivar
```

La app considera **inactiva** una cuenta cuando el campo `estado` vale
`inactivo`, `suspendido`, `bloqueado` o `baja` (sin importar el vencimiento).
Para volver a habilitarla, usá `--reactivar` o activala de nuevo con días.

### Probar “Ya pagué, verificar” y la renovación

1. **Cuenta inactiva (sin licencia):** corré `--quitar`. En la app, *Modo técnico
   → Ya pagué, verificar* debe seguir mostrando que no está activada.
2. **Cuenta inactiva (conservando el vencimiento):** corré `--inactivar`. La app
   debe dejar de mostrar el modo técnico al validar. Para volver, corré
   `--reactivar`.
3. **Reactivar / renovar:** corré `activar_licencia.py email 365` (o el script
   Node con días). En la app, *Ya pagué, verificar* debe activar el modo técnico
   sin cerrar sesión.
4. **Cuenta bloqueada:** corré `--deshabilitar`. La app debe rechazar el login o
   la próxima validación (cada 5 minutos, o al presionar *Ya pagué, verificar*)
   debe cerrar la sesión. Para volver a probar, corré `--habilitar`.
5. **Vencimiento:** usá `--vence` con una fecha pasada para probar el mensaje de
   licencia vencida y la renovación.

Si la app está abierta, los cambios se reflejan al presionar *Ya pagué,
verificar* o al reiniciarla. La sesión en caché puede seguir funcionando hasta
la próxima validación.

Las licencias de prueba son licencias reales: usá pocos días (7, 15 o 30) para
quienes solo están probando.

### Claves con Cloud Functions (Blaze)

Necesitás una service account de Firebase (nunca la subas al repo):

```bat
pip install -r admin/requirements-admin.txt
set FIREBASE_SERVICE_ACCOUNT=C:\ruta\service-account.json
python admin/generar_clave.py "Nombre del tecnico" 365
```

La clave queda en `claves_activacion/{clave}` y se canjea desde *Modo técnico*.
Esto requiere `MODO_MANUAL = False` y las funciones desplegadas.

## 7. Webhook de Mercado Pago (solo con Blaze)

En el panel de Mercado Pago, configurar la URL de notificación:

```
https://southamerica-east1-opticheck-934d0.cloudfunctions.net/mpWebhook
```

El webhook:

- valida la firma `x-signature` con `MP_WEBHOOK_SECRET`;
- usa una marca única por pago/orden (`pagos/{marca}`) para no acreditar dos
  veces el mismo pago;
- acepta órdenes QR en estado `processed` (el estado real de una orden pagada);
- compara el monto contra `MP_PRICE`;
- resuelve el técnico por `ordenes/{orderId}`, `metadata.tecnico_id` o
  `external_reference`.

## 8. Estructura en Firestore

| Colección | Contenido |
|---|---|
| `tecnicos/{uid}` | Perfil y `vence` de la licencia |
| `sessions/{uid}` | Control de sesión única |
| `suscripciones/{id}` | Historial de licencias (solo backend) |
| `claves_activacion/{clave}` | Claves sin canjear/canjear (solo backend) |
| `pagos/{marca}` | Idempotencia de pagos (solo backend) |
| `ordenes/{orderId}` | Mapa orden QR → técnico (solo backend) |

## 9. Notas de seguridad

- La API key de Firebase en `firebase_config.py` es pública por diseño; lo que
  protege los datos son las reglas de Firestore y las funciones.
- Nunca incluir una service account en el `.exe` ni en el repositorio.
- El cliente no puede escribir `vence`, claves, pagos ni órdenes: en modo manual
  lo escribe `activar_licencia.py` con Admin SDK; en modo automático, las Cloud
  Functions.
