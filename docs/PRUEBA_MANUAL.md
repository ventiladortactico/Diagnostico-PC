# Prueba manual antes de publicitar

Hacé esta lista con el `OptiChek.exe` de la última release, en una PC limpia (o máquina virtual) con Windows 10 y Windows 11. Marcá cada ítem cuando lo compruebes. Si algo falla, anotalo y no publiques hasta arreglarlo.

## 1. Descarga y arranque

- [ ] Bajar `OptiChek.exe` desde la release de GitHub.
- [ ] Windows muestra el aviso de "origen desconocido". *Más información → Ejecutar de todos modos* funciona.
- [ ] El antivirus no lo borra ni lo bloquea (probar con Windows Defender y, si podés, con uno de terceros).
- [ ] El programa abre y pide permisos de administrador. Aceptar: abre normal. Rechazar: abre igual con menos detalle.
- [ ] La ventana principal se ve completa y con el logo. Los botones y textos no se cortan.
- [ ] Cerrar con la X de cada ventana emergente (cuenta, modo técnico, pagar con QR, servicios, sugerencias) la cierra de verdad y no queda sobrepuesta.

## 2. Cuenta y licencia

- [ ] Crear una cuenta nueva con un email real.
- [ ] Cerrar sesión y volver a entrar.
- [ ] En la vista de licencia, **Pagar con QR** muestra un QR válido.
- [ ] En una cuenta sin licencia, **Modo técnico** está bloqueado y ofrece pagar.
- [ ] Probar la activación manual: enviar el email desde la app y activar la licencia desde el panel de administración. La app la toma al reabrir o al tocar el botón de verificar.
- [ ] (Opcional) Hacer un pago real de prueba con Mercado Pago y confirmar que la licencia se activa sola y que llega el aviso de Telegram.
- [ ] Si el pago se hace con QR, la cuenta se activa sola sin tocar nada más.
- [ ] Si el webhook está en Apps Script: pegar la versión nueva de `backend/mercadopago_webhook_appsscript.js`, volver a implementar y probar de nuevo.

## 3. Con licencia activa (modo técnico)

- [ ] Crear un servicio con nombre de cliente y técnico.
- [ ] Cargar logo (PNG), WhatsApp y color en el perfil. Se guardan y aparecen en el PDF.
- [ ] Hacer el escaneo #001. Termina sin errores.
- [ ] El diagnóstico muestra 🟢/🟡/🔴 en cada aspecto.
- [ ] El PDF se guarda en *Descargas*. Abrirlo: la primera página tiene logo, nombre, WhatsApp y el resumen simple. Las páginas siguientes tienen el detalle técnico.
- [ ] Escribir sugerencias y ver que salen en el PDF.
- [ ] Hacer un segundo escaneo y usar **Comparar**. El PDF de diferencias muestra qué mejoró y qué empeoró, y queda guardado en el historial.
- [ ] Cerrar y reabrir la app: el servicio, el historial y las comparaciones siguen ahí.

## 4. Herramientas de reparación

- [ ] SFC arranca, muestra progreso y termina.
- [ ] DISM arranca y muestra progreso. Si falla con `0x800f0915`, ofrece elegir un ISO de Windows.
- [ ] Reset de red termina y avisa si pide reinicio.

## 5. Casos límite

- [ ] Sin internet: la app abre y deja trabajar con la licencia en caché. El pago no se puede verificar, pero no rompe nada.
- [ ] Sin Edge ni Chrome instalados: el informe se guarda como HTML en vez de PDF, con un aviso claro.
- [ ] En una PC de escritorio: la batería se muestra como "No aplica" y no hay recomendaciones de batería.
- [ ] En una notebook: la batería muestra salud y ciclos.
- [ ] Copiar solo el `OptiChek.exe` a un pendrive y correrlo desde otro equipo. Crea la carpeta `servicios\` solo.
- [ ] Con Excel/LibreOffice ausente y con Windows sin actualizaciones pendientes raras: el escaneo no se cuelga.

## 6. Si algo falla

Anotá: versión (arriba en la app), Windows (10 u 11), qué hacías y el mensaje de error exacto. Si es un error de la app, se arregla y se saca una versión nueva antes de seguir publicitando.
