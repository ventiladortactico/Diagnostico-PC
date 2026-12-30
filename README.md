# OptiChek

Herramienta portable para técnicos de reparación de PC: escanea el estado completo de una computadora con Windows, genera un **informe PDF** listo para entregar al cliente y permite **comparar cualquier par de escaneos** para demostrar qué mejoró y qué empeoró después del mantenimiento.

[![Descargar](https://img.shields.io/badge/descargar-%C3%BAltima_versi%C3%B3n-blue)](../../releases/latest)
![Plataforma](https://img.shields.io/badge/windows-10%20%7C%2011-lightgrey)
![Python](https://img.shields.io/badge/python-3.12+-yellow)

## Descargar

1. Ir a la sección de [Releases](../../releases/latest)
2. Descargar `OptiChek.exe`
3. Ejecutarlo (no requiere instalación). Windows puede avisar que es de origen desconocido: elegir *Más información → Ejecutar de todos modos*

## Licencia de técnico

La versión gratuita genera todos los informes. Si sos **técnico de reparación**, activá el **modo técnico** (botón *Modo técnico*) y tus PDFs pasan a llevar el **logo, el nombre del técnico del servicio y el WhatsApp en el encabezado de la primera página** (el pie ya no repite la línea de "Generado por OptiChek"). El logo puede ser **PNG, JPG/JPEG, BMP, WebP, GIF, ICO o SVG**. Se recomienda PNG con fondo transparente, horizontal y de 600 a 1200 px de ancho.

- Licencia de técnico (un solo pago): **$29.990**
- Podés pagar **en la computadora** o **escaneando un QR con el celular** desde la app de Mercado Pago.
- Con la **activación automática** configurada, la cuenta se habilita sola cuando Mercado Pago confirma el pago (ver [`docs/FIREBASE.md`](docs/FIREBASE.md)). Sin ella, enviá tu email de cuenta al creador desde la app y presioná **“Ya pagué, verificar”**.

## Qué hace

- **Escaneo completo**: CPU, RAM (con tipo DDR3/DDR4/DDR5, formato DIMM/SODIMM y velocidad), swap, discos físicos con S.M.A.R.T., particiones y espacio libre, programas que arrancan con Windows, temperaturas (multi-fuente: LibreHardwareMonitor/OpenHardwareMonitor → ACPI → contadores de Windows → GPU NVIDIA), GPU, placa madre, batería (salud real según diseño vs capacidad actual) y tiempo de encendido.
- **Tipo de equipo**: detecta notebook, escritorio, todo en uno o mini PC. En escritorio la batería se muestra como “No aplica”, no se generan recomendaciones de batería y la revisión física oculta los ítems de notebook (batería, bisagras y cargador).
- **Diagnóstico automático con semáforo**: cada aspecto se clasifica como 🟢 Correcto / 🟡 Atención / 🔴 Problema, con umbrales configurables en el código.
- **Recomendaciones del técnico**: además de las que detecta el diagnóstico, podés marcar sugerencias rápidas o escribir texto libre para cada escaneo (botón *Sugerencias* en el historial). Se guardan en el escaneo, salen en el PDF y se copian automáticamente al siguiente escaneo del mismo servicio.
- **Informe PDF doble**: primera página simple para el cliente + páginas técnicas con todo el detalle. Se guarda automáticamente en la carpeta *Descargas*.
- **Historial por servicio**: cada cliente es un servicio (`SRV-FECHA-NNN`) con su propio historial numerado de escaneos. Podés nombrar cada escaneo (ej: "Limpieza inicial") o dejar el número automático.
- **Comparación antes/después**: elegís dos escaneos cualquiera del servicio y genera un PDF de diferencias que distingue *qué cambió* de *qué significa* (mejoró/empeoró), incluyendo evolución del diagnóstico (hallazgos resueltos, nuevos y persistentes). La comparación queda guardada en el historial del servicio y se puede volver a abrir o regenerar.
- **Pago automático**: si configurás el webhook gratuito de Apps Script, Mercado Pago acredita la licencia y la app habilita el modo técnico sola, sin enviar emails ni esperar confirmación.
- **Pago con QR**: desde el diálogo de licencia podés mostrar un QR para escanear con la app de Mercado Pago del celular, sin tener que iniciar sesión en la computadora.
- **Escaneos locales**: los datos de los escaneos, servicios y PDFs nunca salen de la PC. Se guardan en una carpeta `servicios\` junto al ejecutable. Solo la cuenta del técnico y su licencia se validan contra el servidor (Firebase).
- **Reparación asistida** (modo técnico): SFC, DISM y reset de red con progreso y resultado. DISM puede usar un **ISO de Windows** como origen si falla con el error `0x800f0915` (Windows no encuentra los archivos de reparación).

> **Temperatura:** depende del firmware de cada equipo. La app prueba LibreHardwareMonitor/OpenHardwareMonitor (si están abiertos), ACPI, los contadores térmicos de Windows y `nvidia-smi`. Si el fabricante no expone ningún sensor, el informe lo aclara y sugiere abrir LibreHardwareMonitor antes del escaneo. No afecta al resto del diagnóstico.

## Herramientas de reparación

Desde la barra lateral, en modo técnico con un servicio activo:

- **SFC (integridad)**: `sfc /scannow`.
- **DISM (imagen del sistema)**: `DISM /Online /Cleanup-Image /RestoreHealth`. Puede tardar 10–30 minutos.
- **Reset de red**: `netsh winsock reset`, `netsh int ip reset` y `ipconfig /flushdns` (puede pedir reinicio).

Si DISM falla con `0x800f0915` ("No se encontró el contenido de reparación"), el equipo no tiene los archivos de reparación disponibles por Internet. Al lanzar DISM la app te ofrece elegir un **ISO de Windows** (o un `install.wim`) como origen; lo monta solo y ejecuta DISM con `/Source`. También podés probar **SFC** y, si el problema sigue, usar *Configuración → Sistema → Recuperación → Solucionar problemas con Windows Update*.

## Requisitos

- Windows 10 u 11
- Permisos de administrador (para leer S.M.A.R.T. detallado y temperaturas; sin ellos funciona igual con menos detalle)
- Microsoft Edge o Chrome instalado (para convertir el informe a PDF; si no hay navegador, descarga el informe en HTML)

## Uso recomendado

1. Copiá solo `OptiChek.exe` a un pendrive. La app crea sola la carpeta `servicios\` al crear el primer servicio
2. En casa del cliente: ejecutá el programa, creá el servicio con nombre del cliente y técnico
3. Hacé el **escaneo inicial** (queda como #001) y entregale al cliente su PDF
4. Realizá el mantenimiento
5. Hacé otro escaneo y usá **Comparar** → el PDF de diferencias le muestra al cliente exactamente qué cambió

## Cómo ejecutarlo

Abrí **`OptiChek.exe`** (o `dist\OptiChek.exe`) con doble clic.

Ese `.exe` es portable: podés copiarlo a un pendrive y ejecutarlo sin instalar Python. Windows va a pedir permisos de administrador (es normal: los necesita para leer S.M.A.R.T. y temperaturas).

## Estructura

| Archivo | Descripción |
|---|---|
| `nucleo.py` | Motor: escaneo (WMI/psutil), diagnóstico, historial, informes HTML/PDF, cuentas y licencias |
| `diagnostico.py` | Interfaz gráfica (CustomTkinter) |
| `firebase_config.py` | Configuración pública de Firebase (API key web, proyecto, región) |
| `backend/mercadopago_webhook_appsscript.js` | Web App de Apps Script: checkout y verificación de pagos |
| `backend/appsscript.json` | Manifiesto del Web App de Apps Script |
| `firestore.rules` | Reglas de seguridad de Firestore |
| `docs/FIREBASE.md` | Guía de configuración de Firebase |
| `docs/PRUEBA_MANUAL.md` | Lista de prueba manual antes de publicar una versión |
| `compilar.bat` | Compila el ejecutable con PyInstaller |
| `requirements.txt` | Dependencias para compilar el ejecutable |

Lo que se entrega al cliente es **solo `dist\OptiChek.exe`**.

## Backend (Firebase)

Las cuentas y licencias usan Firebase Auth y Firestore. La guía de puesta en marcha está en [`docs/FIREBASE.md`](docs/FIREBASE.md).

La app no usa Cloud Functions ni plan Blaze. La activación automática se hace con el Web App de Apps Script descrito en [`docs/FIREBASE.md`](docs/FIREBASE.md): se configura la URL en `URL_CHECKOUT` y la cuenta se activa sola cuando se acredita el pago.

Si la activación automática no está configurada, el cliente paga, envía su email al creador y la licencia se activa manualmente.

## Privacidad

Los datos de los escaneos se procesan y almacenan localmente. La carpeta `servicios\` contiene los datos de tus clientes: no la compartas ni la subas a ningún repositorio. La cuenta del técnico (email, nombre, logo, WhatsApp) y la licencia se guardan en Firebase para poder validarlas y renovarlas.
