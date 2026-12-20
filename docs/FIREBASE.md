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
  el enlace opcional `OPTICHEK_LINK_PAGO` y la activación queda manual.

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
(Apps Script).

## 4. Licencias

- La licencia se acredita automáticamente cuando el Web App verifica el pago de Mercado Pago de la orden asociada a la cuenta.
- Si la activación automática no está configurada, el creador puede activar o renovar la licencia manualmente.
- Una cuenta con `vence` en el futuro está activa; la app considera **inactiva** una cuenta cuando `estado` vale `inactivo`, `suspendido`, `bloqueado` o `baja`, sin importar el vencimiento.
- El email de la cuenta debe estar verificado para iniciar sesión.

## 5. Activación automática con Apps Script

### 5.1 Crear la aplicación en Mercado Pago

1. Entrá a **Tus integraciones → Crear aplicación**.
2. Elegí **Pagos online → Checkout Pro**.
3. Cuando pregunte qué API usar, elegí **Orders** (no *Preferences*).
4. Dejá la aplicación en **modo producción**.
5. Copiá el **Access Token** que empieza con `APP_USR-...` (no la Public Key).
6. En **Webhooks** de esa misma aplicación:
   - URL de producción: la URL `/exec` del Web App (paso 5.2).
   - Evento: **Order (Mercado Pago)** y, si está disponible, **Pagos (legacy)**
     como respaldo.
   - Copiá la **clave secreta** del webhook.

> Si el Access Token es de una aplicación de **Checkout API** o de prueba, la
> creación de la order puede devolver `403 PA_UNAUTHORIZED_RESULT_FROM_POLICIES`.
> En ese caso creá la aplicación nueva como **Checkout Pro → Orders**.

### 5.2 Crear el Web App

1. Entrá a [script.google.com](https://script.google.com) con la cuenta dueña
   del proyecto Firebase y creá un proyecto nuevo.
2. **Configuración del proyecto** → activá **“Mostrar el archivo de manifiesto
   `appsscript.json`”** y reemplazá su contenido por el de
   `backend/appsscript.json`.
3. Pegá `backend/mercadopago_webhook_appsscript.js` en `Código.gs`.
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
   | `PUBLIC_URL` | recomendada | la URL `/exec` del paso 5.3 |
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

### 5.3 Conectar la app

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

Sin `URL_CHECKOUT`, la app usa el enlace opcional `OPTICHEK_LINK_PAGO` y la activación manual.

> **Si Mercado Pago dice “La prueba de esta URL falló”.** No es un error de tu
> código: los Web Apps de Google Apps Script responden con un redirect `302`
> antes del `200`, y el validador de Mercado Pago no lo sigue. La app funciona
> igual porque verifica el pago consultando la API de Mercado Pago (vía
> `action: verificar`). Podés guardar la URL de producción y usar **Simular
> notificación** para ver si llega; si no llega, la activación automática sigue
> funcionando por la verificación.

### 5.4 Comprobar qué versión está desplegada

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

### 5.5 Probar sin pagar el precio final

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

Al terminar, volvé a poner el token de producción y restaurá el `vence` anterior.

## 6. Estructura en Firestore

| Colección | Contenido |
|---|---|
| `tecnicos/{uid}` | Perfil y `vence` de la licencia |
| `sessions/{uid}` | Control de sesión única |
| `suscripciones/{id}` | Historial de activaciones (Apps Script o activación manual) |
| `pagos/{marca}` | Registro e idempotencia de pagos (`orden_*` o `pago_*`) |

## 7. Seguridad

- La API key de Firebase en `firebase_config.py` es pública por diseño; lo que
  protege los datos son las reglas de Firestore.
- El token de Mercado Pago y el secreto del webhook viven solo en Apps Script,
  nunca en el `.exe`.
- El cliente no puede escribir `vence`, `estado`, pagos ni sesiones ajenas.
- Las credenciales privadas (service account, tokens) son solo para el creador.
- Nunca incluyas `config.json` ni `servicios\` en el repositorio o en el `.exe`.

## 8. Problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| El health devuelve `2.1` o `2.2` | Se editó otra implementación o no se publicó la nueva versión | Revisar “Administrar implementaciones” y volver a implementar la misma URL hasta ver `2.3` |
| El checkout cobra $100 | `MP_PRICE` quedó en 100 | Poner `MP_PRICE = 29990` |
| Llega “monto menor” con una orden vieja | Una versión anterior evalúa el monto antes de ver que ya estaba acreditada | Desplegar la 2.3 |
| Dos renovaciones seguidas: la segunda no acredita | Una versión anterior bloquea cualquier segunda acreditación en 15 minutos | Desplegar la 2.3 |
| La app no detecta el pago | El diálogo de licencia está cerrado o no hay red | Abrir **Modo técnico**, dejar el diálogo abierto y esperar el polling |
| La app muestra “cuenta inactiva” | `estado` vale `inactivo`/`suspendido`/`baja` | El creador debe reactivarla |
