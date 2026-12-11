"""Activa o renueva la licencia de un tecnico en Firestore.

Pensado para el modo manual (sin Blaze / sin Cloud Functions): el creador cobra
por Mercado Pago y despues corre este script con el email del cliente.

Uso:

    set FIREBASE_SERVICE_ACCOUNT=C:\\ruta\\service-account.json

    python activar_licencia.py cliente@email.com 365
    python activar_licencia.py cliente@email.com --vence 2027-12-08
    python activar_licencia.py cliente@email.com --ver
    python activar_licencia.py cliente@email.com --quitar
    python activar_licencia.py cliente@email.com --deshabilitar
    python activar_licencia.py cliente@email.com --habilitar
    python activar_licencia.py cliente@email.com --inactivar
    python activar_licencia.py cliente@email.com --reactivar

Para cuentas de prueba (no clientes reales) podes marcar el email como
verificado en el mismo paso, asi la persona puede entrar sin confirmar el correo:

    python activar_licencia.py prueba@email.com 30 --verificar

El cliente tiene que haber creado su cuenta desde la app primero. Despues de
activar, el cliente presiona "Ya pague, verificar" y la app lee el nuevo vence.
"""

import argparse
import datetime
import os
import sys

import firebase_admin
from firebase_admin import auth, credentials, firestore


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
    ruta = os.environ.get("FIREBASE_SERVICE_ACCOUNT") or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if ruta and not os.path.exists(ruta):
        print("ERROR: la ruta de la service account no existe:")
        print(f"  {ruta}")
        print("Corregi FIREBASE_SERVICE_ACCOUNT o descarga el JSON de nuevo.")
        sys.exit(1)
    try:
        if not firebase_admin._apps:
            if ruta:
                cred = credentials.Certificate(ruta)
            else:
                cred = credentials.ApplicationDefault()
            firebase_admin.initialize_app(cred, {"projectId": _project_id()})
        return firestore.client()
    except Exception as e:
        print("ERROR: no se pudo conectar con Firebase (service account).")
        print("Defini FIREBASE_SERVICE_ACCOUNT con la ruta al JSON de la service account.")
        print("Consola de Firebase -> Configuracion del proyecto -> Cuentas de servicio.")
        print("Detalle:", e)
        sys.exit(1)


