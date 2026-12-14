# Herramientas de administración

Esta carpeta es solo para uso interno. **No se incluye en el ejecutable** ni en la distribución al cliente.

| Archivo | Uso |
|---|---|
| `admin_gui.py` | Ventana de administración: técnicos, licencias, pagos, sesiones y explorador de Firestore. |
| `admin_api.py` | Backend de la ventana (Firestore + Firebase Auth). |
| `activar_licencia.py` | Activa, renueva, verifica, quita o bloquea una licencia desde la terminal. |
| `Hacer_Tecnico.bat` | Activa una licencia de prueba usando `service-account.json`. |
| `Hacer_Tecnico_Sin_Service_Account.bat` | Activa una licencia de prueba con la sesión de Firebase CLI. |
| `herramientas/activar_tecnico_cli.js` | Script que usa `Hacer_Tecnico_Sin_Service_Account.bat`. |
| `herramientas/token_cli.js` | Obtiene el token de Firebase CLI para `admin_gui.py`. |
| `mercadopago_webhook_appsscript.js` | Web App de Mercado Pago para Google Apps Script (Checkout Pro con Orders API). |
| `appsscript.json` | Manifiesto del Web App de Apps Script (permisos y publicación). |
| `Copiar_Codigo_Apps_Script.bat` | Copia el código completo del webhook al portapapeles para pegarlo en Apps Script. |
| `requirements-admin.txt` | Dependencias de Python para las herramientas de administración. |

## Ventana de administración

Desde la raíz del proyecto:

```bat
pip install -r admin/requirements-admin.txt
firebase login
python admin/admin_gui.py
```

La ventana se conecta con la sesión de Firebase CLI. Si preferís una service account:

```bat
set FIREBASE_SERVICE_ACCOUNT=C:\ruta\service-account.json
python admin/admin_gui.py
```

También podés elegir el JSON con el botón **Examinar** dentro de la ventana.

### Qué permite hacer

- **Técnicos y licencias:** buscar por email/nombre/UID, crear cuentas, editar perfil, activar o renovar (días o fecha exacta), quitar licencia, inactivar/reactivar, bloquear/habilitar el acceso, verificar el email, restablecer contraseña y eliminar la cuenta.
- **Pagos:** ver todos los registros, crear un pago manual, editar el JSON completo o eliminar.
- **Sesiones:** ver la sesión única de cada PC y cerrarla a distancia.
- **Suscripciones:** historial de activaciones.
- **Explorador de Firestore:** abrir cualquier colección, ver/editar/crear/eliminar documentos.

Los cambios se aplican al instante. La app del técnico los ve en la próxima validación o al presionar **Verificar ahora**.

## Service account

Si usás `Hacer_Tecnico.bat` o `activar_licencia.py` sin Firebase CLI, descargá la clave privada de Firebase y guardala como:

```text
admin/service-account.json
```

Ese archivo está ignorado por Git y **nunca** debe subirse al repositorio ni incluirse en `OptiChek.exe`.

## Ejemplos por terminal

```bat
python admin/activar_licencia.py cliente@email.com 365
python admin/activar_licencia.py cliente@email.com --vence 2027-12-08
python admin/activar_licencia.py cliente@email.com --ver
python admin/activar_licencia.py cliente@email.com --quitar
python admin/activar_licencia.py cliente@email.com --deshabilitar
python admin/activar_licencia.py cliente@email.com --habilitar
python admin/activar_licencia.py cliente@email.com --inactivar
python admin/activar_licencia.py cliente@email.com --reactivar
```

La guía completa está en [`../docs/FIREBASE.md`](../docs/FIREBASE.md).
