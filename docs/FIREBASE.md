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
| `TELEGRAM_BOT_TOKEN` | vacío | Opcional: bot para avisar cada pago acreditado |
| `TELEGRAM_CHAT_ID` | vacío | Opcional: chat que recibe la alerta |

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

> Si configuraste la **activación automática** (sección 7), no hace falta que el
> cliente te mande el email ni que corras estos comandos: el webhook acredita el
> pago solo. Los comandos quedan para pruebas, licencias gratis o pagos que no
> se pudieron asociar a una cuenta.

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
El email de contacto, el link de pago y la URL de activación automática se
configuran en `firebase_config.py` (`CONTACTO_EMAIL`, `LINK_PAGO`,
`PRECIO_TEXTO`, `URL_CHECKOUT`).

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

## 7. Activación automática sin Blaze (Apps Script)

Con Cloud Functions hace falta el plan Blaze. Si no querés habilitarlo, hay una
alternativa **gratuita** con Google Apps Script: crea el checkout, recibe el
webhook de Mercado Pago, acredita la licencia y te manda una alerta por email.

Usa **Checkout Pro con la Orders API** (`POST /v1/orders`), que es la API vigente.
La antigua **Preferences API** (`/checkout/preferences`) quedó marcada como
obsoleta por Mercado Pago y no se usa en este proyecto.

Archivos listos para pegar:

- `admin/mercadopago_webhook_appsscript.js` → código.
- `admin/appsscript.json` → manifiesto (permisos y publicación como Web App).

### 7.1 Crear la aplicación en Mercado Pago

1. Entrá a **Tus integraciones → Crear aplicación**.
2. Elegí **Pagos online → Checkout Pro**.
3. Cuando pregunte qué API usar, elegí **Orders** (no *Preferences*).
4. Dejá la aplicación en **modo producción**.
5. Copiá el **Access Token** que empieza con `APP_USR-...` (no la Public Key).
6. En **Webhooks** de esa misma aplicación:
   - URL de producción: la URL `/exec` del Web App (paso 7.2).
   - Evento: **Order (Mercado Pago)** y, si está disponible, **Pagos (legacy)**
     como respaldo. No hace falta marcar el resto.
   - Copiá la **clave secreta** del webhook.

> Si el Access Token es de una aplicación de **Checkout API** o de prueba, la
> creación de la order puede devolver `403 PA_UNAUTHORIZED_RESULT_FROM_POLICIES`.
> En ese caso creá la aplicación nueva como **Checkout Pro → Orders**.

### 7.2 Crear el Web App

