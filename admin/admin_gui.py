"""Ventana de administracion de OptiChek.

Permite ver y administrar tecnicos, licencias, pagos, sesiones y cualquier
coleccion de Firestore sin abrir la consola. Es solo para el creador y nunca se
incluye en OptiChek.exe.

Uso:
    python admin/admin_gui.py

Credenciales (una de las dos):
    1) firebase login  (usa la sesion de Firebase CLI de esta PC)
    2) set FIREBASE_SERVICE_ACCOUNT=C:\\ruta\\service-account.json
       o guardar el JSON como admin/service-account.json
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import traceback
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

# Permite ejecutar "python admin/admin_gui.py" desde la raiz del proyecto.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import admin_api
from admin_api import AdminError, AdminService, fecha_legible, sumar_dias

APP_TITULO = "OptiChek - Administracion"
COLOR_FONDO = "#f3f4f6"
COLOR_BARRA = "#111827"
COLOR_ACENTO = "#2563eb"
COLOR_VERDE = "#15803d"
COLOR_ROJO = "#b91c1c"
COLOR_GRIS = "#4b5563"


# ---------------------------------------------------------------------------
# Utilidades de interfaz
# ---------------------------------------------------------------------------


def _centrar(ventana: tk.Toplevel | tk.Tk, ancho: int, alto: int) -> None:
    ventana.update_idletasks()
    pantalla_w = ventana.winfo_screenwidth()
    pantalla_h = ventana.winfo_screenheight()
    x = max(0, (pantalla_w - ancho) // 2)
    y = max(0, (pantalla_h - alto) // 2 - 20)
    ventana.geometry(f"{ancho}x{alto}+{x}+{y}")


def _json_legible(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False, default=str)


def _texto(valor: Any) -> str:
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "Si" if valor else "No"
    return str(valor)


class JsonDialog(tk.Toplevel):
    """Editor JSON para un documento completo de Firestore."""

    def __init__(
        self,
        parent: tk.Misc,
        titulo: str,
        data: dict[str, Any],
        on_save: Callable[[dict[str, Any]], None],
    ) -> None:
        super().__init__(parent)
        self.title(titulo)
        self.transient(parent)
        self.grab_set()
        self.minsize(620, 420)
        self.on_save = on_save
        self.configure(bg=COLOR_FONDO)

        marco = ttk.Frame(self, padding=12)
        marco.pack(fill="both", expand=True)
        ttk.Label(
            marco,
            text="Edita los campos del documento. Los numeros van sin comillas y las fechas como texto ISO.",
            foreground=COLOR_GRIS,
        ).pack(anchor="w", pady=(0, 8))

        contenedor = ttk.Frame(marco)
        contenedor.pack(fill="both", expand=True)
        self.texto = tk.Text(
            contenedor,
            wrap="none",
            undo=True,
            font=("Consolas", 10),
            bg="#ffffff",
            fg="#111827",
            insertbackground="#111827",
        )
        vsb = ttk.Scrollbar(contenedor, orient="vertical", command=self.texto.yview)
        hsb = ttk.Scrollbar(contenedor, orient="horizontal", command=self.texto.xview)
        self.texto.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.texto.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        contenedor.rowconfigure(0, weight=1)
        contenedor.columnconfigure(0, weight=1)
        self.texto.insert("1.0", _json_legible(data))

        botones = ttk.Frame(marco)
        botones.pack(fill="x", pady=(10, 0))
        ttk.Button(botones, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(botones, text="Guardar", command=self._guardar).pack(side="right", padx=(0, 8))

        _centrar(self, 760, 560)
        self.texto.focus_set()

    def _guardar(self) -> None:
        try:
            data = json.loads(self.texto.get("1.0", "end"))
        except Exception as e:
            messagebox.showerror("JSON invalido", "No se pudo leer el JSON:\n\n" + str(e), parent=self)
            return
        if not isinstance(data, dict):
            messagebox.showerror("JSON invalido", "El documento debe ser un objeto JSON { ... }.", parent=self)
            return
        try:
            self.on_save(data)
        except Exception as e:
            messagebox.showerror("No se pudo guardar", str(e), parent=self)
            return
        self.destroy()


class DetalleDialog(tk.Toplevel):
    """Muestra un documento completo en solo lectura."""

    def __init__(self, parent: tk.Misc, titulo: str, data: Any) -> None:
        super().__init__(parent)
        self.title(titulo)
        self.transient(parent)
        self.minsize(600, 420)
        self.configure(bg=COLOR_FONDO)

        marco = ttk.Frame(self, padding=12)
        marco.pack(fill="both", expand=True)
        contenedor = ttk.Frame(marco)
        contenedor.pack(fill="both", expand=True)
        texto = tk.Text(
            contenedor,
            wrap="none",
            font=("Consolas", 10),
            bg="#ffffff",
            fg="#111827",
        )
        vsb = ttk.Scrollbar(contenedor, orient="vertical", command=texto.yview)
        hsb = ttk.Scrollbar(contenedor, orient="horizontal", command=texto.xview)
        texto.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        texto.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        contenedor.rowconfigure(0, weight=1)
        contenedor.columnconfigure(0, weight=1)
        contenido = _json_legible(data)
        texto.insert("1.0", contenido)
        texto.configure(state="disabled")

        botones = ttk.Frame(marco)
        botones.pack(fill="x", pady=(10, 0))
        ttk.Button(botones, text="Cerrar", command=self.destroy).pack(side="right")

        def copiar() -> None:
            self.clipboard_clear()
            self.clipboard_append(contenido)
            self.update()

        ttk.Button(botones, text="Copiar", command=copiar).pack(side="right", padx=(0, 8))
        _centrar(self, 720, 540)


class TecnicoDialog(tk.Toplevel):
    """Alta o edicion de un tecnico (Auth + Firestore)."""

    def __init__(
        self,
        parent: tk.Misc,
        item: dict[str, Any] | None,
        on_save: Callable[[dict[str, Any]], None],
    ) -> None:
        super().__init__(parent)
        self.item = item or {}
        self.on_save = on_save
        self.es_nuevo = not bool(item)
        self.title("Nuevo tecnico" if self.es_nuevo else "Editar tecnico")
        self.transient(parent)
        self.grab_set()
        self.resizable(False, False)
        self.configure(bg=COLOR_FONDO)

        marco = ttk.Frame(self, padding=16)
        marco.pack(fill="both", expand=True)
        marco.columnconfigure(1, weight=1)

        self.var_email = tk.StringVar(value=str(self.item.get("email") or ""))
        self.var_nombre = tk.StringVar(value=str(self.item.get("nombre") or ""))
        self.var_password = tk.StringVar()
        self.var_whatsapp = tk.StringVar(value=str(self.item.get("whatsapp") or ""))
        self.var_vence = tk.StringVar(value=str(self.item.get("vence") or ""))
        self.var_estado = tk.StringVar(value=str(self.item.get("estado") or ""))
        self.var_logo = tk.StringVar(value=str(self.item.get("logo_url") or ""))
        self.var_color = tk.StringVar(value=str(self.item.get("color") or "#2563eb"))
        self.var_verificado = tk.BooleanVar(value=bool(self.item.get("email_verified", True)))
        self.var_disabled = tk.BooleanVar(value=bool(self.item.get("disabled", False)))

        fila = 0

        def etiqueta(texto: str, fila_: int) -> None:
            ttk.Label(marco, text=texto).grid(row=fila_, column=0, sticky="w", pady=5, padx=(0, 10))

        etiqueta("Email", fila)
        ttk.Entry(marco, textvariable=self.var_email, width=42).grid(row=fila, column=1, sticky="ew", pady=5)
        fila += 1

        etiqueta("Nombre", fila)
        ttk.Entry(marco, textvariable=self.var_nombre, width=42).grid(row=fila, column=1, sticky="ew", pady=5)
        fila += 1

        etiqueta("Contrasena" if self.es_nuevo else "Nueva contrasena (opcional)", fila)
        ttk.Entry(marco, textvariable=self.var_password, show="*", width=42).grid(
            row=fila, column=1, sticky="ew", pady=5
        )
        fila += 1

        etiqueta("WhatsApp", fila)
        ttk.Entry(marco, textvariable=self.var_whatsapp, width=42).grid(row=fila, column=1, sticky="ew", pady=5)
        fila += 1

        etiqueta("Vence (YYYY-MM-DD)", fila)
        ttk.Entry(marco, textvariable=self.var_vence, width=20).grid(row=fila, column=1, sticky="w", pady=5)
        fila += 1

        etiqueta("Estado", fila)
        combo = ttk.Combobox(
            marco,
            textvariable=self.var_estado,
            values=["", "activa", "inactivo", "suspendido", "bloqueado", "baja", "vencido"],
            width=20,
        )
        combo.grid(row=fila, column=1, sticky="w", pady=5)
        fila += 1

        etiqueta("Logo (ruta o URL)", fila)
        ttk.Entry(marco, textvariable=self.var_logo, width=42).grid(row=fila, column=1, sticky="ew", pady=5)
        fila += 1

        etiqueta("Color", fila)
        ttk.Entry(marco, textvariable=self.var_color, width=14).grid(row=fila, column=1, sticky="w", pady=5)
        fila += 1

        ttk.Checkbutton(marco, text="Email verificado", variable=self.var_verificado).grid(
            row=fila, column=1, sticky="w", pady=(8, 0)
        )
        fila += 1
        ttk.Checkbutton(marco, text="Acceso deshabilitado (no puede iniciar sesion)", variable=self.var_disabled).grid(
            row=fila, column=1, sticky="w", pady=(2, 0)
        )
        fila += 1

        if not self.es_nuevo:
            etiqueta("UID", fila)
            ttk.Entry(marco, width=42).grid(row=fila, column=1, sticky="ew", pady=5)
            # Se completa abajo con el valor real.
            for w in marco.grid_slaves(row=fila, column=1):
                if isinstance(w, ttk.Entry):
                    w.insert(0, str(self.item.get("uid") or ""))
                    w.configure(state="readonly")
            fila += 1
            if not self.item.get("exists", True):
                ttk.Label(
                    marco,
                    text="Esta cuenta existe en Auth pero no tiene perfil en Firestore. Al guardar se crea.",
                    foreground=COLOR_ROJO,
                    wraplength=420,
                ).grid(row=fila, column=0, columnspan=2, sticky="w", pady=(8, 0))
                fila += 1

        botones = ttk.Frame(marco)
        botones.grid(row=fila, column=0, columnspan=2, sticky="e", pady=(16, 0))
        ttk.Button(botones, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(botones, text="Guardar", command=self._guardar).pack(side="right", padx=(0, 8))

        _centrar(self, 540, 500 if self.es_nuevo else 560)
        self.bind("<Return>", lambda e: self._guardar())

    def _guardar(self) -> None:
        email = self.var_email.get().strip().lower()
        nombre = self.var_nombre.get().strip()
        password = self.var_password.get()
        vence = self.var_vence.get().strip()
        if "@" not in email or "." not in email.split("@")[-1]:
            messagebox.showerror("Email invalido", "Ingresa un email valido.", parent=self)
            return
        if not nombre:
            messagebox.showerror("Falta el nombre", "El nombre del tecnico es obligatorio.", parent=self)
            return
        if self.es_nuevo and len(password) < 6:
            messagebox.showerror("Contrasena corta", "La contrasena debe tener al menos 6 caracteres.", parent=self)
            return
        if password and len(password) < 6:
            messagebox.showerror("Contrasena corta", "La contrasena debe tener al menos 6 caracteres.", parent=self)
            return
        if vence and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", vence):
            messagebox.showerror("Fecha invalida", "El vencimiento tiene que ser YYYY-MM-DD o quedar vacio.", parent=self)
            return
        try:
            self.on_save(
                {
                    "email": email,
                    "nombre": nombre,
                    "password": password,
                    "whatsapp": self.var_whatsapp.get().strip(),
                    "vence": vence,
                    "estado": self.var_estado.get().strip(),
                    "logo_url": self.var_logo.get().strip(),
                    "color": self.var_color.get().strip() or "#2563eb",
                    "email_verified": bool(self.var_verificado.get()),
                    "disabled": bool(self.var_disabled.get()),
                }
            )
        except Exception as e:
            messagebox.showerror("No se pudo guardar", str(e), parent=self)
            return
        self.destroy()


class RenovarDialog(tk.Toplevel):
    """Activa o renueva una licencia sumando dias o con fecha exacta."""

    def __init__(
        self,
        parent: tk.Misc,
        item: dict[str, Any],
        on_save: Callable[[str, bool], None],
    ) -> None:
        super().__init__(parent)
        self.item = item
        self.on_save = on_save
        self.title("Activar / renovar licencia")
        self.transient(parent)
        self.grab_set()
        self.resizable(False, False)
        self.configure(bg=COLOR_FONDO)

        marco = ttk.Frame(self, padding=16)
        marco.pack(fill="both", expand=True)

        ttk.Label(
            marco,
            text=f"Tecnico: {item.get('email') or item.get('uid')}",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            marco,
            text=f"Vencimiento actual: {item.get('vence') or '(sin licencia)'}",
            foreground=COLOR_GRIS,
        ).pack(anchor="w", pady=(0, 12))

        self.modo = tk.StringVar(value="dias")
        self.var_dias = tk.StringVar(value="365")
        self.var_fecha = tk.StringVar(value=sumar_dias(str(item.get("vence") or ""), 365))

        fila_dias = ttk.Frame(marco)
        fila_dias.pack(fill="x", pady=3)
        ttk.Radiobutton(fila_dias, text="Sumar dias:", variable=self.modo, value="dias").pack(side="left")
        ttk.Entry(fila_dias, textvariable=self.var_dias, width=8).pack(side="left", padx=(6, 0))
        ttk.Label(fila_dias, text="dias", foreground=COLOR_GRIS).pack(side="left", padx=(4, 0))

        fila_fecha = ttk.Frame(marco)
        fila_fecha.pack(fill="x", pady=3)
        ttk.Radiobutton(fila_fecha, text="Fecha exacta:", variable=self.modo, value="fecha").pack(side="left")
        ttk.Entry(fila_fecha, textvariable=self.var_fecha, width=14).pack(side="left", padx=(6, 0))
        ttk.Label(fila_fecha, text="YYYY-MM-DD", foreground=COLOR_GRIS).pack(side="left", padx=(4, 0))

        self.var_registrar = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            marco,
            text="Registrar en suscripciones (historial)",
            variable=self.var_registrar,
        ).pack(anchor="w", pady=(10, 0))

        self.lbl_preview = ttk.Label(marco, text="", foreground=COLOR_VERDE, font=("Segoe UI", 10, "bold"))
        self.lbl_preview.pack(anchor="w", pady=(10, 0))
        self.var_dias.trace_add("write", lambda *_: self._preview())
        self.var_fecha.trace_add("write", lambda *_: self._preview())
        self.modo.trace_add("write", lambda *_: self._preview())
        self._preview()

        botones = ttk.Frame(marco)
        botones.pack(fill="x", pady=(14, 0))
        ttk.Button(botones, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(botones, text="Activar", command=self._guardar).pack(side="right", padx=(0, 8))

        _centrar(self, 420, 290)

    def _calcular(self) -> str:
        if self.modo.get() == "fecha":
            return self.var_fecha.get().strip()
        try:
            dias = int(self.var_dias.get().strip())
        except Exception:
            raise AdminError("Los dias tienen que ser un numero entero.")
        if dias <= 0:
            raise AdminError("Los dias tienen que ser mayores a cero.")
        return sumar_dias(str(self.item.get("vence") or ""), dias)

    def _preview(self) -> None:
        try:
            vence = self._calcular()
            self.lbl_preview.configure(text=f"Nuevo vencimiento: {vence}")
        except Exception as e:
            self.lbl_preview.configure(text=str(e), foreground=COLOR_ROJO)

    def _guardar(self) -> None:
        try:
            vence = self._calcular()
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", vence):
                raise AdminError("La fecha tiene que ser YYYY-MM-DD.")
            self.on_save(vence, bool(self.var_registrar.get()))
        except Exception as e:
            messagebox.showerror("No se pudo activar", str(e), parent=self)
            return
        self.destroy()


class PagoDialog(tk.Toplevel):
    """Alta manual de un pago."""

    def __init__(self, parent: tk.Misc, on_save: Callable[[dict[str, Any]], None]) -> None:
        super().__init__(parent)
        self.on_save = on_save
        self.title("Nuevo pago manual")
        self.transient(parent)
        self.grab_set()
        self.resizable(False, False)
        self.configure(bg=COLOR_FONDO)

        marco = ttk.Frame(self, padding=16)
        marco.pack(fill="both", expand=True)
        marco.columnconfigure(1, weight=1)

        self.var_monto = tk.StringVar(value="29990")
        self.var_email = tk.StringVar()
        self.var_uid = tk.StringVar()
        self.var_orden = tk.StringVar()
        self.var_nota = tk.StringVar()
        self.var_id = tk.StringVar()

        filas = [
            ("ID del documento (opcional)", self.var_id),
            ("Monto en ARS", self.var_monto),
            ("Email", self.var_email),
            ("UID del tecnico", self.var_uid),
            ("Orden / referencia", self.var_orden),
            ("Nota", self.var_nota),
        ]
        for i, (texto, var) in enumerate(filas):
            ttk.Label(marco, text=texto).grid(row=i, column=0, sticky="w", pady=5, padx=(0, 10))
            ttk.Entry(marco, textvariable=var, width=40).grid(row=i, column=1, sticky="ew", pady=5)

        ttk.Label(
            marco,
            text="Si no pones ID se genera uno con la fecha y hora.",
            foreground=COLOR_GRIS,
        ).grid(row=len(filas), column=0, columnspan=2, sticky="w", pady=(6, 0))

        botones = ttk.Frame(marco)
        botones.grid(row=len(filas) + 1, column=0, columnspan=2, sticky="e", pady=(16, 0))
        ttk.Button(botones, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(botones, text="Guardar", command=self._guardar).pack(side="right", padx=(0, 8))

        _centrar(self, 500, 340)

    def _guardar(self) -> None:
        try:
            monto = float(self.var_monto.get().strip().replace(",", "."))
        except Exception:
            messagebox.showerror("Monto invalido", "Ingresa un monto numerico.", parent=self)
            return
        try:
            self.on_save(
                {
                    "monto": monto,
                    "email": self.var_email.get().strip(),
                    "uid": self.var_uid.get().strip(),
                    "orden_id": self.var_orden.get().strip(),
                    "nota": self.var_nota.get().strip(),
                    "doc_id": self.var_id.get().strip(),
                }
            )
        except Exception as e:
            messagebox.showerror("No se pudo guardar", str(e), parent=self)
            return
        self.destroy()


def admin_api_estados_inactivos() -> set[str]:
    return {
        "inactivo",
        "inactiva",
        "suspendido",
        "suspendida",
        "bloqueado",
        "bloqueada",
        "baja",
        "vencido",
        "vencida",
    }


class AdminApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITULO)
        self.geometry("1280x820")
        self.minsize(1080, 680)
        self.configure(bg=COLOR_FONDO)

        self.service: AdminService | None = None
        self.backend: admin_api.AdminBackend | None = None
        self.provider: Any = None
        self.project_id = admin_api.DEFAULT_PROJECT

        self.cred_var = tk.StringVar()
        self.project_var = tk.StringVar(value=admin_api.DEFAULT_PROJECT)
        self.status_var = tk.StringVar(value="Sin conectar")

        self._busy = False
        self._tecnicos: list[dict[str, Any]] = []
        self._pagos: list[dict[str, Any]] = []
        self._sessions: list[dict[str, Any]] = []
        self._suscripciones: list[dict[str, Any]] = []
        self._explorer_coleccion = ""
        self._explorer_docs: dict[str, dict[str, Any]] = {}

        self._configurar_estilos()
        self._construir()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.after(400, lambda: self.conectar(silencioso=True))

    # -- Estilos y construccion --------------------------------------------

    def _configurar_estilos(self) -> None:
        estilo = ttk.Style(self)
        try:
            estilo.theme_use("clam")
        except Exception:
            pass
        estilo.configure("Treeview", rowheight=25, font=("Segoe UI", 9))
        estilo.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        estilo.configure("TButton", padding=(8, 4))
        estilo.configure("TNotebook.Tab", padding=(14, 6))
        estilo.configure("Titulo.TLabel", font=("Segoe UI", 16, "bold"), foreground="#ffffff")
        estilo.configure("Sub.TLabel", font=("Segoe UI", 9), foreground="#d1d5db")
        estilo.configure("Estado.TLabel", font=("Segoe UI", 9), foreground=COLOR_GRIS)
        estilo.configure("Peligro.TButton", foreground=COLOR_ROJO)

    def _construir(self) -> None:
        barra = tk.Frame(self, bg=COLOR_BARRA, height=64)
        barra.pack(fill="x")
        barra.pack_propagate(False)
        tk.Label(
            barra,
            text="OptiChek - Administracion",
            bg=COLOR_BARRA,
            fg="#ffffff",
            font=("Segoe UI", 16, "bold"),
        ).pack(side="left", padx=18)
        tk.Label(
            barra,
            text="Firestore + Firebase Auth  |  solo para el creador",
            bg=COLOR_BARRA,
            fg="#9ca3af",
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(0, 18))

        conexion = ttk.Frame(self, padding=(14, 10))
        conexion.pack(fill="x")
        ttk.Label(conexion, text="Credencial:").pack(side="left")
        ttk.Entry(conexion, textvariable=self.cred_var, width=62).pack(side="left", padx=(6, 4))
        ttk.Button(conexion, text="Examinar...", command=self._elegir_credencial).pack(side="left")
        ttk.Label(conexion, text="Proyecto:").pack(side="left", padx=(14, 0))
        ttk.Entry(conexion, textvariable=self.project_var, width=20).pack(side="left", padx=(6, 4))
        ttk.Button(conexion, text="Conectar", command=self.conectar).pack(side="left", padx=(4, 0))
        ttk.Button(conexion, text="Ayuda", command=self._ayuda).pack(side="left", padx=(4, 0))
        ttk.Label(conexion, textvariable=self.status_var, style="Estado.TLabel").pack(side="left", padx=(14, 0))

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        self._construir_tab_tecnicos()
        self._construir_tab_pagos()
        self._construir_tab_sesiones()
        self._construir_tab_suscripciones()
        self._construir_tab_explorador()

        pie = ttk.Frame(self, padding=(12, 4))
        pie.pack(fill="x")
        ttk.Label(
            pie,
            text="Los cambios se aplican al instante en la app. Los pagos y suscripciones quedan como historial.",
            style="Estado.TLabel",
        ).pack(side="left")

    def _elegir_credencial(self) -> None:
        ruta = filedialog.askopenfilename(
            title="Service account de Firebase",
            filetypes=[("JSON", "*.json"), ("Todos", "*.*")],
        )
        if ruta:
            self.cred_var.set(ruta)

    def _ayuda(self) -> None:
        messagebox.showinfo(
            "Como conectar",
            "Opcion 1 (recomendada si ya usas Firebase CLI):\n"
            "  firebase login\n"
            "Deja la credencial vacia y presiona Conectar.\n\n"
            "Opcion 2 (service account):\n"
            "  1. Firebase Console -> Configuracion del proyecto -> Cuentas de servicio.\n"
            "  2. Generar nueva clave privada.\n"
            "  3. Guardala fuera del repositorio y elegila con Examinar.\n"
            "  Tambien podes definir FIREBASE_SERVICE_ACCOUNT.\n\n"
            "Nunca subas la service account al repositorio ni la incluyas en OptiChek.exe.",
            parent=self,
        )

    # -- Conexion y tareas --------------------------------------------------

    def _set_busy(self, busy: bool, texto: str = "") -> None:
        self._busy = busy
        self.status_var.set(texto or ("Trabajando..." if busy else "Listo"))
        try:
            self.config(cursor="watch" if busy else "")
        except Exception:
            pass

    def _run_async(
        self,
        texto: str,
        tarea: Callable[[], Any],
        al_terminar: Callable[[Any], None] | None = None,
        al_error: Callable[[Exception], None] | None = None,
    ) -> None:
        if self._busy:
            return
        self._set_busy(True, texto)

        def worker() -> None:
            try:
                resultado = tarea()
            except Exception as e:
                detalle = traceback.format_exc()
                self.after(0, lambda: self._fin_error(e, detalle, al_error))
            else:
                self.after(0, lambda: self._fin_ok(resultado, al_terminar))

        threading.Thread(target=worker, daemon=True).start()

    def _fin_ok(self, resultado: Any, callback: Callable[[Any], None] | None) -> None:
        self._set_busy(False, "Listo")
        if callback:
            callback(resultado)

    def _fin_error(
        self,
        error: Exception,
        detalle: str,
        callback: Callable[[Exception], None] | None,
    ) -> None:
        self._set_busy(False, "Error")
        if callback:
            callback(error)
        else:
            messagebox.showerror("Error", str(error), parent=self)

    def conectar(self, silencioso: bool = False) -> None:
        if self._busy:
            return
        ruta = self.cred_var.get().strip()
        proyecto = self.project_var.get().strip() or admin_api.DEFAULT_PROJECT

        def tarea() -> AdminService:
            provider, project = admin_api.crear_provider(ruta, proyecto)
            backend = admin_api.AdminBackend(provider, project)
            service = AdminService(backend)
            service.refresh_tecnicos()  # prueba real de permisos
            return service

        def ok(service: AdminService) -> None:
            self.service = service
            self.backend = service.backend
            self.provider = service.backend.provider
            self.project_id = service.backend.project_id
            self.project_var.set(self.project_id)
            self.status_var.set("Conectado a " + self.project_id)
            self._actualizar_todo()

        def error(e: Exception) -> None:
            self.status_var.set("Sin conexion")
            if not silencioso:
                messagebox.showerror(
                    "No se pudo conectar",
                    str(e) + "\n\nProba con 'firebase login' o elegi una service account.",
                    parent=self,
                )

        self._run_async("Conectando...", tarea, ok, error)

    def _actualizar_todo(self) -> None:
        if not self.service:
            return

        def tarea() -> None:
            self.service.refresh_all()

        def ok(_: Any) -> None:
            self._pintar_tecnicos()
            self._pintar_pagos()
            self._pintar_sesiones()
            self._pintar_suscripciones()
            self._cargar_colecciones()
            self.status_var.set(
                f"Conectado a {self.project_id}  |  "
                f"{len(self.service.tecnicos)} tecnicos, "
                f"{len(self.service.pagos)} pagos, "
                f"{len(self.service.sessions)} sesiones"
            )

        self._run_async("Actualizando datos...", tarea, ok)

    def _refrescar_despues_de_cambio(self, mensaje: str = "") -> None:
        if mensaje:
            self.status_var.set(mensaje)
        self._actualizar_todo()

    # -- Helpers de tablas --------------------------------------------------

    def _crear_tree(
        self,
        parent: tk.Misc,
        columnas: list[tuple[str, str, int, str]],
    ) -> tuple[ttk.Frame, ttk.Treeview]:
        marco = ttk.Frame(parent)
        marco.pack(fill="both", expand=True)
        tree = ttk.Treeview(
            marco,
            columns=[c[0] for c in columnas],
            show="headings",
            selectmode="browse",
        )
        for col, titulo, ancho, anchor in columnas:
            tree.heading(col, text=titulo)
            tree.column(col, width=ancho, anchor=anchor, stretch=True)
        vsb = ttk.Scrollbar(marco, orient="vertical", command=tree.yview)
        hsb = ttk.Scrollbar(marco, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        marco.rowconfigure(0, weight=1)
        marco.columnconfigure(0, weight=1)
        tree.tag_configure("inactivo", foreground=COLOR_ROJO)
        tree.tag_configure("aviso", foreground="#b45309")
        tree.tag_configure("ok", foreground="#166534")
        return marco, tree

    def _crear_detalle(self, parent: tk.Misc) -> tk.Text:
        marco = ttk.LabelFrame(parent, text="Detalle", padding=6)
        marco.pack(fill="x", pady=(6, 0))
        texto = tk.Text(
            marco,
            height=6,
            wrap="none",
            font=("Consolas", 9),
            bg="#ffffff",
            fg="#111827",
            state="disabled",
        )
        vsb = ttk.Scrollbar(marco, orient="vertical", command=texto.yview)
        texto.configure(yscrollcommand=vsb.set)
        texto.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        return texto

    def _mostrar_en_detalle(self, widget: tk.Text, data: Any) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", _json_legible(data))
        widget.configure(state="disabled")

    def _seleccion(self, tree: ttk.Treeview, que: str) -> str | None:
        sel = tree.selection()
        if not sel:
            messagebox.showinfo("Seleccion", f"Selecciona {que} primero.", parent=self)
            return None
        return str(sel[0])

    # -- Pestana Tecnicos ---------------------------------------------------

    def _construir_tab_tecnicos(self) -> None:
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text="Tecnicos y licencias")

        filtro = ttk.Frame(tab)
        filtro.pack(fill="x")
        ttk.Label(filtro, text="Buscar:").pack(side="left")
        self.var_buscar_tecnicos = tk.StringVar()
        entrada = ttk.Entry(filtro, textvariable=self.var_buscar_tecnicos, width=34)
        entrada.pack(side="left", padx=(6, 4))
        entrada.bind("<Return>", lambda e: self._pintar_tecnicos())
        ttk.Button(filtro, text="Filtrar", command=self._pintar_tecnicos).pack(side="left")
        ttk.Button(filtro, text="Mostrar todos", command=self._limpiar_filtro_tecnicos).pack(side="left", padx=(4, 0))
        ttk.Button(filtro, text="Actualizar", command=self._actualizar_todo).pack(side="left", padx=(4, 0))

        botones1 = ttk.Frame(tab)
        botones1.pack(fill="x", pady=(6, 0))
        ttk.Button(botones1, text="Nuevo tecnico", command=self._nuevo_tecnico).pack(side="left")
        ttk.Button(botones1, text="Editar", command=self._editar_tecnico).pack(side="left", padx=(4, 0))
        ttk.Button(botones1, text="Eliminar", command=self._eliminar_tecnico).pack(side="left", padx=(4, 0))
        ttk.Button(botones1, text="Activar / renovar", command=self._renovar_tecnico).pack(side="left", padx=(12, 0))
        ttk.Button(botones1, text="Quitar licencia", command=self._quitar_licencia).pack(side="left", padx=(4, 0))
        ttk.Button(botones1, text="Inactivar", command=lambda: self._cambiar_estado("inactivo")).pack(side="left", padx=(4, 0))
        ttk.Button(botones1, text="Reactivar", command=lambda: self._cambiar_estado("activa")).pack(side="left", padx=(4, 0))

        botones2 = ttk.Frame(tab)
        botones2.pack(fill="x", pady=(4, 6))
        ttk.Button(botones2, text="Bloquear acceso", command=lambda: self._bloquear(True)).pack(side="left")
        ttk.Button(botones2, text="Habilitar acceso", command=lambda: self._bloquear(False)).pack(side="left", padx=(4, 0))
        ttk.Button(botones2, text="Verificar email", command=self._verificar_email).pack(side="left", padx=(4, 0))
        ttk.Button(botones2, text="Restablecer clave", command=self._reset_password).pack(side="left", padx=(4, 0))
        ttk.Button(botones2, text="Editar JSON del perfil", command=self._editar_json_tecnico).pack(side="left", padx=(12, 0))
        ttk.Button(botones2, text="Ver detalle", command=self._detalle_tecnico).pack(side="left", padx=(4, 0))

        _, self.tree_tecnicos = self._crear_tree(
            tab,
            [
                ("email", "Email", 230, "w"),
                ("nombre", "Nombre", 140, "w"),
                ("vence", "Vence", 95, "w"),
                ("estado", "Estado", 85, "w"),
                ("acceso", "Acceso", 80, "w"),
                ("verificado", "Email verif.", 80, "w"),
                ("whatsapp", "WhatsApp", 110, "w"),
                ("uid", "UID", 235, "w"),
            ],
        )
        self.tree_tecnicos.bind("<<TreeviewSelect>>", lambda e: self._detalle_tecnico(automatico=True))
        self.tree_tecnicos.bind("<Double-1>", lambda e: self._editar_tecnico())
        self.detalle_tecnicos = self._crear_detalle(tab)

    def _limpiar_filtro_tecnicos(self) -> None:
        self.var_buscar_tecnicos.set("")
        self._pintar_tecnicos()

    def _pintar_tecnicos(self) -> None:
        if not self.service:
            return
        arbol = self.tree_tecnicos
        for item in arbol.get_children():
            arbol.delete(item)
        filtro = self.var_buscar_tecnicos.get().strip().lower()
        self._tecnicos = []
        for t in self.service.tecnicos:
            texto = " ".join(
                str(t.get(k) or "") for k in ("email", "nombre", "uid", "whatsapp")
            ).lower()
            if filtro and filtro not in texto:
                continue
            self._tecnicos.append(t)
            tags = []
            if t.get("disabled"):
                tags.append("inactivo")
            elif str(t.get("estado") or "").lower() in admin_api_estados_inactivos():
                tags.append("inactivo")
            elif not t.get("exists"):
                tags.append("aviso")
            elif t.get("vence"):
                tags.append("ok")
            arbol.insert(
                "",
                "end",
                iid=t["uid"],
                values=(
                    t.get("email") or "",
                    t.get("nombre") or "",
                    t.get("vence") or "(sin licencia)",
                    t.get("estado") or "",
                    "Bloqueado" if t.get("disabled") else "Habilitado",
                    "Si" if t.get("email_verified") else "No",
                    t.get("whatsapp") or "",
                    t.get("uid") or "",
                ),
                tags=tuple(tags),
            )

    def _tecnico_sel(self) -> dict[str, Any] | None:
        uid = self._seleccion(self.tree_tecnicos, "un tecnico")
        if not uid:
            return None
        return self.service.tecnicos_by_uid.get(uid) if self.service else None

    def _detalle_tecnico(self, automatico: bool = False) -> None:
        uid = self.tree_tecnicos.selection()
        if not uid or not self.service:
            return
        t = self.service.tecnicos_by_uid.get(str(uid[0]))
        if not t:
            return
        data = {
            "UID": t.get("uid"),
            "Email": t.get("email"),
            "Email en Auth": t.get("auth_email"),
            "Nombre": t.get("nombre"),
            "WhatsApp": t.get("whatsapp"),
            "Vence": t.get("vence"),
            "Estado": t.get("estado"),
            "Acceso deshabilitado": t.get("disabled"),
            "Email verificado": t.get("email_verified"),
            "Ultimo login": t.get("last_login"),
            "Perfil en Firestore": t.get("exists"),
            "Campos": t.get("fields"),
        }
        self._mostrar_en_detalle(self.detalle_tecnicos, data)

    def _nuevo_tecnico(self) -> None:
        if not self.service:
            return

        def guardar(data: dict[str, Any]) -> None:
            self.service.crear_tecnico(
                email=data["email"],
                password=data["password"],
                nombre=data["nombre"],
                vence=data["vence"],
                estado=data["estado"],
                whatsapp=data["whatsapp"],
                logo_url=data["logo_url"],
                color=data["color"],
                email_verified=data["email_verified"],
                disabled=data["disabled"],
            )
            self._refrescar_despues_de_cambio("Tecnico creado.")

        TecnicoDialog(self, None, guardar)

    def _editar_tecnico(self) -> None:
        if not self.service:
            return
        t = self._tecnico_sel()
        if not t:
            return

        def guardar(data: dict[str, Any]) -> None:
            self.service.actualizar_tecnico(t["uid"], **data)
            self._refrescar_despues_de_cambio("Tecnico actualizado.")

        TecnicoDialog(self, t, guardar)

    def _eliminar_tecnico(self) -> None:
        if not self.service:
            return
        t = self._tecnico_sel()
        if not t:
            return
        if not messagebox.askyesno(
            "Eliminar tecnico",
            "Se va a eliminar la cuenta de Auth, el perfil de Firestore y la sesion de:\n\n"
            f"{t.get('email')}\nUID: {t.get('uid')}\n\n"
            "Los pagos y suscripciones quedan como historial.\n\n¿Continuar?",
            parent=self,
        ):
            return
        try:
            self.service.eliminar_tecnico(t["uid"])
        except Exception as e:
            messagebox.showerror("No se pudo eliminar", str(e), parent=self)
            return
        self._refrescar_despues_de_cambio("Tecnico eliminado.")

    def _renovar_tecnico(self) -> None:
        if not self.service:
            return
        t = self._tecnico_sel()
        if not t:
            return

        def guardar(vence: str, registrar: bool) -> None:
            self.service.activar_tecnico(t["uid"], vence, registrar=registrar)
            self._refrescar_despues_de_cambio(f"Licencia activa hasta {vence}.")

        RenovarDialog(self, t, guardar)

    def _quitar_licencia(self) -> None:
        if not self.service:
            return
        t = self._tecnico_sel()
        if not t:
            return
        if not messagebox.askyesno(
            "Quitar licencia",
            f"¿Quitar la licencia de {t.get('email')}?\n\nEl vencimiento y el estado quedan vacios.",
            parent=self,
        ):
            return
        try:
            self.service.quitar_licencia(t["uid"])
        except Exception as e:
            messagebox.showerror("No se pudo quitar", str(e), parent=self)
            return
        self._refrescar_despues_de_cambio("Licencia quitada.")

    def _cambiar_estado(self, estado: str) -> None:
        if not self.service:
            return
        t = self._tecnico_sel()
        if not t:
            return
        try:
            self.service.cambiar_estado(t["uid"], estado)
        except Exception as e:
            messagebox.showerror("No se pudo cambiar el estado", str(e), parent=self)
            return
        self._refrescar_despues_de_cambio(f"Estado: {estado or '(vacio)'}.")

    def _bloquear(self, bloquear: bool) -> None:
        if not self.service or not self.backend:
            return
        t = self._tecnico_sel()
        if not t:
            return
        accion = "bloquear" if bloquear else "habilitar"
        if not messagebox.askyesno(
            "Acceso",
            f"¿{accion.capitalize()} el inicio de sesion de {t.get('email')}?",
            parent=self,
        ):
            return
        try:
            self.backend.update_user(t["uid"], disableUser=bloquear)
        except Exception as e:
            messagebox.showerror("No se pudo cambiar el acceso", str(e), parent=self)
            return
        self._refrescar_despues_de_cambio("Acceso actualizado.")

    def _verificar_email(self) -> None:
        if not self.service or not self.backend:
            return
        t = self._tecnico_sel()
        if not t:
            return
        try:
            self.backend.update_user(t["uid"], emailVerified=True)
        except Exception as e:
            messagebox.showerror("No se pudo verificar", str(e), parent=self)
            return
        self._refrescar_despues_de_cambio("Email marcado como verificado.")

    def _reset_password(self) -> None:
        if not self.service:
            return
        t = self._tecnico_sel()
        if not t:
            return
        email = t.get("email") or t.get("auth_email") or ""
        if not email:
            messagebox.showinfo("Sin email", "La cuenta no tiene email.", parent=self)
            return
        if not messagebox.askyesno(
            "Restablecer contrasena",
            f"¿Enviar el email de restablecimiento a {email}?",
            parent=self,
        ):
            return
        try:
            self.service.restablecer_password(email)
        except Exception as e:
            messagebox.showerror("No se pudo enviar", str(e), parent=self)
            return
        messagebox.showinfo("Enviado", "Se envio el email de restablecimiento.", parent=self)

    def _editar_json_tecnico(self) -> None:
        if not self.service:
            return
        t = self._tecnico_sel()
        if not t:
            return

        def guardar(data: dict[str, Any]) -> None:
            self.service.guardar_documento("tecnicos/" + t["uid"], data, hints=t.get("hints"))
            self._refrescar_despues_de_cambio("Perfil actualizado.")

        JsonDialog(
            self,
            f"Perfil de {t.get('email')}",
            t.get("fields") or {},
            guardar,
        )


    # -- Pestana Pagos ------------------------------------------------------

    def _construir_tab_pagos(self) -> None:
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text="Pagos")

        filtro = ttk.Frame(tab)
        filtro.pack(fill="x")
        ttk.Label(filtro, text="Buscar:").pack(side="left")
        self.var_buscar_pagos = tk.StringVar()
        entrada = ttk.Entry(filtro, textvariable=self.var_buscar_pagos, width=40)
        entrada.pack(side="left", padx=(6, 4))
        entrada.bind("<Return>", lambda e: self._pintar_pagos())
        ttk.Button(filtro, text="Filtrar", command=self._pintar_pagos).pack(side="left")
        ttk.Button(filtro, text="Mostrar todos", command=self._limpiar_filtro_pagos).pack(side="left", padx=(4, 0))
        ttk.Button(filtro, text="Actualizar", command=self._actualizar_todo).pack(side="left", padx=(4, 0))

        botones = ttk.Frame(tab)
        botones.pack(fill="x", pady=(6, 6))
        ttk.Button(botones, text="Nuevo pago manual", command=self._nuevo_pago).pack(side="left")
        ttk.Button(botones, text="Editar JSON", command=self._editar_pago).pack(side="left", padx=(4, 0))
        ttk.Button(botones, text="Eliminar", command=self._eliminar_pago).pack(side="left", padx=(4, 0))
        ttk.Button(botones, text="Ver detalle", command=self._detalle_pago).pack(side="left", padx=(4, 0))

        _, self.tree_pagos = self._crear_tree(
            tab,
            [
                ("id", "Documento", 300, "w"),
                ("monto", "Monto", 90, "e"),
                ("email", "Email", 220, "w"),
                ("uid", "UID tecnico", 235, "w"),
                ("orden", "Orden", 220, "w"),
                ("fecha", "Fecha", 145, "w"),
                ("origen", "Origen", 95, "w"),
            ],
        )
        self.tree_pagos.bind("<<TreeviewSelect>>", lambda e: self._detalle_pago(automatico=True))
        self.tree_pagos.bind("<Double-1>", lambda e: self._editar_pago())
        self.detalle_pagos = self._crear_detalle(tab)

    def _limpiar_filtro_pagos(self) -> None:
        self.var_buscar_pagos.set("")
        self._pintar_pagos()

    def _pintar_pagos(self) -> None:
        if not self.service:
            return
        arbol = self.tree_pagos
        for item in arbol.get_children():
            arbol.delete(item)
        filtro = self.var_buscar_pagos.get().strip().lower()
        self._pagos = []
        for p in self.service.pagos:
            texto = " ".join(
                str(p.get(k) or "") for k in ("id", "email", "uid", "orden_id", "origen")
            ).lower()
            if filtro and filtro not in texto:
                continue
            self._pagos.append(p)
            monto = p.get("monto")
            try:
                monto_txt = f"${float(monto):,.0f}".replace(",", ".")
            except Exception:
                monto_txt = _texto(monto)
            arbol.insert(
                "",
                "end",
                iid=p["id"],
                values=(
                    p.get("id") or "",
                    monto_txt,
                    p.get("email") or "",
                    p.get("uid") or "",
                    p.get("orden_id") or "",
                    fecha_legible(p.get("fecha")),
                    p.get("origen") or "",
                ),
            )

    def _pago_sel(self) -> dict[str, Any] | None:
        doc_id = self._seleccion(self.tree_pagos, "un pago")
        if not doc_id:
            return None
        for p in self._pagos:
            if p["id"] == doc_id:
                return p
        return None

    def _detalle_pago(self, automatico: bool = False) -> None:
        p = self._pago_sel()
        if not p:
            return
        self._mostrar_en_detalle(self.detalle_pagos, p.get("fields") or {})

    def _nuevo_pago(self) -> None:
        if not self.service:
            return

        def guardar(data: dict[str, Any]) -> None:
            self.service.crear_pago(**data)
            self._refrescar_despues_de_cambio("Pago manual creado.")

        PagoDialog(self, guardar)

    def _editar_pago(self) -> None:
        if not self.service:
            return
        p = self._pago_sel()
        if not p:
            return

        def guardar(data: dict[str, Any]) -> None:
            self.service.guardar_documento("pagos/" + p["id"], data, hints=p.get("hints"))
            self._refrescar_despues_de_cambio("Pago actualizado.")

        JsonDialog(self, "Pago " + p["id"], p.get("fields") or {}, guardar)

    def _eliminar_pago(self) -> None:
        if not self.service:
            return
        p = self._pago_sel()
        if not p:
            return
        if not messagebox.askyesno(
            "Eliminar pago",
            f"¿Eliminar el documento de pago?\n\n{p.get('id')}\n\n"
            "Esto no modifica la licencia del tecnico; solo borra el registro.",
            parent=self,
        ):
            return
        try:
            self.service.eliminar_documento("pagos/" + p["id"])
        except Exception as e:
            messagebox.showerror("No se pudo eliminar", str(e), parent=self)
            return
        self._refrescar_despues_de_cambio("Pago eliminado.")

    # -- Pestana Sesiones ---------------------------------------------------

    def _construir_tab_sesiones(self) -> None:
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text="Sesiones")

        filtro = ttk.Frame(tab)
        filtro.pack(fill="x")
        ttk.Label(filtro, text="Buscar:").pack(side="left")
        self.var_buscar_sesiones = tk.StringVar()
        entrada = ttk.Entry(filtro, textvariable=self.var_buscar_sesiones, width=40)
        entrada.pack(side="left", padx=(6, 4))
        entrada.bind("<Return>", lambda e: self._pintar_sesiones())
        ttk.Button(filtro, text="Filtrar", command=self._pintar_sesiones).pack(side="left")
        ttk.Button(filtro, text="Mostrar todos", command=self._limpiar_filtro_sesiones).pack(side="left", padx=(4, 0))
        ttk.Button(filtro, text="Actualizar", command=self._actualizar_todo).pack(side="left", padx=(4, 0))

        botones = ttk.Frame(tab)
        botones.pack(fill="x", pady=(6, 6))
        ttk.Button(botones, text="Cerrar sesion (borrar)", command=self._cerrar_sesion).pack(side="left")
        ttk.Button(botones, text="Editar JSON", command=self._editar_sesion).pack(side="left", padx=(4, 0))
        ttk.Button(botones, text="Ver detalle", command=self._detalle_sesion).pack(side="left", padx=(4, 0))
        ttk.Label(
            botones,
            text="Borrar la sesion fuerza el cierre en la proxima validacion de esa PC.",
            foreground=COLOR_GRIS,
        ).pack(side="left", padx=(14, 0))

        _, self.tree_sesiones = self._crear_tree(
            tab,
            [
                ("uid", "UID", 250, "w"),
                ("email", "Email", 250, "w"),
                ("session_id", "Session ID", 330, "w"),
                ("ultima", "Ultima actividad", 150, "w"),
            ],
        )
        self.tree_sesiones.bind("<<TreeviewSelect>>", lambda e: self._detalle_sesion(automatico=True))
        self.detalle_sesiones = self._crear_detalle(tab)

    def _limpiar_filtro_sesiones(self) -> None:
        self.var_buscar_sesiones.set("")
        self._pintar_sesiones()

    def _pintar_sesiones(self) -> None:
        if not self.service:
            return
        arbol = self.tree_sesiones
        for item in arbol.get_children():
            arbol.delete(item)
        filtro = self.var_buscar_sesiones.get().strip().lower()
        self._sessions = []
        for s in self.service.sessions:
            texto = " ".join(str(s.get(k) or "") for k in ("uid", "email", "session_id")).lower()
            if filtro and filtro not in texto:
                continue
            self._sessions.append(s)
            arbol.insert(
                "",
                "end",
                iid=s["uid"],
                values=(
                    s.get("uid") or "",
                    s.get("email") or "",
                    s.get("session_id") or "",
                    fecha_legible(s.get("ultima_actividad")),
                ),
            )

    def _sesion_sel(self) -> dict[str, Any] | None:
        uid = self._seleccion(self.tree_sesiones, "una sesion")
        if not uid:
            return None
        for s in self._sessions:
            if s["uid"] == uid:
                return s
        return None

    def _detalle_sesion(self, automatico: bool = False) -> None:
        s = self._sesion_sel()
        if not s:
            return
        self._mostrar_en_detalle(self.detalle_sesiones, s.get("fields") or {})

    def _cerrar_sesion(self) -> None:
        if not self.service:
            return
        s = self._sesion_sel()
        if not s:
            return
        if not messagebox.askyesno(
            "Cerrar sesion",
            f"¿Borrar la sesion de {s.get('email') or s.get('uid')}?\n\n"
            "La app de esa PC va a cerrar la sesion en la proxima validacion.",
            parent=self,
        ):
            return
        try:
            self.service.cerrar_sesion(s["uid"])
        except Exception as e:
            messagebox.showerror("No se pudo cerrar", str(e), parent=self)
            return
        self._refrescar_despues_de_cambio("Sesion eliminada.")

    def _editar_sesion(self) -> None:
        if not self.service:
            return
        s = self._sesion_sel()
        if not s:
            return

        def guardar(data: dict[str, Any]) -> None:
            self.service.guardar_documento("sessions/" + s["uid"], data, hints=s.get("hints"))
            self._refrescar_despues_de_cambio("Sesion actualizada.")

        JsonDialog(self, "Sesion de " + (s.get("email") or s["uid"]), s.get("fields") or {}, guardar)

    # -- Pestana Suscripciones ----------------------------------------------

    def _construir_tab_suscripciones(self) -> None:
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text="Suscripciones")

        filtro = ttk.Frame(tab)
        filtro.pack(fill="x")
        ttk.Label(filtro, text="Buscar:").pack(side="left")
        self.var_buscar_suscripciones = tk.StringVar()
        entrada = ttk.Entry(filtro, textvariable=self.var_buscar_suscripciones, width=40)
        entrada.pack(side="left", padx=(6, 4))
        entrada.bind("<Return>", lambda e: self._pintar_suscripciones())
        ttk.Button(filtro, text="Filtrar", command=self._pintar_suscripciones).pack(side="left")
        ttk.Button(filtro, text="Mostrar todos", command=self._limpiar_filtro_suscripciones).pack(side="left", padx=(4, 0))
        ttk.Button(filtro, text="Actualizar", command=self._actualizar_todo).pack(side="left", padx=(4, 0))

        botones = ttk.Frame(tab)
        botones.pack(fill="x", pady=(6, 6))
        ttk.Button(botones, text="Nueva suscripcion", command=self._nueva_suscripcion).pack(side="left")
        ttk.Button(botones, text="Editar JSON", command=self._editar_suscripcion).pack(side="left", padx=(4, 0))
        ttk.Button(botones, text="Eliminar", command=self._eliminar_suscripcion).pack(side="left", padx=(4, 0))
        ttk.Button(botones, text="Ver detalle", command=self._detalle_suscripcion).pack(side="left", padx=(4, 0))

        _, self.tree_suscripciones = self._crear_tree(
            tab,
            [
                ("id", "Documento", 240, "w"),
                ("tecnico_id", "UID tecnico", 240, "w"),
                ("email", "Email", 230, "w"),
                ("vence", "Vence", 100, "w"),
                ("estado", "Estado", 100, "w"),
                ("creado", "Creado", 150, "w"),
            ],
        )
        self.tree_suscripciones.bind("<<TreeviewSelect>>", lambda e: self._detalle_suscripcion(automatico=True))
        self.detalle_suscripciones = self._crear_detalle(tab)

    def _limpiar_filtro_suscripciones(self) -> None:
        self.var_buscar_suscripciones.set("")
        self._pintar_suscripciones()

    def _pintar_suscripciones(self) -> None:
        if not self.service:
            return
        arbol = self.tree_suscripciones
        for item in arbol.get_children():
            arbol.delete(item)
        filtro = self.var_buscar_suscripciones.get().strip().lower()
        self._suscripciones = []
        for s in self.service.suscripciones:
            texto = " ".join(
                str(s.get(k) or "") for k in ("id", "tecnico_id", "email", "estado")
            ).lower()
            if filtro and filtro not in texto:
                continue
            self._suscripciones.append(s)
            arbol.insert(
                "",
                "end",
                iid=s["id"],
                values=(
                    s.get("id") or "",
                    s.get("tecnico_id") or "",
                    s.get("email") or "",
                    s.get("vence") or "",
                    s.get("estado") or "",
                    fecha_legible(s.get("creado_en")),
                ),
            )

    def _suscripcion_sel(self) -> dict[str, Any] | None:
        doc_id = self._seleccion(self.tree_suscripciones, "una suscripcion")
        if not doc_id:
            return None
        for s in self._suscripciones:
            if s["id"] == doc_id:
                return s
        return None

    def _detalle_suscripcion(self, automatico: bool = False) -> None:
        s = self._suscripcion_sel()
        if not s:
            return
        self._mostrar_en_detalle(self.detalle_suscripciones, s.get("fields") or {})

    def _nueva_suscripcion(self) -> None:
        if not self.service:
            return
        doc_id = simpledialog.askstring(
            "Nueva suscripcion",
            "ID del documento (opcional, vacio = automatico):",
            parent=self,
        )
        if doc_id is None:
            return
        ahora = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        inicial = {
            "tecnico_id": "",
            "vence": "",
            "estado": "manual",
            "creado_en": ahora,
        }

        def guardar(data: dict[str, Any]) -> None:
            self.service.nuevo_documento(
                "suscripciones",
                data,
                doc_id=doc_id.strip(),
                hints={"creado_en": ("timestamp", None)},
            )
            self._refrescar_despues_de_cambio("Suscripcion creada.")

        JsonDialog(self, "Nueva suscripcion", inicial, guardar)

    def _editar_suscripcion(self) -> None:
        if not self.service:
            return
        s = self._suscripcion_sel()
        if not s:
            return

        def guardar(data: dict[str, Any]) -> None:
            self.service.guardar_documento(
                "suscripciones/" + s["id"], data, hints=s.get("hints")
            )
            self._refrescar_despues_de_cambio("Suscripcion actualizada.")

        JsonDialog(self, "Suscripcion " + s["id"], s.get("fields") or {}, guardar)

    def _eliminar_suscripcion(self) -> None:
        if not self.service:
            return
        s = self._suscripcion_sel()
        if not s:
            return
        if not messagebox.askyesno(
            "Eliminar suscripcion",
            f"¿Eliminar el documento de suscripcion {s.get('id')}?",
            parent=self,
        ):
            return
        try:
            self.service.eliminar_documento("suscripciones/" + s["id"])
        except Exception as e:
            messagebox.showerror("No se pudo eliminar", str(e), parent=self)
            return
        self._refrescar_despues_de_cambio("Suscripcion eliminada.")

    # -- Pestana Explorador -------------------------------------------------

    def _construir_tab_explorador(self) -> None:
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text="Explorador de Firestore")

        izquierda = ttk.LabelFrame(tab, text="Colecciones", padding=6)
        izquierda.pack(side="left", fill="y", padx=(0, 8))
        self.lista_colecciones = tk.Listbox(izquierda, width=28, exportselection=False)
        self.lista_colecciones.pack(fill="both", expand=True)
        self.lista_colecciones.bind("<<ListboxSelect>>", lambda e: self._abrir_coleccion())
        ttk.Button(izquierda, text="Actualizar lista", command=self._cargar_colecciones).pack(fill="x", pady=(6, 2))
        fila = ttk.Frame(izquierda)
        fila.pack(fill="x")
        self.var_coleccion_manual = tk.StringVar()
        ttk.Entry(fila, textvariable=self.var_coleccion_manual, width=16).pack(side="left", fill="x", expand=True)
        ttk.Button(fila, text="Abrir", command=lambda: self._abrir_coleccion(self.var_coleccion_manual.get())).pack(
            side="left", padx=(4, 0)
        )

        derecha = ttk.Frame(tab)
        derecha.pack(side="left", fill="both", expand=True)
        self.lbl_coleccion = ttk.Label(derecha, text="Selecciona una coleccion", font=("Segoe UI", 10, "bold"))
        self.lbl_coleccion.pack(anchor="w")

        botones = ttk.Frame(derecha)
        botones.pack(fill="x", pady=(6, 6))
        ttk.Button(botones, text="Actualizar documentos", command=lambda: self._abrir_coleccion(self._explorer_coleccion)).pack(
            side="left"
        )
        ttk.Button(botones, text="Nuevo documento", command=self._nuevo_doc_explorador).pack(side="left", padx=(4, 0))
        ttk.Button(botones, text="Editar JSON", command=self._editar_doc_explorador).pack(side="left", padx=(4, 0))
        ttk.Button(botones, text="Eliminar", command=self._eliminar_doc_explorador).pack(side="left", padx=(4, 0))
        ttk.Button(botones, text="Ver detalle", command=self._detalle_doc_explorador).pack(side="left", padx=(4, 0))

        _, self.tree_explorer = self._crear_tree(
            derecha,
            [
                ("id", "ID del documento", 320, "w"),
                ("resumen", "Resumen", 650, "w"),
            ],
        )
        self.tree_explorer.bind("<<TreeviewSelect>>", lambda e: self._detalle_doc_explorador(automatico=True))
        self.detalle_explorer = self._crear_detalle(derecha)

    def _cargar_colecciones(self) -> None:
        if not self.service:
            return
        try:
            colecciones = self.service.listar_colecciones()
        except Exception as e:
            messagebox.showerror("No se pudieron listar las colecciones", str(e), parent=self)
            return
        self.lista_colecciones.delete(0, "end")
        for c in colecciones:
            self.lista_colecciones.insert("end", c)

    def _abrir_coleccion(self, nombre: str | None = None) -> None:
        if not self.service:
            return
        if nombre is None:
            sel = self.lista_colecciones.curselection()
            if not sel:
                return
            nombre = self.lista_colecciones.get(sel[0])
        nombre = str(nombre or "").strip()
        if not nombre:
            return
        self._explorer_coleccion = nombre
        self.lbl_coleccion.configure(text="Coleccion: " + nombre)

        def tarea() -> list[dict[str, Any]]:
            return self.service.listar_documentos(nombre)

        def ok(docs: list[dict[str, Any]]) -> None:
            self._explorer_docs = {}
            arbol = self.tree_explorer
            for item in arbol.get_children():
                arbol.delete(item)
            for doc in docs:
                doc_id = admin_api.document_id(doc)
                if not doc_id:
                    continue
                self._explorer_docs[doc_id] = doc
                campos = admin_api.decode_fields(doc.get("fields") or {})
                resumen = self._resumen_doc(campos)
                arbol.insert("", "end", iid=doc_id, values=(doc_id, resumen))
            self.status_var.set(f"{len(docs)} documentos en {nombre}")

        self._run_async(f"Leyendo {nombre}...", tarea, ok)

    def _resumen_doc(self, campos: dict[str, Any]) -> str:
        partes = []
        for k, v in list(campos.items())[:5]:
            texto = _texto(v)
            if len(texto) > 60:
                texto = texto[:57] + "..."
            partes.append(f"{k}={texto}")
        return "  |  ".join(partes)

    def _doc_explorer_sel(self) -> tuple[str, dict[str, Any]] | None:
        doc_id = self._seleccion(self.tree_explorer, "un documento")
        if not doc_id:
            return None
        doc = self._explorer_docs.get(doc_id)
        if not doc:
            return None
        return doc_id, doc

    def _detalle_doc_explorador(self, automatico: bool = False) -> None:
        sel = self._doc_explorer_sel()
        if not sel:
            return
        _, doc = sel
        self._mostrar_en_detalle(
            self.detalle_explorer,
            admin_api.decode_fields(doc.get("fields") or {}),
        )

    def _nuevo_doc_explorador(self) -> None:
        if not self.service or not self._explorer_coleccion:
            messagebox.showinfo("Coleccion", "Primero selecciona una coleccion.", parent=self)
            return
        doc_id = simpledialog.askstring(
            "Nuevo documento",
            "ID del documento (vacio = automatico):",
            parent=self,
        )
        if doc_id is None:
            return

        def guardar(data: dict[str, Any]) -> None:
            self.service.nuevo_documento(
                self._explorer_coleccion, data, doc_id=doc_id.strip()
            )
            self._abrir_coleccion(self._explorer_coleccion)

        JsonDialog(self, f"Nuevo documento en {self._explorer_coleccion}", {}, guardar)

    def _editar_doc_explorador(self) -> None:
        if not self.service:
            return
        sel = self._doc_explorer_sel()
        if not sel:
            return
        doc_id, doc = sel
        hints = admin_api.field_hints(doc.get("fields") or {})

        def guardar(data: dict[str, Any]) -> None:
            self.service.guardar_documento(
                f"{self._explorer_coleccion}/{doc_id}", data, hints=hints
            )
            self._abrir_coleccion(self._explorer_coleccion)

        JsonDialog(
            self,
            f"{self._explorer_coleccion}/{doc_id}",
            admin_api.decode_fields(doc.get("fields") or {}),
            guardar,
        )

    def _eliminar_doc_explorador(self) -> None:
        if not self.service:
            return
        sel = self._doc_explorer_sel()
        if not sel:
            return
        doc_id, _ = sel
        if not messagebox.askyesno(
            "Eliminar documento",
            f"¿Eliminar {self._explorer_coleccion}/{doc_id}?",
            parent=self,
        ):
            return
        try:
            self.service.eliminar_documento(f"{self._explorer_coleccion}/{doc_id}")
        except Exception as e:
            messagebox.showerror("No se pudo eliminar", str(e), parent=self)
            return
        self._abrir_coleccion(self._explorer_coleccion)


def main() -> None:
    app = AdminApp()
    app.mainloop()


if __name__ == "__main__":
    main()
