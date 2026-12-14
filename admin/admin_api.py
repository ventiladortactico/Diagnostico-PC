"""Backend de la ventana de administracion de OptiChek.

Accede a Firestore y Firebase Auth con permisos de administrador. Se puede usar
de dos formas, sin guardar secretos en el proyecto:

1. Con una service account de Firebase:
   - variable FIREBASE_SERVICE_ACCOUNT=/ruta/service-account.json
   - o el archivo admin/service-account.json
2. Con la sesion de Firebase CLI ya iniciada en esta PC:
   - firebase login
   - el modulo llama a admin/herramientas/token_cli.js

Este archivo es solo para el creador. Nunca se incluye en OptiChek.exe.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DEFAULT_PROJECT = "opticheck-934d0"

SCOPES = [
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/firebase",
    "https://www.googleapis.com/auth/datastore",
    "https://www.googleapis.com/auth/identitytoolkit",
]


class AdminError(Exception):
    """Error mostrable al usuario (sin tokens ni datos sensibles)."""


# ---------------------------------------------------------------------------
# Credenciales
# ---------------------------------------------------------------------------


def _leer_project_id_service_account(ruta: str) -> str:
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            data = json.load(f)
        return str(data.get("project_id") or "").strip()
    except Exception:
        return ""


class ServiceAccountTokenProvider:
    """Obtiene access tokens desde un JSON de service account."""

    def __init__(self, ruta: str, project_id: str = "") -> None:
        self.ruta = str(ruta)
        self._project_id = project_id or _leer_project_id_service_account(self.ruta) or DEFAULT_PROJECT
        self._credentials = None
        self._lock = threading.Lock()

    @property
    def project_id(self) -> str:
        return self._project_id

    def token(self, force: bool = False) -> str:
        try:
            from google.auth.transport.requests import Request
            from google.oauth2 import service_account
        except Exception as e:
            raise AdminError(
                "Falta la libreria google-auth. Instala con:\n"
                "    pip install -r admin/requirements-admin.txt"
            ) from e

        with self._lock:
            try:
                if self._credentials is None:
                    if not os.path.isfile(self.ruta):
                        raise AdminError("No existe el archivo de service account:\n" + self.ruta)
                    self._credentials = service_account.Credentials.from_service_account_file(
                        self.ruta, scopes=SCOPES
                    )
                if force or not self._credentials.valid or not self._credentials.token:
                    self._credentials.refresh(Request())
                if not self._credentials.token:
                    raise AdminError("La service account no devolvio un token.")
                return self._credentials.token
            except AdminError:
                raise
            except Exception as e:
                raise AdminError("No se pudo autenticar con la service account:\n" + str(e)) from e


class CliTokenProvider:
    """Obtiene access tokens desde la sesion de Firebase CLI."""

    def __init__(self, project_id: str = DEFAULT_PROJECT) -> None:
        self._project_id = project_id or DEFAULT_PROJECT
        self._token = ""
        self._vence = 0.0
        self._lock = threading.Lock()

    @property
    def project_id(self) -> str:
        return self._project_id

    def _helper(self) -> Path:
        return Path(__file__).resolve().parent / "herramientas" / "token_cli.js"

    def token(self, force: bool = False) -> str:
        with self._lock:
            if not force and self._token and time.time() < self._vence:
                return self._token

            helper = self._helper()
            if not helper.exists():
                raise AdminError(
                    "Falta admin/herramientas/token_cli.js.\n"
                    "Tambien podes usar una service account."
                )

            flags = 0
            if os.name == "nt":
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

            try:
                proc = subprocess.run(
                    ["node", str(helper)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=90,
                    creationflags=flags,
                )
            except FileNotFoundError as e:
                raise AdminError(
                    "No se encontro Node.js. Instalalo o usa una service account."
                ) from e
            except subprocess.TimeoutExpired as e:
                raise AdminError("Firebase CLI tardo demasiado en responder.") from e

            if proc.returncode != 0:
                detalle = (proc.stderr or proc.stdout or "").strip()
                raise AdminError(
                    "No se pudo usar la sesion de Firebase CLI.\n"
                    "Ejecuta en una terminal:\n"
                    "    firebase login\n\n"
                    + detalle
                )

            token = (proc.stdout or "").strip()
            if not token:
                raise AdminError("Firebase CLI no devolvio un token.")
            self._token = token
            # Los tokens de Google duran ~1 hora; renovamos un poco antes.
            self._vence = time.time() + 50 * 60
            return token


def crear_provider(ruta_service_account: str = "", project_id: str = "") -> tuple[Any, str]:
    """Devuelve (provider, project_id). Si no hay service account usa Firebase CLI."""
    ruta = (ruta_service_account or "").strip()
    if not ruta:
        ruta = (os.environ.get("FIREBASE_SERVICE_ACCOUNT") or "").strip()
    if not ruta:
        candidato = Path(__file__).resolve().parent / "service-account.json"
        if candidato.exists():
            ruta = str(candidato)

    if ruta:
        provider = ServiceAccountTokenProvider(ruta, project_id)
    else:
        provider = CliTokenProvider(project_id or DEFAULT_PROJECT)
    return provider, provider.project_id


# ---------------------------------------------------------------------------
# Valores de Firestore
# ---------------------------------------------------------------------------


def _normalizar_timestamp(valor: Any) -> str:
    texto = str(valor or "").strip()
    if not texto:
        raise AdminError("La fecha/hora no puede estar vacia.")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", texto):
        return texto + "T00:00:00Z"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?", texto):
        return texto + "Z"
    return texto


def decode_value(valor: dict[str, Any]) -> Any:
    if not isinstance(valor, dict):
        return valor
    if "nullValue" in valor:
        return None
    if "booleanValue" in valor:
        return bool(valor["booleanValue"])
    if "integerValue" in valor:
        try:
            return int(valor["integerValue"])
        except (TypeError, ValueError):
            return 0
    if "doubleValue" in valor:
        try:
            return float(valor["doubleValue"])
        except (TypeError, ValueError):
            return 0.0
    if "timestampValue" in valor:
        return str(valor["timestampValue"])
    if "stringValue" in valor:
        return str(valor["stringValue"])
    if "bytesValue" in valor:
        try:
            return base64.b64decode(valor["bytesValue"]).decode("utf-8", "replace")
        except Exception:
            return str(valor["bytesValue"])
    if "referenceValue" in valor:
        return str(valor["referenceValue"])
    if "geoPointValue" in valor:
        geo = valor["geoPointValue"] or {}
        return {"latitude": geo.get("latitude"), "longitude": geo.get("longitude")}
    if "arrayValue" in valor:
        return [decode_value(x) for x in (valor["arrayValue"] or {}).get("values", [])]
    if "mapValue" in valor:
        return decode_fields((valor["mapValue"] or {}).get("fields", {}))
    return valor


def decode_fields(fields: dict[str, Any] | None) -> dict[str, Any]:
    return {k: decode_value(v) for k, v in (fields or {}).items()}


def value_hint(valor: dict[str, Any]) -> Any:
    """Devuelve una pista de tipo para conservar el tipo al volver a guardar."""
    if not isinstance(valor, dict):
        return None
    if "nullValue" in valor:
        return ("null", None)
    if "booleanValue" in valor:
        return ("boolean", None)
    if "integerValue" in valor:
        return ("integer", None)
    if "doubleValue" in valor:
        return ("double", None)
    if "timestampValue" in valor:
        return ("timestamp", None)
    if "stringValue" in valor:
        return ("string", None)
    if "bytesValue" in valor:
        return ("bytes", None)
    if "referenceValue" in valor:
        return ("reference", None)
    if "geoPointValue" in valor:
        return ("geo", None)
    if "arrayValue" in valor:
        items = (valor["arrayValue"] or {}).get("values", [])
        return ("array", [value_hint(x) for x in items])
    if "mapValue" in valor:
        return ("map", field_hints((valor["mapValue"] or {}).get("fields", {})))
    return None


def field_hints(fields: dict[str, Any] | None) -> dict[str, Any]:
    return {k: value_hint(v) for k, v in (fields or {}).items()}


def encode_value(valor: Any, hint: Any = None) -> dict[str, Any]:
    tipo = hint[0] if isinstance(hint, tuple) and hint else None
    extra = hint[1] if isinstance(hint, tuple) and len(hint) > 1 else None

    if tipo == "null":
        return {"nullValue": None}
    if tipo == "boolean":
        if isinstance(valor, str):
            valor = valor.strip().lower() in ("1", "true", "si", "sí", "yes", "on")
        return {"booleanValue": bool(valor)}
    if tipo == "integer":
        try:
            return {"integerValue": str(int(float(valor)))}
        except (TypeError, ValueError):
            raise AdminError("Se esperaba un numero entero y se recibio: " + repr(valor))
    if tipo == "double":
        try:
            return {"doubleValue": float(valor)}
        except (TypeError, ValueError):
            raise AdminError("Se esperaba un numero y se recibio: " + repr(valor))
    if tipo == "timestamp":
        if isinstance(valor, datetime):
            if valor.tzinfo is None:
                valor = valor.replace(tzinfo=timezone.utc)
            return {"timestampValue": valor.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")}
        return {"timestampValue": _normalizar_timestamp(valor)}
    if tipo == "bytes":
        if isinstance(valor, bytes):
            return {"bytesValue": base64.b64encode(valor).decode("ascii")}
        return {"bytesValue": base64.b64encode(str(valor).encode("utf-8")).decode("ascii")}
    if tipo == "reference":
        return {"referenceValue": str(valor)}
    if tipo == "geo":
        if isinstance(valor, dict):
            return {
                "geoPointValue": {
                    "latitude": float(valor.get("latitude") or 0),
                    "longitude": float(valor.get("longitude") or 0),
                }
            }
        raise AdminError("El valor geografico debe ser un objeto con latitude y longitude.")
    if tipo == "map":
        if not isinstance(valor, dict):
            raise AdminError("Se esperaba un objeto JSON.")
        return {"mapValue": {"fields": encode_fields(valor, extra or {})}}
    if tipo == "array":
        if not isinstance(valor, (list, tuple)):
            raise AdminError("Se esperaba una lista JSON.")
        hints = extra or []
        return {
            "arrayValue": {
                "values": [
                    encode_value(v, hints[i] if i < len(hints) else None)
                    for i, v in enumerate(valor)
                ]
            }
        }

    # Sin pista: inferir por el valor de Python.
    if valor is None:
        return {"nullValue": None}
    if isinstance(valor, bool):
        return {"booleanValue": valor}
    if isinstance(valor, int):
        return {"integerValue": str(valor)}
    if isinstance(valor, float):
        return {"doubleValue": valor}
    if isinstance(valor, datetime):
        if valor.tzinfo is None:
            valor = valor.replace(tzinfo=timezone.utc)
        return {"timestampValue": valor.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")}
    if isinstance(valor, dict):
        return {"mapValue": {"fields": encode_fields(valor)}}
    if isinstance(valor, (list, tuple)):
        return {"arrayValue": {"values": [encode_value(v) for v in valor]}}
    return {"stringValue": str(valor)}


def encode_fields(data: dict[str, Any], hints: dict[str, Any] | None = None) -> dict[str, Any]:
    hints = hints or {}
    return {k: encode_value(v, hints.get(k)) for k, v in (data or {}).items()}


def document_id(doc: dict[str, Any]) -> str:
    nombre = str(doc.get("name") or "")
    return nombre.rsplit("/", 1)[-1] if nombre else ""


# ---------------------------------------------------------------------------
# Cliente REST de Firestore + Firebase Auth
# ---------------------------------------------------------------------------


class AdminBackend:
    def __init__(self, provider: Any, project_id: str) -> None:
        self.provider = provider
        self.project_id = project_id or getattr(provider, "project_id", DEFAULT_PROJECT)
        self.fs_base = (
            f"https://firestore.googleapis.com/v1/projects/{self.project_id}"
            "/databases/(default)/documents"
        )
        self.auth_base = f"https://identitytoolkit.googleapis.com/v1/projects/{self.project_id}"

    # -- HTTP ---------------------------------------------------------------

    def _request(
        self,
        method: str,
        url: str,
        body: Any = None,
        params: dict[str, Any] | None = None,
        permitir_404: bool = False,
    ) -> Any:
        if params:
            pares = list(params.items()) if isinstance(params, dict) else list(params)
            limpio = [(k, v) for k, v in pares if v is not None and v != ""]
            if limpio:
                url += ("&" if "?" in url else "?") + urllib.parse.urlencode(limpio)

        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"

        for intento in range(2):
            headers["Authorization"] = "Bearer " + self.provider.token(force=intento > 0)
            req = urllib.request.Request(url, data=data, method=method, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    texto = resp.read().decode("utf-8", "replace")
                    return json.loads(texto) if texto.strip() else {}
            except urllib.error.HTTPError as e:
                texto = e.read().decode("utf-8", "replace")
                if e.code == 401 and intento == 0:
                    continue
                if e.code == 404 and permitir_404:
                    return None
                raise AdminError(self._mensaje_http(e.code, texto)) from e
            except urllib.error.URLError as e:
                raise AdminError(
                    "No hay conexion con Google/Firebase.\nRevisa internet e intenta de nuevo.\n\n"
                    + str(e.reason)
                ) from e
            except TimeoutError as e:
                raise AdminError("La conexion con Firebase tardo demasiado.") from e
        raise AdminError("No se pudo autenticar con Google.")

    @staticmethod
    def _mensaje_http(codigo: int, texto: str) -> str:
        detalle = texto
        try:
            data = json.loads(texto)
            detalle = (
                (data.get("error") or {}).get("message")
                or data.get("error_description")
                or data.get("message")
                or texto
            )
        except Exception:
            pass
        detalle = str(detalle).strip()
        if codigo == 403:
            return (
                "Firebase rechazo la operacion (403).\n"
                "Verifica que la cuenta tenga permisos de administrador en el proyecto.\n\n"
                + detalle
            )
        if codigo == 401:
            return "La sesion de administrador vencio. Volve a conectar.\n\n" + detalle
        if codigo == 404:
            return "No se encontro el recurso (404).\n\n" + detalle
        return f"Error de Firebase ({codigo}):\n{detalle}"

    # -- Firestore ----------------------------------------------------------

    def list_collection_ids(self) -> list[str]:
        data = self._request(
            "POST",
            self.fs_base + ":listCollectionIds",
            {"pageSize": 100},
        )
        return sorted(data.get("collectionIds") or [])

    def list_documents(self, coleccion: str, page_size: int = 300) -> list[dict[str, Any]]:
        documentos: list[dict[str, Any]] = []
        token = ""
        while True:
            data = self._request(
                "GET",
                self.fs_base + "/" + urllib.parse.quote(coleccion, safe=""),
                params={"pageSize": page_size, "pageToken": token},
                permitir_404=True,
            )
            if not data:
                break
            documentos.extend(data.get("documents") or [])
            token = str(data.get("nextPageToken") or "")
            if not token:
                break
        return documentos

    def get_document(self, ruta: str) -> dict[str, Any] | None:
        return self._request(
            "GET",
            self.fs_base + "/" + urllib.parse.quote(ruta, safe="/"),
            permitir_404=True,
        )

    def save_document(
        self,
        ruta: str,
        data: dict[str, Any],
        hints: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        campos = encode_fields(data, hints)
        mascara = [("updateMask.fieldPaths", k) for k in campos.keys()]
        return self._request(
            "PATCH",
            self.fs_base + "/" + urllib.parse.quote(ruta, safe="/"),
            {"fields": campos},
            params=mascara,
        )

    def create_document(
        self,
        coleccion: str,
        data: dict[str, Any],
        doc_id: str = "",
        hints: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        campos = encode_fields(data, hints)
        if doc_id:
            return self.save_document(f"{coleccion}/{doc_id}", data, hints)
        return self._request(
            "POST",
            self.fs_base + "/" + urllib.parse.quote(coleccion, safe=""),
            {"fields": campos},
        )

    def delete_document(self, ruta: str) -> None:
        self._request(
            "DELETE",
            self.fs_base + "/" + urllib.parse.quote(ruta, safe="/"),
            permitir_404=True,
        )

    # -- Firebase Auth ------------------------------------------------------

    def list_users(self, page_size: int = 1000) -> list[dict[str, Any]]:
        usuarios: list[dict[str, Any]] = []
        token = ""
        while True:
            data = self._request(
                "GET",
                self.auth_base + "/accounts:batchGet",
                params={"maxResults": page_size, "nextPageToken": token},
            )
            usuarios.extend(data.get("users") or [])
            token = str(data.get("nextPageToken") or "")
            if not token:
                break
        return usuarios

    def lookup_email(self, email: str) -> dict[str, Any] | None:
        data = self._request("POST", self.auth_base + "/accounts:lookup", {"email": [email]})
        users = data.get("users") or []
        return users[0] if users else None

    def lookup_uid(self, uid: str) -> dict[str, Any] | None:
        data = self._request("POST", self.auth_base + "/accounts:lookup", {"localId": [uid]})
        users = data.get("users") or []
        return users[0] if users else None

    def create_user(
        self,
        email: str,
        password: str,
        display_name: str = "",
        email_verified: bool = False,
        disabled: bool = False,
    ) -> dict[str, Any]:
        cuerpo: dict[str, Any] = {
            "email": email,
            "password": password,
            "emailVerified": bool(email_verified),
            "disabled": bool(disabled),
        }
        if display_name:
            cuerpo["displayName"] = display_name
        return self._request("POST", self.auth_base + "/accounts", cuerpo)

    def update_user(self, uid: str, **cambios: Any) -> dict[str, Any]:
        cuerpo: dict[str, Any] = {"localId": uid}
        for clave in ("email", "password", "displayName", "emailVerified", "disableUser"):
            if clave in cambios and cambios[clave] is not None:
                cuerpo[clave] = cambios[clave]
        return self._request("POST", self.auth_base + "/accounts:update", cuerpo)

    def delete_user(self, uid: str) -> None:
        self._request("POST", self.auth_base + "/accounts:delete", {"localId": uid}, permitir_404=True)

    def send_password_reset(self, email: str) -> None:
        self._request(
            "POST",
            self.auth_base + "/accounts:sendOobCode",
            {"requestType": "PASSWORD_RESET", "email": email},
        )


# ---------------------------------------------------------------------------
# Servicio de alto nivel
# ---------------------------------------------------------------------------


def _hoy() -> date:
    return date.today()


def sumar_dias(vence: str, dias: int) -> str:
    hoy = _hoy()
    base = hoy
    try:
        actual = datetime.strptime(str(vence or "").strip(), "%Y-%m-%d").date()
        if actual > base:
            base = actual
    except Exception:
        pass
    return (base + timedelta(days=int(dias))).isoformat()


def fecha_legible(valor: Any) -> str:
    texto = str(valor or "").strip()
    if not texto:
        return ""
    try:
        limpio = texto.replace("Z", "+00:00")
        dt = datetime.fromisoformat(limpio)
        return dt.strftime("%d/%m/%Y %H:%M")
    except Exception:
        return texto


class AdminService:
    """Operaciones que usa la ventana grafica."""

    def __init__(self, backend: AdminBackend) -> None:
        self.backend = backend
        self.tecnicos: list[dict[str, Any]] = []
        self.tecnicos_by_uid: dict[str, dict[str, Any]] = {}
        self.pagos: list[dict[str, Any]] = []
        self.sessions: list[dict[str, Any]] = []
        self.suscripciones: list[dict[str, Any]] = []

    # -- Lectura ------------------------------------------------------------

    def refresh_tecnicos(self) -> list[dict[str, Any]]:
        docs = self.backend.list_documents("tecnicos")
        users = self.backend.list_users()
        users_by_uid = {str(u.get("localId") or ""): u for u in users}

        items: list[dict[str, Any]] = []
        vistos: set[str] = set()
        for doc in docs:
            uid = document_id(doc)
            if not uid:
                continue
            vistos.add(uid)
            campos = decode_fields(doc.get("fields") or {})
            user = users_by_uid.get(uid) or {}
            email = str(campos.get("email") or user.get("email") or "")
            items.append(
                {
                    "uid": uid,
                    "email": email,
                    "auth_email": str(user.get("email") or ""),
                    "nombre": str(campos.get("nombre") or user.get("displayName") or "Tecnico"),
                    "whatsapp": str(campos.get("whatsapp") or ""),
                    "logo_url": str(campos.get("logo_url") or ""),
                    "color": str(campos.get("color") or "#2563eb"),
                    "vence": str(campos.get("vence") or ""),
                    "estado": str(campos.get("estado") or ""),
                    "creado_en": campos.get("creado_en") or "",
                    "ultima_activacion": campos.get("ultima_activacion") or "",
                    "ultima_orden": str(campos.get("ultima_orden") or ""),
                    "ultimo_pago": str(campos.get("ultimo_pago") or ""),
                    "disabled": bool(user.get("disabled") or False),
                    "email_verified": bool(user.get("emailVerified") or False),
                    "last_login": user.get("lastLoginAt") or "",
                    "user": user,
                    "fields": campos,
                    "hints": field_hints(doc.get("fields") or {}),
                    "exists": True,
                }
            )

        # Cuentas de Auth sin documento en tecnicos (por ejemplo, pruebas a medio crear).
        for uid, user in users_by_uid.items():
            if not uid or uid in vistos:
                continue
            items.append(
                {
                    "uid": uid,
                    "email": str(user.get("email") or ""),
                    "auth_email": str(user.get("email") or ""),
                    "nombre": str(user.get("displayName") or "Tecnico"),
                    "whatsapp": "",
                    "logo_url": "",
                    "color": "#2563eb",
                    "vence": "",
                    "estado": "",
                    "creado_en": "",
                    "ultima_activacion": "",
                    "ultima_orden": "",
                    "ultimo_pago": "",
                    "disabled": bool(user.get("disabled") or False),
                    "email_verified": bool(user.get("emailVerified") or False),
                    "last_login": user.get("lastLoginAt") or "",
                    "user": user,
                    "fields": {},
                    "hints": {},
                    "exists": False,
                }
            )

        items.sort(key=lambda x: (x.get("email") or "").lower())
        self.tecnicos = items
        self.tecnicos_by_uid = {x["uid"]: x for x in items}
        return items

    def refresh_pagos(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for doc in self.backend.list_documents("pagos"):
            doc_id = document_id(doc)
            campos = decode_fields(doc.get("fields") or {})
            items.append(
                {
                    "id": doc_id,
                    "fields": campos,
                    "hints": field_hints(doc.get("fields") or {}),
                    "monto": campos.get("monto"),
                    "email": str(campos.get("email") or ""),
                    "uid": str(campos.get("uid") or campos.get("tecnico_id") or ""),
                    "orden_id": str(campos.get("orden_id") or ""),
                    "origen": str(campos.get("origen") or ""),
                    "fecha": campos.get("creado") or campos.get("creado_en") or campos.get("fecha") or "",
                }
            )
        items.sort(key=lambda x: str(x.get("fecha") or ""), reverse=True)
        self.pagos = items
        return items

    def refresh_sessions(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for doc in self.backend.list_documents("sessions"):
            uid = document_id(doc)
            campos = decode_fields(doc.get("fields") or {})
            tecnico = self.tecnicos_by_uid.get(uid) or {}
            items.append(
                {
                    "uid": uid,
                    "email": str(tecnico.get("email") or ""),
                    "session_id": str(campos.get("session_id") or ""),
                    "ultima_actividad": campos.get("ultima_actividad") or "",
                    "fields": campos,
                    "hints": field_hints(doc.get("fields") or {}),
                }
            )
        items.sort(key=lambda x: str(x.get("ultima_actividad") or ""), reverse=True)
        self.sessions = items
        return items

    def refresh_suscripciones(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for doc in self.backend.list_documents("suscripciones"):
            doc_id = document_id(doc)
            campos = decode_fields(doc.get("fields") or {})
            tecnico = self.tecnicos_by_uid.get(str(campos.get("tecnico_id") or "")) or {}
            items.append(
                {
                    "id": doc_id,
                    "tecnico_id": str(campos.get("tecnico_id") or ""),
                    "email": str(tecnico.get("email") or ""),
                    "vence": str(campos.get("vence") or ""),
                    "estado": str(campos.get("estado") or ""),
                    "creado_en": campos.get("creado_en") or "",
                    "fields": campos,
                    "hints": field_hints(doc.get("fields") or {}),
                }
            )
        items.sort(key=lambda x: str(x.get("creado_en") or ""), reverse=True)
        self.suscripciones = items
        return items

    def refresh_all(self) -> None:
        self.refresh_tecnicos()
        self.refresh_pagos()
        self.refresh_sessions()
        self.refresh_suscripciones()

    # -- Tecnicos -----------------------------------------------------------

    def _doc_tecnico(self, uid: str) -> dict[str, Any] | None:
        return self.backend.get_document("tecnicos/" + uid)

    def crear_tecnico(
        self,
        email: str,
        password: str,
        nombre: str,
        vence: str = "",
        estado: str = "",
        whatsapp: str = "",
        logo_url: str = "",
        color: str = "#2563eb",
        email_verified: bool = True,
        disabled: bool = False,
    ) -> dict[str, Any]:
        email = email.strip().lower()
        nombre = nombre.strip() or "Tecnico"
        vence = vence.strip()
        estado = estado.strip()
        if vence and not estado:
            estado = "activa"

        user = self.backend.create_user(
            email=email,
            password=password,
            display_name=nombre,
            email_verified=email_verified,
            disabled=disabled,
        )
        uid = str(user.get("localId") or "")
        if not uid:
            raise AdminError("Firebase no devolvio el UID de la cuenta creada.")

        data = {
            "email": email,
            "nombre": nombre,
            "whatsapp": whatsapp.strip(),
            "logo_url": logo_url.strip(),
            "color": color.strip() or "#2563eb",
            "vence": vence,
            "estado": estado,
            "creado_en": datetime.now(timezone.utc),
        }
        try:
            self.backend.save_document(
                "tecnicos/" + uid,
                data,
                hints={"creado_en": ("timestamp", None)},
            )
        except Exception:
            # Si falla el perfil, no dejamos una cuenta de Auth huerfana.
            try:
                self.backend.delete_user(uid)
            except Exception:
                pass
            raise
        return {"uid": uid, **data}

    def actualizar_tecnico(
        self,
        uid: str,
        *,
        email: str,
        nombre: str,
        whatsapp: str,
        logo_url: str,
        color: str,
        vence: str,
        estado: str,
        email_verified: bool,
        disabled: bool,
        password: str = "",
    ) -> None:
        item = self.tecnicos_by_uid.get(uid) or {}
        hints = dict(item.get("hints") or {})

        auth_cambios: dict[str, Any] = {
            "displayName": nombre,
            "emailVerified": bool(email_verified),
            "disableUser": bool(disabled),
        }
        if email and email.strip().lower() != str(item.get("auth_email") or "").strip().lower():
            auth_cambios["email"] = email.strip().lower()
        if password:
            if len(password) < 6:
                raise AdminError("La contrasena debe tener al menos 6 caracteres.")
            auth_cambios["password"] = password
        try:
            self.backend.update_user(uid, **auth_cambios)
        except AdminError as e:
            if "No se encontro" not in str(e) and "404" not in str(e):
                raise

        data = {
            "email": email.strip().lower(),
            "nombre": nombre.strip() or "Tecnico",
            "whatsapp": whatsapp.strip(),
            "logo_url": logo_url.strip(),
            "color": color.strip() or "#2563eb",
            "vence": vence.strip(),
            "estado": estado.strip(),
        }
        hints.update({k: ("string", None) for k in data})
        self.backend.save_document("tecnicos/" + uid, data, hints=hints)

    def activar_tecnico(self, uid: str, vence: str, registrar: bool = True) -> None:
        item = self.tecnicos_by_uid.get(uid) or {}
        hints = dict(item.get("hints") or {})
        hints["vence"] = ("string", None)
        hints["estado"] = ("string", None)
        hints["ultima_activacion"] = ("string", None)
        ahora = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        self.backend.save_document(
            "tecnicos/" + uid,
            {
                "vence": vence,
                "estado": "activa",
                "ultima_activacion": ahora,
            },
            hints=hints,
        )
        if registrar:
            self.backend.create_document(
                "suscripciones",
                {
                    "tecnico_id": uid,
                    "vence": vence,
                    "estado": "manual",
                    "creado_en": datetime.now(timezone.utc),
                },
                hints={"creado_en": ("timestamp", None)},
            )

    def quitar_licencia(self, uid: str) -> None:
        item = self.tecnicos_by_uid.get(uid) or {}
        hints = dict(item.get("hints") or {})
        hints["vence"] = ("string", None)
        hints["estado"] = ("string", None)
        self.backend.save_document(
            "tecnicos/" + uid,
            {"vence": "", "estado": ""},
            hints=hints,
        )

    def cambiar_estado(self, uid: str, estado: str) -> None:
        item = self.tecnicos_by_uid.get(uid) or {}
        hints = dict(item.get("hints") or {})
        hints["estado"] = ("string", None)
        self.backend.save_document("tecnicos/" + uid, {"estado": estado}, hints=hints)

    def eliminar_tecnico(self, uid: str) -> None:
        self.backend.delete_document("tecnicos/" + uid)
        self.backend.delete_document("sessions/" + uid)
        self.backend.delete_user(uid)

    def restablecer_password(self, email: str) -> None:
        if not email:
            raise AdminError("La cuenta no tiene email.")
        self.backend.send_password_reset(email)

    # -- Pagos / documentos -------------------------------------------------

    def crear_pago(
        self,
        monto: float,
        email: str,
        uid: str,
        orden_id: str,
        nota: str = "",
        doc_id: str = "",
    ) -> None:
        if monto <= 0:
            raise AdminError("El monto tiene que ser mayor a cero.")
        ahora = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        data = {
            "monto": float(monto),
            "email": email.strip().lower(),
            "uid": uid.strip(),
            "orden_id": orden_id.strip(),
            "origen": "manual_admin",
            "nota": nota.strip(),
            "creado": ahora,
        }
        hints = {
            "monto": ("double", None),
            "email": ("string", None),
            "uid": ("string", None),
            "orden_id": ("string", None),
            "origen": ("string", None),
            "nota": ("string", None),
            "creado": ("string", None),
        }
        if not doc_id.strip():
            doc_id = "manual_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        self.backend.save_document("pagos/" + doc_id.strip(), data, hints=hints)

    def cerrar_sesion(self, uid: str) -> None:
        self.backend.delete_document("sessions/" + uid)

    def listar_colecciones(self) -> list[str]:
        return self.backend.list_collection_ids()

    def listar_documentos(self, coleccion: str) -> list[dict[str, Any]]:
        return self.backend.list_documents(coleccion)

    def guardar_documento(
        self,
        ruta: str,
        data: dict[str, Any],
        hints: dict[str, Any] | None = None,
    ) -> None:
        self.backend.save_document(ruta, data, hints=hints)

    def nuevo_documento(
        self,
        coleccion: str,
        data: dict[str, Any],
        doc_id: str = "",
        hints: dict[str, Any] | None = None,
    ) -> None:
        self.backend.create_document(coleccion, data, doc_id=doc_id, hints=hints)

    def eliminar_documento(self, ruta: str) -> None:
        self.backend.delete_document(ruta)