1. Entrá a [script.google.com](https://script.google.com) con la cuenta dueña
   del proyecto Firebase y creá un proyecto nuevo.
2. **Configuración del proyecto** → activá **“Mostrar el archivo de manifiesto
   `appsscript.json`”** y reemplazá su contenido por el de
   `admin/appsscript.json`.
3. Pegá `admin/mercadopago_webhook_appsscript.js` en `Código.gs`.
4. En **Configuración del proyecto → Propiedades de la secuencia de comandos**,
   cargá:

   | Propiedad | Obligatoria | Ejemplo / default |
   |---|---|---|
   | `MP_ACCESS_TOKEN` | sí | `APP_USR-...` (Tus integraciones → Credenciales) |
   | `MP_WEBHOOK_SECRET` | recomendada | clave secreta del webhook |
   | `ADMIN_EMAIL` | sí | tu email para las alertas |
   | `FIREBASE_PROJECT_ID` | no | `opticheck-934d0` |
   | `MP_PRICE` | no | `29990` |
   | `DIAS_LICENCIA` | no | `365` |
   | `PUBLIC_URL` | recomendada | la URL `/exec` del paso 6 |
   | `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | no | alertas por Telegram |

5. **Implementar → Administrar implementaciones**:
   - La primera vez: **Nueva implementación → Aplicación web**.
   - Si ya existe una: tocá el lápiz (**Editar**) → **Versión: “Nueva
     versión”** → **Implementar**. Así se conserva la misma URL `/exec` que ya
     está compilada en el `.exe`. Si creás una implementación nueva, cambia la
     URL y la app deja de encontrar el checkout.
   - *Ejecutar como*: **yo**.
   - *Quién tiene acceso*: **cualquier persona**.
   - Autorizá los permisos que pida Google (Firestore, envío de emails y
     llamadas externas).
6. Copiá la URL que termina en `/exec` y guardala en la propiedad
   `PUBLIC_URL`.

### 7.3 Conectar la app

En `firebase_config.py`, poné la URL del Web App:

```python
URL_CHECKOUT = "https://script.google.com/macros/s/XXXX/exec"
```

También se puede probar sin recompilar:

```bat
set OPTICHEK_URL_CHECKOUT=https://script.google.com/macros/s/XXXX/exec
```

Al estar configurada, `PAGO_AUTOMATICO` se activa solo:

- cada cuenta paga con una orden propia (el pago queda ligado a su UID);
- el Web App guarda `ultima_orden` en `tecnicos/{uid}` al crear el checkout;
- cuando la app consulta (botón **Verificar ahora** o el polling cada 8 s), el
  Web App pregunta a Mercado Pago por esa orden y acredita `vence` y
  `estado: activa` si el pago está acreditado;
- el webhook, si llega, hace lo mismo por su cuenta (doble vía, idempotente);
- la app habilita el modo técnico sin que el usuario haga nada;
- si la cuenta ya estaba activa y se renueva, la app también hace polling y
  actualiza el vencimiento cuando el pago se acredita (sin reiniciar);
- te llega un email (y opcionalmente Telegram) con cuenta, monto y vencimiento;
- si el pago no se puede asociar a una cuenta, te llega una alerta para
  revisarlo a mano.

Sin `URL_CHECKOUT`, la app sigue con el link fijo y la activación manual.

> **Si Mercado Pago dice “La prueba de esta URL falló”.** No es un error de tu
> código: los Web Apps de Google Apps Script responden con un redirect `302`
> antes del `200`, y el validador de Mercado Pago no lo sigue. La app funciona
> igual porque verifica el pago consultando la API de Mercado Pago (vía
> `action: verificar`). Podés guardar la URL de producción y usar **Simular
> notificación** para ver si llega; si no llega, la activación automática sigue
> funcionando por la verificación.

### 7.4 Probar la detección automática sin pagar

1. Abrí **Modo técnico** con una cuenta sin licencia (dejá el diálogo abierto).
2. En otra ventana, activá la licencia a mano:

   ```bat
   node admin/herramientas/activar_tecnico_cli.js email@ejemplo.com 365
   ```

3. En menos de 10 segundos la app debe pasar sola a **Licencia activa**.

Para probar el pago real sin otra cuenta:

1. En **Tus integraciones → Optichek → Credenciales**, copiá el **Access Token
   de prueba** (empieza con `TEST-`).
2. Cambiá `MP_ACCESS_TOKEN` en Apps Script por ese token y guardá.
3. Abrí el checkout desde la app en una ventana de incógnito (o cerrando sesión)
   y pagá con una [tarjeta de prueba](https://www.mercadopago.com.ar/developers/es/docs/checkout-api-orders/resources/test-cards):

   | Campo | Valor |
   |---|---|
   | Tarjeta | `5031 7557 3453 0604` |
   | Vencimiento | `11/30` |
   | CVV | `123` |
   | Nombre | `APRO` |
   | DNI | `12345678` |

4. La app debe pasar sola a **Licencia activa** y llegarte el email. Revisá
   `tecnicos/{uid}` y `pagos/orden_<id>` en Firestore y **Apps Script →
   Ejecuciones**.
5. Al terminar, volvé a poner el token de producción y devolvé el `vence`
   anterior con `admin/herramientas/activar_tecnico_cli.js`.

> También podés crear una **cuenta de prueba Comprador** en
> **Tus integraciones → Cuentas de prueba** y usarla en el checkout. Sirve para
> validar el flujo completo sin mover dinero real.

### 7.5 Seguridad

- El webhook valida `x-signature` con `MP_WEBHOOK_SECRET` (acepta el `data.id`
  tal cual o en minúsculas, porque las orders usan `ORD...`).
- Solo acredita órdenes con `status: processed` y `status_detail: accredited`
  (o `partially_refunded`), o pagos `approved`. Una order `processed` sin
  acreditar, `failed`, `processing` o `canceled` no activa nada.
- Verifica moneda `ARS` y monto mayor o igual a `MP_PRICE`.
- Usa `pagos/{marca}` como marca de idempotencia: `orden_<id>` para orders y
  `pago_<id>` para pagos.
- La acción `verificar` solo consulta la `ultima_orden` guardada en la cuenta y
  solo activa si Mercado Pago devuelve la orden acreditada; no acepta montos,
  ids ni fechas que mande el cliente.
- Si Mercado Pago manda la notificación de la order y la del pago casi juntas,
  se acredita solo la primera (ventana de 15 minutos). Las marcas son
  `orden_<id>` y `pago_<id>`: el bloqueo solo aplica entre una order y un pago,
  así que dos órdenes distintas pagadas seguidas —por ejemplo, dos
  renovaciones— se acreditan las dos.
- El token de Mercado Pago y el secreto viven solo en Apps Script, nunca en el
  `.exe`.

Si más adelante activás Blaze, poné `MODO_MANUAL = False`, desplegá las Cloud
Functions y quitá `URL_CHECKOUT` para volver al backend propio.

## 8. Webhook de Mercado Pago (solo con Blaze)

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

## 9. Estructura en Firestore

| Colección | Contenido |
|---|---|
| `tecnicos/{uid}` | Perfil y `vence` de la licencia |
| `sessions/{uid}` | Control de sesión única |
| `suscripciones/{id}` | Historial de licencias (solo backend) |
| `claves_activacion/{clave}` | Claves sin canjear/canjear (solo backend) |
| `pagos/{marca}` | Idempotencia de pagos (solo backend) |
| `ordenes/{orderId}` | Mapa orden QR → técnico (solo backend) |

## 10. Notas de seguridad

- La API key de Firebase en `firebase_config.py` es pública por diseño; lo que
  protege los datos son las reglas de Firestore y las funciones.
- Nunca incluir una service account en el `.exe` ni en el repositorio.
- El cliente no puede escribir `vence`, claves, pagos ni órdenes: en modo manual
  lo escribe `activar_licencia.py` con Admin SDK; en modo automático, las Cloud
  Functions.
