"""Configuracion publica de Firebase.

Estos valores NO son secretos: la API key web de Firebase esta disenada para
ir en el cliente. Lo que nunca debe llegar al .exe es una service account
(eso vive solo en las Cloud Functions y en los scripts de administracion).

Podes sobreescribir los valores sin recompilar con estas variables de entorno:

    OPTICHEK_FIREBASE_API_KEY
    OPTICHEK_FIREBASE_PROJECT_ID
    OPTICHEK_FIREBASE_REGION
"""

import os

API_KEY = os.environ.get("OPTICHEK_FIREBASE_API_KEY", "AIzaSyB74FF6zOT-vRLJowTqkylrBn4SFpf-hwY")
PROJECT_ID = os.environ.get("OPTICHEK_FIREBASE_PROJECT_ID", "opticheck-934d0")
REGION = os.environ.get("OPTICHEK_FIREBASE_REGION", "southamerica-east1")

# --- Modo de activacion ---------------------------------------------------
# True  = sin Blaze: el cliente paga por el link y el creador activa la
#         licencia a mano con activar_licencia.py.
# False = con Cloud Functions desplegadas: pago automatico con tarjeta/QR y
#         canje de claves desde la app.
# Se puede probar sin recompilar:
#     set OPTICHEK_MODO_MANUAL=0
MODO_MANUAL = os.environ.get("OPTICHEK_MODO_MANUAL", "1").strip().lower() not in (
    "0",
    "false",
    "no",
    "off",
)

LINK_PAGO = os.environ.get("OPTICHEK_LINK_PAGO", "https://mpago.li/2w4jF47")
PRECIO_TEXTO = os.environ.get("OPTICHEK_PRECIO_TEXTO", "$29.990")
CONTACTO_EMAIL = os.environ.get("OPTICHEK_CONTACTO_EMAIL", "joaquinsalgueiro15@gmail.com")

# --- Activacion automatica ------------------------------------------------
# URL del Web App de Google Apps Script que crea el checkout de Mercado Pago
# y verifica los pagos (ver docs/FIREBASE.md). Si esta vacia, la app usa el
# LINK_PAGO fijo y la activacion sigue siendo manual.
#
# Cuando esta configurada:
#   - cada cuenta paga con su propia orden (el pago queda asociado a su UID);
#   - la app consulta al Web App y este verifica la orden en Mercado Pago;
#   - si llega el webhook, tambien acredita por esa via;
#   - la app detecta la activacion y habilita el modo tecnico sin intervencion.
URL_CHECKOUT = os.environ.get(
    "OPTICHEK_URL_CHECKOUT",
    "https://script.google.com/macros/s/AKfycbyfE0B2TAAxMfCeGKtdXWRYlRqMvvcQTj1u18rQrZt8qzOzFtHsI4Xh4f4wS4mkKYoD/exec",
).strip()

_auto_env = os.environ.get("OPTICHEK_PAGO_AUTOMATICO", "").strip().lower()
PAGO_AUTOMATICO = (
    ((not MODO_MANUAL) or bool(URL_CHECKOUT))
    if not _auto_env
    else _auto_env not in ("0", "false", "no", "off")
)


def configurado():
    """True cuando los tres valores tienen pinta de estar completos."""
    valores = (API_KEY, PROJECT_ID, REGION)
    return all(v and not str(v).startswith("PEGA_") for v in valores)
