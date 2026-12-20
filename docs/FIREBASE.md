# Backend Firebase de OptiChek

La app usa **Firebase Auth** para las cuentas y **Firestore** para perfiles,
licencias, pagos y sesiones. Los datos de los escaneos siguen siendo locales.

**No se usa Cloud Functions ni el plan Blaze.** La activación automática se hace
con un Web App gratuito de Google Apps Script que crea el checkout de Mercado
Pago, verifica la orden y escribe en Firestore.

## 1. Proyecto

- Proyecto: `opticheck-934d0`
- Los valores públicos están en `firebase_config.py`. Se pueden sobreescribir
  sin recompilar con `OPTICHEK_FIREBASE_API_KEY` y `OPTICHEK_FIREBASE_PROJECT_ID`.
- La URL del Web App se configura en `URL_CHECKOUT`. Si está vacía, la app usa
  el link fijo `LINK_PAGO` y la activación queda manual.

## 2. Habilitar en la consola de Firebase

1. **Authentication → Sign-in method**: habilitar *Email/Password*.
2. **Authentication → Templates**: revisar los emails de verificación y de
   restablecimiento de contraseña.
3. **Firestore Database**: crear la base en modo producción.
4. **Authentication → Settings → Authorized domains**: agregar el dominio del
   proyecto (`opticheck-934d0.firebaseapp.com`).
5. No hace falta activar Blaze.

## 3. Reglas e índices

```bat
firebase deploy --only firestore:rules,firestore:indexes
```

`firestore.rules` deja que cada técnico lea y edite **solo su perfil**, y
bloquea por completo `pagos`, `suscripciones`, `sessions` y las colecciones de
pagos. La licencia (`vence`) y el estado solo los escribe el backend
(Apps Script o las herramientas de administración con permisos de Admin).

## 4. Formas de activar una licencia

| Forma | Cuándo usarla | Quién escribe |
|---|---|---|
| **Automática con Apps Script** | Recomendada para clientes reales | El Web App, al verificar la orden de Mercado Pago |
| **Manual desde la ventana de administración** | Pruebas, licencias gratis o pagos que no se asociaron | El creador, con permisos de administrador |
| **Manual por terminal** | Pruebas rápidas o automatización | `admin/activar_licencia.py` o el script Node |

## 5. Ventana de administración (solo creador)

```bat
pip install -r admin/requirements-admin.txt
firebase login
python admin/admin_gui.py
```

La ventana usa la sesión de Firebase CLI. Si preferís una service account:

```bat
set FIREBASE_SERVICE_ACCOUNT=C:\ruta\service-account.json
python admin/admin_gui.py
```

Desde la ventana se puede:

- buscar técnicos por email, nombre o UID;
- crear cuentas y editar el perfil;
- activar o renovar la licencia (días o fecha exacta);
- quitar la licencia, inactivar/reactivar y bloquear/habilitar el acceso;
- verificar el email y enviar el restablecimiento de contraseña;
- eliminar la cuenta, el perfil y la sesión;
- ver, crear, editar y eliminar pagos, sesiones, suscripciones y cualquier
  documento de Firestore.

La ventana **no se incluye en `OptiChek.exe`**. La service account nunca debe
subirse al repositorio ni distribuirse.

### Service account

1. Consola de Firebase → ⚙️ **Configuración del proyecto** → **Cuentas de servicio**.
2. **Generar nueva clave privada** → se descarga un `.json`.
3. Guardalo fuera del repositorio y apuntá `FIREBASE_SERVICE_ACCOUNT` a esa ruta
   (o elegilo desde la ventana).

No requiere Blaze.

## 6. Activar licencias por terminal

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

Después, el cliente presiona **“Ya pagué, verificar”** en la app (o **“Verificar
ahora”** si la activación automática está configurada) y la app lee el nuevo
`vence`.

### Licencias de prueba gratis

