# Herramientas de administración

Esta carpeta es solo para uso interno. **No se incluye en el ejecutable** ni en la distribución al cliente.

| Archivo | Uso |
|---|---|
| `activar_licencia.py` | Activa, renueva, verifica, quita o bloquea una licencia (modo manual). |
| `generar_clave.py` | Genera claves de activación para el modo automático con Blaze. |
| `Hacer_Tecnico.bat` | Activa una licencia de prueba usando `service-account.json`. |
| `Hacer_Tecnico_Sin_Service_Account.bat` | Activa una licencia de prueba con la sesión de Firebase CLI. |
| `herramientas/activar_tecnico_cli.js` | Script que usa `Hacer_Tecnico_Sin_Service_Account.bat`. |
| `mercadopago_webhook_appsscript.js` | Webhook gratuito de Mercado Pago para Google Apps Script (Checkout Pro con Orders API, sin Blaze). |
| `appsscript.json` | Manifiesto del Web App de Apps Script (permisos y publicación). |
| `Copiar_Codigo_Apps_Script.bat` | Copia el código completo del webhook al portapapeles para pegarlo en Apps Script. |
| `requirements-admin.txt` | Dependencias de Python para las herramientas de administración. |

## Service account

Si usás `Hacer_Tecnico.bat` o `activar_licencia.py`, descargá la clave privada de Firebase y guardala como:

```text
admin/service-account.json
```

Ese archivo está ignorado por Git y **nunca** debe subirse al repositorio.

## Ejemplos

Desde la raíz del proyecto:

```bat
pip install -r admin/requirements-admin.txt
set FIREBASE_SERVICE_ACCOUNT=C:\ruta\service-account.json

python admin/activar_licencia.py cliente@email.com 365
python admin/activar_licencia.py cliente@email.com --ver
python admin/activar_licencia.py cliente@email.com --quitar
python admin/activar_licencia.py cliente@email.com --deshabilitar
python admin/activar_licencia.py cliente@email.com --habilitar
python admin/activar_licencia.py cliente@email.com --inactivar
python admin/activar_licencia.py cliente@email.com --reactivar
```

La guía completa está en [`../docs/FIREBASE.md`](../docs/FIREBASE.md).
