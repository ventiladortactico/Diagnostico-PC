"""Configuracion publica de Firebase.

Estos valores NO son secretos: la API key web de Firebase esta disenada para
ir en el cliente. Lo que nunca debe llegar al .exe es una service account
(eso vive solo en las herramientas de administracion).

Podes sobreescribir los valores sin recompilar con estas variables de entorno:

    OPTICHEK_FIREBASE_API_KEY
    OPTICHEK_FIREBASE_PROJECT_ID
"""

import os

API_KEY = os.environ.get("OPTICHEK_FIREBASE_API_KEY", "AIzaSyB74FF6zOT-vRLJowTqkylrBn4SFpf-hwY")
PROJECT_ID = os.environ.get("OPTICHEK_FIREBASE_PROJECT_ID", "opticheck-934d0")

LINK_PAGO = os.environ.get("OPTICHEK_LINK_PAGO", "https://mpago.li/2w4jF47")
PRECIO_TEXTO = os.environ.get("OPTICHEK_PRECIO_TEXTO", "$29.990")
CONTACTO_EMAIL = os.environ.get("OPTICHEK_CONTACTO_EMAIL", "joaquinsalgueiro15@gmail.com")

# --- Activacion automatica ------------------------------------------------
# URL del Web App de Google Apps Script que crea el checkout de Mercado Pago
# y verifica los pagos (ver docs/FIREBASE.md). Si esta vacia, la app usa el
# LINK_PAGO fijo y la activacion queda a cargo del creador.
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
    bool(URL_CHECKOUT)
    if not _auto_env
    else _auto_env not in ("0", "false", "no", "off")
)


def configurado():
    """True cuando los valores publicos tienen pinta de estar completos."""
    valores = (API_KEY, PROJECT_ID)
    return all(v and not str(v).startswith("PEGA_") for v in valores)