Un “técnico” es simplemente una cuenta con `vence` en el futuro. No hay un rol
aparte ni hace falta pagar: la herramienta de administración no cobra nada,
solo escribe la fecha.

1. La persona abre `OptiChek.exe` y crea su cuenta desde **Modo técnico →
   Crear cuenta**.
2. Te pasa su email.
3. La activás desde `admin/admin_gui.py` o con `admin/Hacer_Tecnico.bat`.
4. La persona inicia sesión y ya entra como técnico.

Para cuentas de prueba, marcá el email como verificado desde la ventana (o
respondé **s** en `Hacer_Tecnico.bat`). Para clientes reales, dejalos confirmar
su correo normalmente.

La app considera **inactiva** una cuenta cuando el campo `estado` vale
`inactivo`, `suspendido`, `bloqueado` o `baja` (sin importar el vencimiento).
Para volver a habilitarla, usá **Reactivar** o activala de nuevo con días.

## 7. Activación automática con Apps Script

### 7.1 Crear la aplicación en Mercado Pago

1. Entrá a **Tus integraciones → Crear aplicación**.
2. Elegí **Pagos online → Checkout Pro**.
3. Cuando pregunte qué API usar, elegí **Orders** (no *Preferences*).
4. Dejá la aplicación en **modo producción**.
5. Copiá el **Access Token** que empieza con `APP_USR-...` (no la Public Key).
6. En **Webhooks** de esa misma aplicación:
   - URL de producción: la URL `/exec` del Web App (paso 7.2).
   - Evento: **Order (Mercado Pago)** y, si está disponible, **Pagos (legacy)**
     como respaldo.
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
   - Podés usar `admin/Copiar_Codigo_Apps_Script.bat` para copiarlo completo.
   - Borrá todo el contenido anterior: no debe quedar ninguna función
     `myFunction`.
4. En **Configuración del proyecto → Propiedades de la secuencia de comandos**,
   cargá:

   | Propiedad | Obligatoria | Ejemplo / default |
   |---|---|---|
   | `MP_ACCESS_TOKEN` | sí | `APP_USR-...` |
   | `MP_WEBHOOK_SECRET` | recomendada | clave secreta del webhook |
   | `ADMIN_EMAIL` | sí | tu email para las alertas |
   | `FIREBASE_PROJECT_ID` | no | `opticheck-934d0` |
   | `MP_PRICE` | no | `29990` |
   | `DIAS_LICENCIA` | no | `365` |
   | `PUBLIC_URL` | recomendada | la URL `/exec` del paso 7.3 |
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
- el mismo checkout se puede abrir en el navegador de la PC o mostrarse como
  **QR** para escanear con la app de Mercado Pago del celular (sin iniciar
  sesión en la computadora); es la misma orden y la misma verificación;
- cuando la app consulta (botón **Verificar ahora** o el polling cada 8 s), el
  Web App pregunta a Mercado Pago por esa orden y acredita `vence` y
  `estado: activa` si el pago está acreditado;
- el webhook, si llega, hace lo mismo por su cuenta (doble vía, idempotente);
- la app habilita el modo técnico sin que el usuario haga nada;
- si la cuenta ya estaba activa y se renueva, la app también hace polling y
  actualiza el vencimiento cuando el pago se acredita;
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

### 7.4 Comprobar qué versión está desplegada

Abrí la URL `/exec` en el navegador. Tiene que devolver:

```json
{"ok":true,"servicio":"optichek-webhook","version":"2.3","api":"orders","ahora":"..."}
```

Si sigue devolviendo `"version":"2.1"` o `"version":"2.2"`:

1. Confirmá que el proyecto de Apps Script es el mismo de la URL `/exec`
   (no otro proyecto).
2. **Implementar → Administrar implementaciones**: la implementación existente
   tiene que apuntar a una **Nueva versión** con el código actual.
