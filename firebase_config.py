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
MODO_MANUAL = True

LINK_PAGO = os.environ.get("OPTICHEK_LINK_PAGO", "https://mpago.li/2w4jF47")
PRECIO_TEXTO = os.environ.get("OPTICHEK_PRECIO_TEXTO", "$29.990")
CONTACTO_EMAIL = os.environ.get("OPTICHEK_CONTACTO_EMAIL", "joaquinsalgueiro15@gmail.com")


def configurado():
    """True cuando los tres valores tienen pinta de estar completos."""
    valores = (API_KEY, PROJECT_ID, REGION)
    return all(v and not str(v).startswith("PEGA_") for v in valores)
