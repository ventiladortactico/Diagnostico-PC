"""Genera una clave de activacion en Firestore.

Requiere una service account de Firebase (nunca la subas al repo):

    set FIREBASE_SERVICE_ACCOUNT=C:\\Users\\joaqu\\firebase-service-account.json
    set OPTICHEK_FIREBASE_PROJECT_ID=opticheck-934d0
    python generar_clave.py "Nombre del tecnico" 365

La clave queda en claves_activacion/{clave} y se canjea desde la app.
"""

import os
import sys
import uuid
import datetime

import firebase_admin
from firebase_admin import credentials, firestore
from google.api_core.exceptions import AlreadyExists


def _project_id():
    valor = os.environ.get("OPTICHEK_FIREBASE_PROJECT_ID", "").strip()
    if valor:
        return valor
    try:
        import firebase_config
        return firebase_config.PROJECT_ID
    except Exception:
        return "opticheck-934d0"


def _db():
    if firebase_admin._apps:
        return firestore.client()

    ruta = os.environ.get("FIREBASE_SERVICE_ACCOUNT") or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    try:
        if ruta and os.path.exists(ruta):
            cred = credentials.Certificate(ruta)
        else:
            cred = credentials.ApplicationDefault()
    except Exception as e:
        print("ERROR: no se pudo cargar la service account de Firebase.")
        print("Defini FIREBASE_SERVICE_ACCOUNT con la ruta al JSON.")
        print("Detalle:", e)
        sys.exit(1)

    firebase_admin.initialize_app(cred, {"projectId": _project_id()})
    return firestore.client()


def nueva_clave():
    d = uuid.uuid4().hex.upper()
    return f"{d[:6]}-{d[6:10]}-{d[10:14]}"


def insertar(clave, para, dias):
    db = _db()
    db.collection("claves_activacion").document(clave).create(
        {
            "creada_para": para,
            "dias": dias,
            "canjeada": False,
            "canjeada_por": "",
            "creada_en": firestore.SERVER_TIMESTAMP,
        }
    )


def main():
    if len(sys.argv) < 2:
        print('Uso:  python generar_clave.py "Nombre del tecnico" [dias]')
        print("      La clave queda insertada en Firestore y ya se puede canjear.")
        sys.exit(1)

    para = sys.argv[1].strip()
    if not para:
        print("ERROR: el nombre del tecnico no puede estar vacio.")
        sys.exit(1)

    dias = 365
    if len(sys.argv) > 2:
        try:
            dias = int(sys.argv[2])
        except ValueError:
            print("ERROR: los dias tienen que ser un numero entero.")
            sys.exit(1)
    if dias <= 0:
        print("ERROR: los dias tienen que ser mayores a cero.")
        sys.exit(1)

    db = _db()
    for _ in range(10):
        clave = nueva_clave()
        try:
            insertar(clave, para, dias)
            break
        except AlreadyExists:
            continue
    else:
        print("ERROR: no se pudo generar una clave unica. Intenta de nuevo.")
        sys.exit(1)

    print("Clave creada para:", para)
    print("Clave:", clave)
    print("Dias:", dias)
    print("Vence aprox:", datetime.date.today() + datetime.timedelta(days=dias))


if __name__ == "__main__":
    main()