3. Guardá `Código.gs` y volvé a implementar como **Nueva versión**.
4. Esperá un minuto (Apps Script puede cachear) y recargá la URL.

La versión 2.3 corrige tres cosas:

- dos órdenes distintas pagadas seguidas (por ejemplo, dos renovaciones) se
  acreditan las dos; el bloqueo de 15 minutos solo aplica entre una orden y su
  pago de la misma compra;
- una orden ya acreditada devuelve `ya_acreditado` y no vuelve a evaluar el
  monto, así que cambiar `MP_PRICE` no genera alertas falsas;
- al verificar una cuenta, si la última orden creada todavía no está paga, el
  Web App también consulta la orden del último pago acreditado. Así detecta el
  pago aunque el cliente haya abierto el checkout otra vez sin pagar.

### 7.5 Probar sin pagar el precio final

1. Poné `MP_PRICE = 100` en Apps Script (temporalmente).
2. Creá y pagá **dos órdenes distintas** de la misma cuenta con menos de 15
   minutos de diferencia.
3. Las dos tienen que acreditarse y sumar dos años.
4. Volvé a poner `MP_PRICE = 29990`.
5. Llamá a `verificar` sobre la cuenta de prueba: la orden ya acreditada tiene
   que devolver `ya_acreditado` y no mandar alerta de “monto menor”.

Para una prueba completa sin mover dinero real, usá el **Access Token de
prueba** (`TEST-...`) y una [tarjeta de prueba](https://www.mercadopago.com.ar/developers/es/docs/checkout-api-orders/resources/test-cards):

| Campo | Valor |
|---|---|
| Tarjeta | `5031 7557 3453 0604` |
| Vencimiento | `11/30` |
| CVV | `123` |
| Nombre | `APRO` |
| DNI | `12345678` |

Al terminar, volvé a poner el token de producción y restaurá el `vence` anterior
desde la ventana de administración.

## 8. Estructura en Firestore

| Colección | Contenido |
|---|---|
| `tecnicos/{uid}` | Perfil y `vence` de la licencia |
| `sessions/{uid}` | Control de sesión única |
| `suscripciones/{id}` | Historial de activaciones (Apps Script o admin) |
| `pagos/{marca}` | Registro e idempotencia de pagos (`orden_*` o `pago_*`) |

## 9. Seguridad

- La API key de Firebase en `firebase_config.py` es pública por diseño; lo que
  protege los datos son las reglas de Firestore.
- El token de Mercado Pago y el secreto del webhook viven solo en Apps Script,
  nunca en el `.exe`.
- El cliente no puede escribir `vence`, `estado`, pagos ni sesiones ajenas.
- La service account y el token de Firebase CLI son solo para el creador.
- Nunca incluyas `admin/service-account.json`, `config.json` ni `servicios\` en
  el repositorio o en el `.exe`.

## 10. Problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| El health devuelve `2.1` o `2.2` | Se editó otra implementación o no se publicó la nueva versión | Revisar “Administrar implementaciones” y volver a implementar la misma URL hasta ver `2.3` |
| El checkout cobra $100 | `MP_PRICE` quedó en 100 | Poner `MP_PRICE = 29990` |
| Llega “monto menor” con una orden vieja | Una versión anterior evalúa el monto antes de ver que ya estaba acreditada | Desplegar la 2.3 |
| Dos renovaciones seguidas: la segunda no acredita | Una versión anterior bloquea cualquier segunda acreditación en 15 minutos | Desplegar la 2.3 |
| La app no detecta el pago | El diálogo de licencia está cerrado o no hay red | Abrir **Modo técnico**, dejar el diálogo abierto y esperar el polling |
| La app muestra “cuenta inactiva” | `estado` vale `inactivo`/`suspendido`/`baja` | Reactivar desde la ventana de administración |
| Error 403 al conectar la ventana | La cuenta no es del proyecto o la service account no tiene permisos | Usar la cuenta dueña o `firebase login` |