def _fecha(texto):
    try:
        return datetime.datetime.strptime(str(texto).strip(), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def _mostrar(email, uid, vence, deshabilitada=None):
    print(f"Email: {email}")
    print(f"UID:   {uid}")
    print(f"Vence: {vence or '(sin licencia)'}")
    if deshabilitada is not None:
        print(f"Acceso: {'DESHABILITADO' if deshabilitada else 'habilitado'}")


def main():
    parser = argparse.ArgumentParser(
        description="Activa o renueva la licencia de un tecnico en Firestore."
    )
    parser.add_argument("email", help="email de la cuenta del tecnico")
    parser.add_argument("dias", nargs="?", type=int, default=None, help="dias a sumar (default 365)")
    parser.add_argument("--vence", help="fecha exacta de vencimiento (YYYY-MM-DD)")
    parser.add_argument("--quitar", action="store_true", help="dejar la cuenta sin licencia")
    parser.add_argument("--ver", action="store_true", help="solo mostrar el estado actual")
    parser.add_argument(
        "--deshabilitar",
        action="store_true",
        help="bloquear el inicio de sesion de la cuenta (solo pruebas)",
    )
    parser.add_argument(
        "--habilitar",
        action="store_true",
        help="volver a permitir el inicio de sesion de la cuenta",
    )
    parser.add_argument(
        "--inactivar",
        action="store_true",
        help="marcar la cuenta como inactiva sin borrar el vencimiento",
    )
    parser.add_argument(
        "--reactivar",
        action="store_true",
        help="volver a marcar la cuenta como activa",
    )
    parser.add_argument(
        "--verificar",
        action="store_true",
        help="marcar el email como verificado (solo para cuentas de prueba)",
    )
    args = parser.parse_args()

    modos = sum(
        1
        for x in (
            args.dias is not None,
            bool(args.vence),
            args.quitar,
            args.ver,
            args.deshabilitar,
            args.habilitar,
            args.inactivar,
            args.reactivar,
        )
        if x
    )
    if modos > 1:
        print(
            "ERROR: usa solo una opcion: dias, --vence, --quitar, --ver, "
            "--deshabilitar, --habilitar, --inactivar o --reactivar."
        )
        sys.exit(1)

    email = args.email.strip().lower()
    if not email or "@" not in email:
        print("ERROR: ingresa un email valido.")
        sys.exit(1)

    db = _db()
    try:
        usuario = auth.get_user_by_email(email)
    except auth.UserNotFoundError:
        print("ERROR: no existe una cuenta con ese email en Firebase Auth.")
        print("El cliente tiene que crear la cuenta desde la app primero.")
        sys.exit(1)
    except Exception as e:
        print("ERROR consultando Firebase Auth:", e)
        sys.exit(1)

    uid = usuario.uid
    doc_ref = db.collection("tecnicos").document(uid)
    snap = doc_ref.get()
    actual = str((snap.to_dict() or {}).get("vence") or "").strip() if snap.exists else ""

    if args.ver:
        _mostrar(email, uid, actual, getattr(usuario, "disabled", False))
        return

    if args.deshabilitar or args.habilitar:
        try:
            auth.update_user(uid, disabled=bool(args.deshabilitar))
        except Exception as e:
            print("ERROR: no se pudo cambiar el acceso de la cuenta:", e)
            sys.exit(1)
        print("Acceso actualizado:")
        _mostrar(email, uid, actual, bool(args.deshabilitar))
        if args.deshabilitar:
            print("La cuenta ya no puede iniciar sesion ni renovar el token.")
        return

    if args.inactivar or args.reactivar:
        nuevo_estado = "inactivo" if args.inactivar else "activa"
        doc_ref.set({"estado": nuevo_estado}, merge=True)
        print("Estado de licencia actualizado:")
        print(f"Email:  {email}")
        print(f"UID:    {uid}")
        print(f"Vence:  {actual or '(sin licencia)'}")
        print(f"Estado: {nuevo_estado}")
        return

    if args.verificar and not usuario.email_verified:
        try:
            auth.update_user(uid, email_verified=True)
            print("Email marcado como verificado (cuenta de prueba).")
        except Exception as e:
            print("ADVERTENCIA: no se pudo marcar el email como verificado:", e)

    hoy = datetime.date.today()
    if args.quitar:
        nuevo = ""
    elif args.vence:
        fecha = _fecha(args.vence)
        if not fecha:
            print("ERROR: --vence tiene que ser una fecha YYYY-MM-DD.")
            sys.exit(1)
        nuevo = fecha.isoformat()
    else:
        dias = args.dias if args.dias is not None else 365
        if dias <= 0:
            print("ERROR: los dias tienen que ser mayores a cero.")
            sys.exit(1)
        base = hoy
        fecha_actual = _fecha(actual)
        if fecha_actual and fecha_actual > base:
            base = fecha_actual
        nuevo = (base + datetime.timedelta(days=dias)).isoformat()

    campos = {
        "email": email,
        "vence": nuevo,
        "estado": "activa" if nuevo else "",
    }
    if not snap.exists:
        campos["nombre"] = usuario.display_name or "Tecnico"
        campos["whatsapp"] = ""
        campos["logo_url"] = ""
        campos["color"] = "#2563eb"
        campos["creado_en"] = firestore.SERVER_TIMESTAMP

    doc_ref.set(campos, merge=True)

    if nuevo:
        db.collection("suscripciones").document().set(
            {
                "tecnico_id": uid,
                "vence": nuevo,
                "estado": "manual",
                "creado_en": firestore.SERVER_TIMESTAMP,
            }
        )

    print("Licencia actualizada:")
    _mostrar(email, uid, nuevo)
    if actual and actual != nuevo:
        print(f"Antes:  {actual}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelado.")
