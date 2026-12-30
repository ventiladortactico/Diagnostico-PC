import os
import queue
import threading
import traceback
import webbrowser
from tkinter import BooleanVar, filedialog, messagebox

import customtkinter as ctk
from PIL import Image

import firebase_config
import nucleo


# --- Paleta y tipografia (alineadas con el sitio web) -----------------------
ACENTO = "#3b82f6"
ACENTO_CLARO = "#60a5fa"
ACENTO_FUERTE = "#2f6fed"
ACENTO_HOVER = "#2563eb"
VERDE = "#10b981"
VERDE_CLARO = "#34d399"
VERDE_OSCURO = "#059669"
ROJO = "#ef4444"
ROJO_CLARO = "#fb7185"
AMBAR = "#f59e0b"
AMBAR_CLARO = "#fbbf24"
GRIS = "#94a3b8"

FONDO = "#080c14"
FONDO_2 = "#0b0f17"
PANEL = "#0d1422"
BARRA = "#0a101b"
CARD = "#121b2a"
CARD_2 = "#1e293b"
CAMPO = "#0b1320"
BORDE = "#232e3f"
GHOST = "#0f1625"
BORDE_FUERTE = "#334155"
TEXTO = "#f8fafc"
TEXTO2 = "#94a3b8"
TEXTO3 = "#64748b"

FUENTE = "Segoe UI"
MONO = "Consolas"
_ICONOS_CACHE = {}


def _rgb(color):
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _icono(nombre, color=TEXTO2, tam=16):
    """Carga un icono PNG de ui_icons y lo tiñe con el color pedido."""
    clave = ("icono", nombre, color, tam)
    if clave in _ICONOS_CACHE:
        return _ICONOS_CACHE[clave]
    imagen = None
    try:
        ruta = nucleo.recurso(os.path.join("ui_icons", f"{nombre}.png"))
        with Image.open(ruta) as src:
            base = src.convert("RGBA")
        r, g, b = _rgb(color)
        tenida = Image.new("RGBA", base.size, (r, g, b, 0))
        tenida.putalpha(base.getchannel("A"))
        imagen = ctk.CTkImage(light_image=tenida, dark_image=tenida, size=(tam, tam))
    except Exception:
        imagen = None
    _ICONOS_CACHE[clave] = imagen
    return imagen


def _logo(tam=38):
    clave = ("logo", tam)
    if clave not in _ICONOS_CACHE:
        imagen = None
        try:
            with Image.open(nucleo.recurso("optichek_logo.png")) as src:
                base = src.convert("RGBA")
            imagen = ctk.CTkImage(light_image=base, dark_image=base, size=(tam, tam))
        except Exception:
            imagen = None
        _ICONOS_CACHE[clave] = imagen
    return _ICONOS_CACHE[clave]


def _cargar_fuentes():
    """Registra las fuentes Inter y JetBrains Mono del programa (sin instalarlas)."""
    try:
        import ctypes
        carpeta = nucleo.recurso("fonts")
        if not os.path.isdir(carpeta):
            return
        for nombre in sorted(os.listdir(carpeta)):
            if nombre.lower().endswith(".ttf"):
                ctypes.windll.gdi32.AddFontResourceExW(os.path.join(carpeta, nombre), 0x10, 0)
    except Exception:
        pass


def _detectar_fuentes():
    global FUENTE, MONO
    try:
        import tkinter.font as tkfont
        familias = set(tkfont.families())
        for nombre in ("Inter", "Segoe UI Variable Text", "Segoe UI"):
            if nombre in familias:
                FUENTE = nombre
                break
        for nombre in ("JetBrains Mono", "Cascadia Mono", "Consolas"):
            if nombre in familias:
                MONO = nombre
                break
    except Exception:
        pass


def _f(tam=12, peso="normal"):
    return (FUENTE, tam, peso) if peso != "normal" else (FUENTE, tam)


def _fm(tam=9, peso="bold"):
    return (MONO, tam, peso) if peso != "normal" else (MONO, tam)


def _estado_colores(clase_estado):
    """Devuelve (texto, fondo, borde) para un estado de diagnostico."""
    if clase_estado == "pill-ok":
        return VERDE_CLARO, "#0b2a22", "#14532d"
    if clase_estado == "pill-warn":
        return AMBAR_CLARO, "#2a1f0a", "#5a3d0d"
    if clase_estado == "pill-mal":
        return ROJO_CLARO, "#2c1114", "#7f1d1d"
    return TEXTO2, CARD_2, BORDE


def _estado_lindo(clase_estado):
    return {
        "pill-ok": "Sin hallazgos críticos",
        "pill-warn": "Funciona con observaciones",
        "pill-mal": "Requiere atención urgente",
    }.get(clase_estado, "Sin datos")


def _estado_corto(clase_estado):
    return {
        "pill-ok": "Sin hallazgos",
        "pill-warn": "Con observaciones",
        "pill-mal": "Atención urgente",
    }.get(clase_estado, "Sin datos")


def _kicker(master, texto, color=ACENTO_CLARO, tam=9):
    return ctk.CTkLabel(master, text=texto.upper(), font=_fm(tam), text_color=color, anchor="w")


def _btn_primario(master, texto, command, icono=None, height=40, font=None, **kwargs):
    return ctk.CTkButton(
        master,
        text=texto,
        command=command,
        height=height,
        corner_radius=12,
        border_width=1,
        border_color="#4f8df8",
        fg_color=ACENTO_FUERTE,
        hover_color=ACENTO_HOVER,
        text_color="#ffffff",
        font=font or _f(13, "bold"),
        image=_icono(icono, "#ffffff", 17) if icono else None,
        compound="left",
        **kwargs,
    )


def _btn_ghost(master, texto, command, icono=None, color=TEXTO, borde=BORDE, hover=CARD_2,
               height=34, font=None, icono_color=None, **kwargs):
    # CustomTkinter 6 rechaza border_color="transparent": el boton sin borde
    # se hace con border_width=0.
    sin_borde = borde in (None, "transparent")
    return ctk.CTkButton(
        master,
        text=texto,
        command=command,
        height=height,
        corner_radius=10,
        fg_color=GHOST,
        hover_color=hover,
        border_width=0 if sin_borde else 1,
        border_color=None if sin_borde else borde,
        text_color=color,
        font=font or _f(12),
        image=_icono(icono, icono_color or color, 15) if icono else None,
        compound="left",
        **kwargs,
    )


def _btn_nav(master, texto, command, icono=None, color="#cbd5e1", height=32, font=None):
    return ctk.CTkButton(
        master,
        text=texto,
        command=command,
        height=height,
        corner_radius=8,
        fg_color="transparent",
        hover_color=CARD_2,
        border_width=0,
        anchor="w",
        text_color=color,
        font=font or _f(12),
        image=_icono(icono, TEXTO2, 16) if icono else None,
        compound="left",
        border_spacing=8,
    )


def _entrada(master, placeholder="", height=38, show=None, **kwargs):
    return ctk.CTkEntry(
        master,
        height=height,
        corner_radius=10,
        fg_color=CAMPO,
        border_color=BORDE,
        border_width=1,
        text_color=TEXTO,
        placeholder_text_color=TEXTO3,
        font=_f(12),
        placeholder_text=placeholder,
        show=show or "",
        **kwargs,
    )


def _textbox(master, height=95):
    return ctk.CTkTextbox(
        master,
        height=height,
        corner_radius=10,
        fg_color=CAMPO,
        border_width=1,
        border_color=BORDE,
        text_color=TEXTO,
        font=_f(12),
    )


def _check(master, texto, variable, tam=12):
    return ctk.CTkCheckBox(
        master,
        text=texto,
        variable=variable,
        font=_f(tam),
        checkbox_width=18,
        checkbox_height=18,
        corner_radius=5,
        border_width=2,
        border_color=BORDE_FUERTE,
        fg_color=ACENTO,
        hover_color=ACENTO_HOVER,
        checkmark_color="#ffffff",
        text_color="#cbd5e1",
    )


def _vincular_clic(widget, command, hover=None):
    """Hace clickeable un frame (y sus hijos) con cursor de mano y hover opcional."""
    try:
        widget._fg_normal = widget.cget("fg_color")
    except Exception:
        widget._fg_normal = None

    def entrar(_e):
        if hover is not None:
            try:
                widget.configure(fg_color=hover)
            except Exception:
                pass

    def salir(_e):
        if hover is not None and getattr(widget, "_fg_normal", None):
            try:
                widget.configure(fg_color=widget._fg_normal)
            except Exception:
                pass

    def aplicar(w):
        try:
            w.configure(cursor="hand2")
        except Exception:
            pass
        w.bind("<Button-1>", lambda _e: command())
        if hover is not None:
            w.bind("<Enter>", entrar)
            w.bind("<Leave>", salir)
        for hijo in w.winfo_children():
            aplicar(hijo)

    aplicar(widget)


def _titulo_oscuro(ventana):
    """Pinta la barra de titulo nativa con el tema oscuro (silencioso si no se puede)."""
    try:
        import ctypes
        ventana.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(ventana.winfo_id())
        hwnd = hwnd or ventana.winfo_id()
        dwm = ctypes.windll.dwmapi
        valor = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(valor), ctypes.sizeof(valor))
        color = ctypes.c_int(0x001B100A)  # #0a101b en COLORREF (BGR)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(color), ctypes.sizeof(color))
        texto = ctypes.c_int(0x00FCFAF8)  # #f8fafc
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(texto), ctypes.sizeof(texto))
        borde = ctypes.c_int(0x0033291E)  # #1e293b
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(borde), ctypes.sizeof(borde))
    except Exception:
        pass


def centrar_dialogo(dialogo, master, ancho=420, alto=360):
    dialogo.update_idletasks()
    mx = master.winfo_rootx()
    my = master.winfo_rooty()
    mw = master.winfo_width()
    mh = master.winfo_height()
    x = max(10, mx + (mw - ancho) // 2)
    y = max(10, my + (mh - alto) // 2)
    dialogo.geometry(f"{ancho}x{alto}+{x}+{y}")


class DialogoServicio(ctk.CTkToplevel):
    def __init__(self, master, al_crear):
        super().__init__(master)
        self.al_crear = al_crear
        self.title("Nuevo servicio")
        self.resizable(False, False)
        self.transient(master)
        self.configure(fg_color=FONDO)
        centrar_dialogo(self, master, 440, 412)
        self.grab_set()
        self.after(40, lambda: _titulo_oscuro(self))

        cfg = nucleo.leer_config()

        _kicker(self, "Nuevo servicio").pack(pady=(26, 4))
        ctk.CTkLabel(self, text="Crear servicio", font=_f(21, "bold"), text_color=TEXTO).pack()
        ctk.CTkLabel(
            self,
            text="Los escaneos de este equipo quedan agrupados bajo un ID único,\njunto a los demás servicios del historial.",
            font=_f(11),
            text_color=TEXTO2,
            justify="center",
        ).pack(pady=(6, 0))

        cont = ctk.CTkFrame(self, fg_color="transparent")
        cont.pack(fill="both", expand=True, padx=34, pady=14)

        ctk.CTkLabel(cont, text="Cliente", font=_f(11, "bold"), text_color="#cbd5e1", anchor="w").pack(fill="x", pady=(4, 5))
        self.ent_cliente = _entrada(cont, "Nombre del cliente")
        self.ent_cliente.pack(fill="x")
        self.ent_cliente.focus()

        ctk.CTkLabel(cont, text="Técnico asignado (opcional)", font=_f(11, "bold"), text_color="#cbd5e1", anchor="w").pack(
            fill="x", pady=(12, 5)
        )
        self.ent_tecnico = _entrada(cont, "Tu nombre")
        if cfg.get("ultimo_tecnico"):
            self.ent_tecnico.insert(0, cfg["ultimo_tecnico"])
        self.ent_tecnico.pack(fill="x")

        self.lbl_error = ctk.CTkLabel(cont, text="", font=_f(11), text_color=ROJO_CLARO)
        self.lbl_error.pack(pady=(8, 0))

        _btn_primario(self, "Crear servicio", self._crear, icono="check", height=42).pack(
            fill="x", padx=34, pady=(0, 22)
        )
        self.bind("<Return>", lambda e: self._crear())

    def _crear(self):
        cliente = self.ent_cliente.get().strip()
        if not cliente:
            self.lbl_error.configure(text="El nombre del cliente es obligatorio.")
            return
        try:
            sid = nucleo.crear_servicio(cliente, self.ent_tecnico.get())
        except Exception as e:
            self.lbl_error.configure(text=str(e))
            return
        self.grab_release()
        self.destroy()
        self.al_crear(sid)


class DialogoRecomendaciones(ctk.CTkToplevel):
    def __init__(self, master, sid, num, datos, al_guardar=None):
        super().__init__(master)
        self.sid = sid
        self.num = num
        self.datos = datos
        self.al_guardar = al_guardar
        self.title(f"Recomendaciones del escaneo #{num:03d}")
        self.resizable(True, True)
        self.minsize(560, 460)
        self.transient(master)
        self.configure(fg_color=FONDO)
        alto = min(780, max(520, self.winfo_screenheight() - 120))
        centrar_dialogo(self, master, 660, alto)
        self.grab_set()
        self.after(40, lambda: _titulo_oscuro(self))

        botones = ctk.CTkFrame(self, fg_color="transparent")
        botones.pack(side="bottom", fill="x", padx=24, pady=(10, 18))

        contenedor = ctk.CTkScrollableFrame(
            self, fg_color=FONDO, corner_radius=0,
            scrollbar_button_color="#22304a", scrollbar_button_hover_color=BORDE_FUERTE,
        )
        contenedor.pack(fill="both", expand=True)

        cab = ctk.CTkFrame(contenedor, fg_color="transparent")
        cab.pack(fill="x", padx=24, pady=(22, 0))
        _kicker(cab, "Modo técnico").pack(anchor="w")
        ctk.CTkLabel(
            cab, text="Recomendaciones del técnico", font=_f(19, "bold"), text_color=TEXTO, anchor="w"
        ).pack(anchor="w", pady=(2, 0))
        ctk.CTkLabel(
            cab,
            text=f"Escaneo #{num:03d} · {nucleo.nombre_escaneo(datos, num)}",
            font=_fm(9, "normal"), text_color=TEXTO3, anchor="w",
        ).pack(anchor="w", pady=(4, 0))

        actuales = set(nucleo.recomendaciones_manuales(datos))

        automaticas = nucleo.recomendaciones_comerciales(datos)
        if automaticas:
            ctk.CTkLabel(
                contenedor, text="Diagnóstico automático (siempre se incluye en el informe)",
                font=_f(12, "bold"), text_color="#cbd5e1", anchor="w",
            ).pack(fill="x", padx=24, pady=(18, 6))
            marco_auto = ctk.CTkFrame(contenedor, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDE)
            marco_auto.pack(fill="x", padx=24)
            for sev, texto in automaticas:
                color = {"problema": ROJO_CLARO, "atencion": AMBAR_CLARO, "ok": VERDE_CLARO, "info": GRIS}.get(sev, GRIS)
                fila = ctk.CTkFrame(marco_auto, fg_color="transparent")
                fila.pack(fill="x", padx=12, pady=4)
                ctk.CTkLabel(fila, text="●", font=_f(8), text_color=color).pack(side="left", anchor="n", padx=(0, 6), pady=(3, 0))
                ctk.CTkLabel(
                    fila, text=texto, font=_f(11), text_color="#cbd5e1",
                    anchor="w", justify="left", wraplength=530,
                ).pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            contenedor, text="Sugerencias rápidas (marcá las que quieras agregar)",
            font=_f(12, "bold"), text_color="#cbd5e1", anchor="w",
        ).pack(fill="x", padx=24, pady=(16, 6))
        panel = ctk.CTkFrame(contenedor, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDE)
        panel.pack(fill="x", padx=24)
        self.vars = {}
        for texto in nucleo.RECOMENDACIONES_SUGERIDAS:
            var = BooleanVar(value=texto in actuales)
            self.vars[texto] = var
            _check(panel, texto, var).pack(anchor="w", padx=14, pady=6)

        ctk.CTkLabel(
            contenedor, text="Otras recomendaciones (una por línea)",
            font=_f(12, "bold"), text_color="#cbd5e1", anchor="w",
        ).pack(fill="x", padx=24, pady=(16, 6))
        self.txt = _textbox(contenedor, height=100)
        self.txt.pack(fill="x", padx=24)
        libres = [t for t in actuales if t not in nucleo.RECOMENDACIONES_SUGERIDAS]
        if libres:
            self.txt.insert("1.0", "\n".join(libres))

        ctk.CTkLabel(
            contenedor,
            text="Estas recomendaciones se copian automáticamente al próximo escaneo del servicio.",
            font=_f(10), text_color=TEXTO3, anchor="w", justify="left", wraplength=560,
        ).pack(fill="x", padx=24, pady=(8, 4))

        _btn_ghost(botones, "Cancelar", self._cerrar, height=38, font=_f(12, "bold")).pack(
            side="left", expand=True, fill="x", padx=(0, 6)
        )
        _btn_primario(botones, "Guardar recomendaciones", self._guardar, icono="check", height=38).pack(
            side="left", expand=True, fill="x", padx=(6, 0)
        )

    def _cerrar(self):
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()

    def _guardar(self):
        textos = [texto for texto, var in self.vars.items() if var.get()]
        for linea in self.txt.get("1.0", "end").splitlines():
            linea = linea.strip()
            if linea and linea not in textos:
                textos.append(linea)
        try:
            datos = nucleo.guardar_recomendaciones_escaneo(self.sid, self.num, textos)
        except Exception as e:
            messagebox.showerror("Error", str(e))
            return
        self.datos["Recomendaciones_Tecnico"] = datos.get("Recomendaciones_Tecnico", [])
        self._cerrar()
        if self.al_guardar:
            self.al_guardar()


class DialogoModoTecnico(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Modo técnico")
        self.resizable(False, False)
        self.transient(master)
        self.configure(fg_color=FONDO)
        centrar_dialogo(self, master, 560, 650)
        self.grab_set()
        self.after(40, lambda: _titulo_oscuro(self))

        cab = ctk.CTkFrame(self, fg_color="transparent")
        cab.pack(fill="x", padx=34, pady=(22, 0))
        _kicker(cab, "Modo técnico").pack(anchor="w")
        ctk.CTkLabel(cab, text="Tu cuenta de técnico", font=_f(21, "bold"), text_color=TEXTO, anchor="w").pack(
            anchor="w", pady=(2, 0)
        )
        ctk.CTkLabel(
            cab,
            text=(
                "Con tu cuenta generás PDFs con tu logo y WhatsApp.\n"
                + (
                    "Pagá la licencia y tu cuenta se activa sola."
                    if nucleo.pago_automatico()
                    else "Pagá la licencia y el creador activa tu cuenta."
                )
            ),
            font=_f(11),
            text_color=TEXTO2,
            justify="left",
            anchor="w",
        ).pack(anchor="w", pady=(6, 0))

        sep = ctk.CTkFrame(self, height=1, fg_color=BORDE)
        sep.pack(fill="x", padx=34, pady=(14, 0))

        self.cuerpo = ctk.CTkFrame(self, fg_color="transparent")
        self.cuerpo.pack(fill="both", expand=True, padx=34, pady=(6, 12))
        self._poll_activo = False
        self._poll_intentos = 0
        self._poll_cola = None
        self._poll_job = None
        self._vence_antes = None
        self._vista_licencia()

    def _renovar(self):
        self._detener_poll()
        for w in self.cuerpo.winfo_children():
            w.destroy()
        self._vista_licencia()

    def _vista_licencia(self):
        lic = nucleo.tecnico_licenciado()
        self.lic = lic
        estado = nucleo._estado_cuenta()
        if lic:
            self._vista_activa(lic)
        elif estado["email"]:
            self._vista_sin_suscripcion(estado)
        else:
            self._vista_login()

    def _vista_activa(self, lic):
        self._logo = lic["logo"]
        estado_lbl, _, _ = _estado_colores("pill-ok")
        tarjeta = ctk.CTkFrame(self.cuerpo, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDE)
        tarjeta.pack(fill="x", pady=(6, 10))
        fila_estado = ctk.CTkFrame(tarjeta, fg_color="transparent")
        fila_estado.pack(fill="x", padx=14, pady=(12, 2))
        ctk.CTkLabel(fila_estado, text="●", font=_f(9), text_color=VERDE_CLARO).pack(side="left", padx=(0, 6))
        ctk.CTkLabel(
            fila_estado,
            text=f"Licencia activa para {lic['nombre']}",
            font=_f(13, "bold"),
            text_color=VERDE_CLARO,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            tarjeta,
            text="Suscripción vigente — vence el " + (lic.get("vence") or "sin caducidad"),
            font=_f(11),
            text_color=TEXTO2,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkLabel(self.cuerpo, text="Logo (PNG, JPG, BMP, WebP o ICO)", font=_f(11, "bold"), text_color="#cbd5e1", anchor="w").pack(fill="x", pady=(4, 4))
        fila = ctk.CTkFrame(self.cuerpo, fg_color=CAMPO, corner_radius=10, border_width=1, border_color=BORDE)
        fila.pack(fill="x")
        self.lbl_logo = ctk.CTkLabel(
            fila,
            text=os.path.basename(lic["logo"]) if lic["logo"] else "Sin logo",
            font=_f(11),
            text_color=TEXTO2,
            anchor="w",
        )
        self.lbl_logo.pack(side="left", fill="x", expand=True, padx=(12, 6), pady=6)
        _btn_ghost(fila, "Elegir...", self._elegir_logo, icono="folder", width=96, height=30, font=_f(11)).pack(
            side="right", padx=(0, 6), pady=5
        )

        ctk.CTkLabel(self.cuerpo, text="WhatsApp (ej: 11 5555 4444)", font=_f(11, "bold"), text_color="#cbd5e1", anchor="w").pack(fill="x", pady=(10, 4))
        self.ent_wa = _entrada(self.cuerpo, "11 5555 4444", height=36)
        self.ent_wa.insert(0, lic["whatsapp"])
        self.ent_wa.pack(fill="x")

        self.lbl_error = ctk.CTkLabel(self.cuerpo, text="", font=_f(11), text_color=ROJO_CLARO, justify="left", wraplength=460)
        self.lbl_error.pack(pady=(6, 0))

        botones = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        botones.pack(fill="x", pady=(10, 8))
        ctk.CTkButton(
            botones, text="Guardar", height=38, corner_radius=10, fg_color=VERDE, hover_color=VERDE_OSCURO,
            text_color="#ffffff", font=_f(12, "bold"), image=_icono("check", "#ffffff", 16), compound="left",
            command=self._guardar,
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))
        _btn_ghost(
            botones, "Cerrar sesión", self._cerrar, icono="close", color="#fca5a5", borde="#4c1d1d",
            hover="#2a1215", height=38, font=_f(12, "bold"),
        ).pack(side="left", expand=True, fill="x", padx=(6, 0))
        _btn_ghost(self.cuerpo, "Renovar suscripción (pagar)", self._pagar, icono="refresh",
                   color=ACENTO_CLARO, height=32, font=_f(11)).pack(fill="x", pady=(0, 5))
        _btn_ghost(self.cuerpo, "Renovar escaneando un QR (celular)", self._pagar_qr, icono="qr",
                   color=VERDE_CLARO, height=32, font=_f(11)).pack(fill="x", pady=(0, 5))
        _btn_ghost(self.cuerpo, "Ya pagué, verificar", self._verificar_pago, icono="shield",
                   color=VERDE_CLARO, height=32, font=_f(11)).pack(fill="x", pady=(0, 4))

    def _vista_login(self):
        ctk.CTkLabel(self.cuerpo, text="Ingresá con tu cuenta de técnico", font=_f(14, "bold"), text_color=TEXTO, anchor="w").pack(fill="x", pady=(6, 2))
        ctk.CTkLabel(
            self.cuerpo,
            text="También podés crear una cuenta nueva si todavía no tenés una.",
            font=_f(11), text_color=TEXTO3, anchor="w",
        ).pack(fill="x", pady=(0, 4))

        ctk.CTkLabel(self.cuerpo, text="Email", font=_f(11, "bold"), text_color="#cbd5e1", anchor="w").pack(fill="x", pady=(8, 4))
        self.ent_email = _entrada(self.cuerpo, "tecnico@email.com", height=36)
        self.ent_email.pack(fill="x")

        ctk.CTkLabel(self.cuerpo, text="Contraseña", font=_f(11, "bold"), text_color="#cbd5e1", anchor="w").pack(fill="x", pady=(10, 4))
        self.ent_pass = _entrada(self.cuerpo, "mínimo 6 caracteres", height=36, show="*")
        self.ent_pass.pack(fill="x")

        ctk.CTkLabel(self.cuerpo, text="Nombre del técnico (solo si creás cuenta)", font=_f(11, "bold"), text_color="#cbd5e1", anchor="w").pack(fill="x", pady=(10, 4))
        self.ent_nombre = _entrada(self.cuerpo, "Ej: Juan Pérez", height=36)
        self.ent_nombre.pack(fill="x")
        self.ent_nombre.bind("<FocusIn>", lambda e: self.ent_nombre.get())

        self.lbl_error = ctk.CTkLabel(self.cuerpo, text="", font=_f(11), text_color=ROJO_CLARO, justify="left", wraplength=460)
        self.lbl_error.pack(pady=(8, 0))

        fila = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        fila.pack(fill="x", pady=(12, 4))
        _btn_primario(fila, "Ingresar", self._ingresar, icono="arrow", height=38, font=_f(12, "bold")).pack(
            side="left", expand=True, fill="x", padx=(0, 6)
        )
        _btn_ghost(fila, "Crear cuenta", self._registrar, icono="user", height=38, font=_f(12, "bold")).pack(
            side="left", expand=True, fill="x", padx=(6, 0)
        )
        _btn_ghost(self.cuerpo, "Reenviar email de verificación", self._reenviar, color=TEXTO2, borde="transparent",
                   hover=CARD, height=30, font=_f(11)).pack(fill="x", pady=(6, 0))
        _btn_ghost(self.cuerpo, "Olvidé mi contraseña", self._recuperar, color=TEXTO2, borde="transparent",
                   hover=CARD, height=30, font=_f(11)).pack(fill="x", pady=(2, 0))
        self.bind("<Return>", lambda e: self._ingresar())

    def _vista_sin_suscripcion(self, estado):
        self.estado = estado
        vencido = nucleo.tecnico_vencido()
        ctk.CTkLabel(
            self.cuerpo,
            text=f"Hola, {estado['nombre'] or estado['email']}",
            font=_f(15, "bold"),
            text_color=TEXTO,
            anchor="w",
        ).pack(fill="x", pady=(6, 4))

        auto = nucleo.pago_automatico()
        inactiva = nucleo.cuenta_inactiva(estado.get("estado"))
        if inactiva:
            msj = "Tu cuenta está inactiva. Pagá la licencia o contactá al creador para reactivarla."
        elif vencido:
            msj = f"Tu licencia venció el {vencido['vence']}. Podés renovarla pagando de nuevo."
        else:
            msj = "Tu cuenta está registrada, pero todavía no tiene una licencia activa."
        alerta = vencido or inactiva
        banner = ctk.CTkFrame(
            self.cuerpo, fg_color="#2a1f0a" if alerta else CARD, corner_radius=10,
            border_width=1, border_color="#5a3d0d" if alerta else BORDE,
        )
        banner.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(
            banner, text=msj, font=_f(11),
            text_color=AMBAR_CLARO if alerta else TEXTO2, justify="left", wraplength=440, anchor="w",
        ).pack(fill="x", padx=12, pady=10)

        ctk.CTkLabel(
            self.cuerpo, text=f"Licencia anual: {firebase_config.PRECIO_TEXTO}",
            font=_f(17, "bold"), text_color=ACENTO_CLARO, anchor="w",
        ).pack(fill="x", pady=(2, 2))
        if auto:
            pasos = (
                "1) Pagá con el botón de abajo.\n"
                "2) Cuando Mercado Pago confirme el pago, tu cuenta se activa sola.\n"
                "3) No hace falta enviar tu email: la app detecta el pago automáticamente."
            )
        else:
            pasos = (
                "1) Pagá con el botón de abajo.\n"
                "2) Enviá tu email de cuenta al creador:\n"
                f"{firebase_config.CONTACTO_EMAIL}\n"
                "3) Cuando te confirme, presioná «Ya pagué, verificar»."
            )
        ctk.CTkLabel(
            self.cuerpo,
            text=pasos,
            font=_f(11), text_color=TEXTO2, justify="left", wraplength=440, anchor="w",
        ).pack(fill="x", pady=(2, 6))
        ctk.CTkLabel(
            self.cuerpo, text=estado["email"], font=_f(12, "bold"),
            text_color=TEXTO, anchor="w",
        ).pack(fill="x")
        if not auto:
            _btn_ghost(
                self.cuerpo, "Copiar mi email", self._copiar_email, icono="copy", color=TEXTO2,
                borde="transparent", hover=CARD, height=28, font=_f(11),
            ).pack(fill="x", pady=(2, 4))
        _btn_primario(
            self.cuerpo, "Pagar licencia (Mercado Pago)", self._pagar, icono="arrow", height=42,
            font=_f(13, "bold"),
        ).pack(fill="x", pady=(4, 6))
        _btn_ghost(
            self.cuerpo, "Pagar escaneando un QR (celular)", self._pagar_qr, icono="qr",
            color=VERDE_CLARO, borde="#14532d", hover="#0b2a22", height=36, font=_f(12, "bold"),
        ).pack(fill="x", pady=(0, 6))
        if auto:
            ctk.CTkLabel(
                self.cuerpo,
                text="● Buscando el pago automáticamente...",
                font=_f(10), text_color=TEXTO3,
            ).pack(fill="x", pady=(0, 2))

        self.lbl_error = ctk.CTkLabel(self.cuerpo, text="", font=_f(11), text_color=ROJO_CLARO, justify="left", wraplength=440)
        self.lbl_error.pack(pady=(6, 0))

        botones_fin = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        botones_fin.pack(fill="x", pady=(0, 4))
        _btn_ghost(
            botones_fin, ("Verificar ahora" if auto else "Ya pagué, verificar"), self._verificar_pago,
            icono="refresh", height=34, font=_f(11, "bold"),
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))
        _btn_ghost(
            botones_fin, "Cerrar sesión", self._cerrar, icono="close", color="#fca5a5",
            borde="#4c1d1d", hover="#2a1215", height=34, font=_f(11, "bold"),
        ).pack(side="left", expand=True, fill="x", padx=(6, 0))
        self.bind("<Return>", lambda e: self._verificar_pago())
        if auto:
            self.after(1500, self._iniciar_poll)

    def _copiar_email(self):
        email = nucleo._estado_cuenta().get("email", "")
        if not email:
            return
        self.clipboard_clear()
        self.clipboard_append(email)
        self.update()
        self.lbl_error.configure(
            text="Email copiado. Envialo al creador para que active tu licencia.",
            text_color=VERDE,
        )

    def _elegir_logo(self):
        ruta = filedialog.askopenfilename(
            title="Logo del técnico",
            filetypes=[("Imagen", "*.png *.jpg *.jpeg *.bmp *.webp *.gif *.ico"), ("Todos", "*.*")],
        )
        if ruta:
            self._logo = ruta
            self.lbl_logo.configure(text=os.path.basename(ruta))

    def _ingresar(self):
        email = self.ent_email.get().strip()
        passw = self.ent_pass.get()
        self.lbl_error.configure(text="Verificando...", text_color=TEXTO2)
        self.update_idletasks()
        try:
            perfil = nucleo.iniciar_cuenta(email, passw)
        except Exception as e:
            self.lbl_error.configure(text=str(e), text_color=ROJO)
            return
        self.lbl_error.configure(text="", text_color=VERDE)
        self._renovar()
        self.master._actualizar_titulo()
        if perfil.get("vence"):
            self.lbl_error.configure(text="Sesión iniciada. Tu suscripción está activa.")
        else:
            self.lbl_error.configure(text="Sesión iniciada. Pagá la licencia para activar el modo técnico.")

    def _registrar(self):
        email = self.ent_email.get().strip()
        passw = self.ent_pass.get()
        nombre = self.ent_nombre.get().strip()
        self.lbl_error.configure(text="Creando cuenta...", text_color=TEXTO2)
        self.update_idletasks()
        try:
            perfil = nucleo.registrar_cuenta(email, passw, nombre)
        except Exception as e:
            self.lbl_error.configure(text=str(e), text_color=ROJO)
            return
        if perfil:
            self._renovar()
            self.master._actualizar_titulo()
            self.lbl_error.configure(
                text="Cuenta creada. Pagá la licencia para desbloquear el modo técnico.",
                text_color=VERDE,
            )
        else:
            self.lbl_error.configure(text="", text_color=VERDE)
            self.lbl_error.configure(
                text="Cuenta creada. Te enviamos un email para verificar la cuenta. Confirmala y después presioná Ingresar.",
                text_color=VERDE,
            )

    def _reenviar(self):
        email = self.ent_email.get().strip()
        try:
            nucleo.reenviar_verificacion(email, self.ent_pass.get())
        except Exception as e:
            self.lbl_error.configure(text=str(e), text_color=ROJO)
            return
        self.lbl_error.configure(
            text="Email de verificación enviado. Revisá tu casilla (y el spam).", text_color=VERDE
        )

    def _recuperar(self):
        email = self.ent_email.get().strip()
        try:
            nucleo.recuperar_cuenta(email)
        except Exception as e:
            self.lbl_error.configure(text=str(e), text_color=ROJO)
            return
        self.lbl_error.configure(
            text="Te enviamos un email para restablecer la contraseña. Revisá tu casilla y el spam.",
            text_color=VERDE,
        )

    def _pagar(self):
        self.lbl_error.configure(text="Preparando el pago...", text_color=TEXTO2)
        self.update_idletasks()
        try:
            url = nucleo.url_pago()
        except Exception as e:
            self.lbl_error.configure(text=str(e), text_color=ROJO)
            return
        import webbrowser

        # Se guarda el vencimiento actual para poder detectar una renovacion
        # (la cuenta ya estaba activa y el pago extiende la fecha).
        self._vence_antes = nucleo._estado_cuenta().get("vence")
        webbrowser.open(url)
        if nucleo.pago_automatico():
            self.lbl_error.configure(
                text=(
                    "Se abrió Mercado Pago. Cuando el pago se acredite, esta "
                    "ventana se activa sola en unos segundos."
                ),
                text_color=VERDE,
            )
            self.after(1200, self._iniciar_poll)
        else:
            email = nucleo._estado_cuenta().get("email", "")
            self.lbl_error.configure(
                text=(
                    "Se abrió Mercado Pago. Después de pagar, enviá tu email "
                    f"({email}) a {firebase_config.CONTACTO_EMAIL} y presioná "
                    "«Ya pagué, verificar»."
                ),
                text_color=VERDE,
            )

    def _pagar_qr(self):
        self.lbl_error.configure(text="Preparando el QR de pago...", text_color=TEXTO2)
        self.update_idletasks()
        try:
            url, precio = nucleo.url_pago_qr()
        except Exception as e:
            self.lbl_error.configure(text=str(e), text_color=ROJO)
            return

        try:
            import qrcode

            qr = qrcode.make(url, box_size=6 if len(url) <= 120 else 5, border=2)
            # qrcode 8.x devuelve un PilImage (envoltorio), no un PIL.Image:
            # hay que sacar la imagen real para que CTkImage la acepte.
            imagen = qr.get_image() if hasattr(qr, "get_image") else qr
            if hasattr(imagen, "convert"):
                imagen = imagen.convert("RGB")
            foto = ctk.CTkImage(light_image=imagen, dark_image=imagen, size=imagen.size)
        except Exception as e:
            self.lbl_error.configure(
                text=(
                    "No se pudo dibujar el QR: "
                    f"{type(e).__name__}: {e}"
                ),
                text_color=ROJO,
            )
            return

        # Se guarda el vencimiento anterior para detectar una renovacion.
        self._vence_antes = nucleo._estado_cuenta().get("vence")
        auto = nucleo.pago_automatico()

        dlg = ctk.CTkToplevel(self)
        dlg.title("Pagar con QR")
        dlg.configure(fg_color=FONDO)
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()
        centrar_dialogo(dlg, self, 440, 660)
        dlg.after(40, lambda: _titulo_oscuro(dlg))

        _kicker(dlg, "Mercado Pago").pack(pady=(22, 4))
        ctk.CTkLabel(
            dlg, text="Pagá escaneando el QR",
            font=_f(19, "bold"), text_color=TEXTO,
        ).pack()
        ctk.CTkLabel(
            dlg,
            text="Escaneá este código con la cámara del celular\no desde la app de Mercado Pago.",
            font=_f(11), text_color=TEXTO2, justify="center",
        ).pack(pady=(4, 0))

        marco_qr = ctk.CTkFrame(dlg, fg_color="#ffffff", corner_radius=16)
        marco_qr.pack(pady=14)
        lbl_qr = ctk.CTkLabel(marco_qr, image=foto, text="")
        lbl_qr._imagen = foto
        lbl_qr.pack(padx=12, pady=12)

        monto = ""
        try:
            if precio is not None and float(precio) > 0:
                monto = "$" + f"{float(precio):,.0f}".replace(",", ".")
        except (TypeError, ValueError):
            monto = ""
        ctk.CTkLabel(
            dlg,
            text=(f"Licencia anual: {monto}" if monto else f"Licencia anual: {firebase_config.PRECIO_TEXTO}"),
            font=_f(15, "bold"), text_color=ACENTO_CLARO,
        ).pack()

        if auto:
            nota = "Cuando el pago se acredite, la app se activa sola."
        else:
            nota = (
                "Después de pagar, enviá tu email a "
                f"{firebase_config.CONTACTO_EMAIL} y presioná «Ya pagué, verificar»."
            )
        ctk.CTkLabel(
            dlg, text=nota, font=_f(10), text_color=TEXTO3,
            wraplength=340, justify="center",
        ).pack(pady=(4, 2))

        ctk.CTkButton(
            dlg, text="Ya pagué, verificar", height=40, corner_radius=10,
            font=_f(13, "bold"), fg_color=VERDE, hover_color=VERDE_OSCURO, text_color="#ffffff",
            image=_icono("check", "#ffffff", 16), compound="left",
            command=lambda: (dlg.destroy(), self._verificar_pago()),
        ).pack(fill="x", padx=40, pady=(12, 6))

        def copiar_link():
            dlg.clipboard_clear()
            dlg.clipboard_append(url)
            dlg.update()
            self.lbl_error.configure(
                text="Link copiado. Podés pasarlo al celular por WhatsApp.",
                text_color=VERDE,
            )

        fila_botones = ctk.CTkFrame(dlg, fg_color="transparent")
        fila_botones.pack(fill="x", padx=40, pady=(0, 4))
        _btn_ghost(fila_botones, "Copiar link", copiar_link, icono="copy", height=34, font=_f(11)).pack(
            side="left", expand=True, fill="x", padx=(0, 4)
        )
        _btn_ghost(fila_botones, "Abrir en esta PC", lambda: webbrowser.open(url), icono="arrow", height=34, font=_f(11)).pack(
            side="left", expand=True, fill="x", padx=(4, 0)
        )
        _btn_ghost(dlg, "Cerrar", dlg.destroy, color=TEXTO2, borde="transparent", hover=CARD,
                   height=30, font=_f(11)).pack(fill="x", padx=40, pady=(0, 14))

        self.lbl_error.configure(text="QR listo. Escanealo con la camara del celular.", text_color=VERDE)
        if auto:
            self.after(1200, self._iniciar_poll)

    def _verificar_pago(self):
        self.lbl_error.configure(text="Verificando el pago...", text_color=TEXTO2)
        self.update_idletasks()
        try:
            nucleo.estado_pago()
        except Exception as e:
            self.lbl_error.configure(text=str(e), text_color=ROJO)
            return
        if nucleo.tecnico_licenciado():
            self._renovar()
            self.master._actualizar_titulo()
            vence = nucleo._estado_cuenta().get("vence")
            texto = "Licencia activa" + (f" hasta {vence}" if vence else "") + ". Modo técnico habilitado."
            self.lbl_error.configure(text=texto, text_color=VERDE)
        elif nucleo.pago_automatico():
            self.lbl_error.configure(
                text=(
                    "Todavía no vemos el pago. Esperá unos segundos: la app lo "
                    "detecta sola y activa el modo técnico."
                ),
                text_color=TEXTO2,
            )
        else:
            self.lbl_error.configure(
                text=(
                    "Todavía no está activada. Enviá tu email al creador y volvé a "
                    "intentar cuando te confirme la activación."
                ),
                text_color=TEXTO2,
            )

    def _vivo(self):
        try:
            return bool(self.winfo_exists())
        except Exception:
            return False

    def _iniciar_poll(self):
        """Empieza a consultar el estado del pago sin bloquear la interfaz."""
        if not self._vivo() or not nucleo.pago_automatico():
            return
        # Si ya esta licenciada solo se hace polling cuando se inicio una
        # renovacion (hay un vencimiento anterior guardado).
        if nucleo.tecnico_licenciado() and getattr(self, "_vence_antes", None) is None:
            return
        if getattr(self, "_poll_activo", False):
            return
        self._poll_activo = True
        self._poll_intentos = 0
        self._poll_cola = queue.Queue()
        self._poll_trabajar()

    def _detener_poll(self):
        self._poll_activo = False
        if getattr(self, "_poll_job", None):
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None

    def _poll_trabajar(self):
        if not self._poll_activo or not self._vivo():
            return

        def tarea():
            try:
                nucleo.estado_pago()
                self._poll_cola.put(("ok", None))
            except Exception as e:
                self._poll_cola.put(("error", str(e)))

        threading.Thread(target=tarea, daemon=True).start()
        self._poll_job = self.after(400, self._poll_revisar)

    def _poll_revisar(self):
        if not self._poll_activo or not self._vivo():
            return
        try:
            _estado, error = self._poll_cola.get_nowait()
        except queue.Empty:
            self._poll_job = self.after(400, self._poll_revisar)
            return
        if error:
            self._poll_intentos += 1
            if self._poll_intentos < 5:
                self._poll_job = self.after(8000, self._poll_trabajar)
                return
            self._detener_poll()
            self.lbl_error.configure(text=error, text_color=ROJO)
            return
        self._poll_intentos += 1
        lic = nucleo.tecnico_licenciado()
        antes = getattr(self, "_vence_antes", None)
        vence_ahora = nucleo._estado_cuenta().get("vence")
        renovada = bool(lic and antes is not None and vence_ahora is not None and vence_ahora > antes)
        if lic and (antes is None or renovada):
            self._detener_poll()
            self._vence_antes = None
            self._renovar()
            self.master._actualizar_titulo()
            if renovada:
                texto = f"Pago acreditado. Licencia renovada hasta {vence_ahora}."
            else:
                texto = "Pago acreditado. Modo técnico habilitado automáticamente."
            self.lbl_error.configure(text=texto, text_color=VERDE)
            return
        if self._poll_intentos >= 75:
            self._detener_poll()
            self.lbl_error.configure(
                text=(
                    "Todavía no vemos el pago. Si ya pagaste, esperá un minuto y "
                    "presioná «Verificar ahora»."
                ),
                text_color=TEXTO2,
            )
            return
        self._poll_job = self.after(8000, self._poll_trabajar)

    def _cerrar(self):
        nucleo.cerrar_cuenta()
        self.master._actualizar_titulo()
        self._renovar()

    def _guardar(self):
        wa = self.ent_wa.get().strip()
        logo = getattr(self, "_logo", "")
        if not nucleo.tecnico_licenciado():
            self.lbl_error.configure(text="La cuenta ya no es válida.")
            return
        try:
            nucleo.guardar_tecnico(logo=logo or "", whatsapp=wa)
        except Exception as e:
            self.lbl_error.configure(text=str(e), text_color=ROJO)
            return
        self.lbl_error.configure(text="", text_color=VERDE)
        self.lbl_error.configure(text="Marca guardada. Los próximos PDFs la incluyen.", text_color=VERDE)
        self.master._actualizar_titulo()


class SelectorLista(ctk.CTkToplevel):
    def __init__(self, master, titulo, opciones, activo=None, vacio="", crear_cmd=None,
                 eliminar_cmd=None, obtener_opciones=None, activo_cmd=None):
        super().__init__(master)
        self.al_elegir = None
        self.eliminar_cmd = eliminar_cmd
        self.obtener_opciones = obtener_opciones
        self.activo_cmd = activo_cmd
        self.opciones = opciones
        self.activo = activo
        self.vacio = vacio
        self.crear_cmd = crear_cmd
        self.title(titulo)
        self.resizable(False, False)
        self.transient(master)
        self.configure(fg_color=FONDO)
        alto = min(520, max(250, 128 + len(opciones) * 46 + (48 if crear_cmd else 0)))
        ancho = 440
        centrar_dialogo(self, master, ancho, alto)

        cab = ctk.CTkFrame(self, fg_color="transparent")
        cab.pack(fill="x", padx=20, pady=(18, 8))
        _kicker(cab, "Servicios").pack(anchor="w")
        ctk.CTkLabel(cab, text=titulo, font=_f(17, "bold"), text_color=TEXTO).pack(anchor="w", pady=(2, 0))

        self.cuerpo = ctk.CTkFrame(self, fg_color="transparent")
        self.cuerpo.pack(fill="both", expand=True, padx=16)
        self._poblar()

        if crear_cmd:
            _btn_ghost(
                self, "Nuevo servicio", lambda: self._crear(crear_cmd), icono="pulse", height=36,
                font=_f(12, "bold"),
            ).pack(fill="x", padx=16, pady=(10, 4))

        _btn_ghost(
            self, "Cerrar", self.destroy, color=TEXTO2, borde="transparent", hover=CARD,
            width=110, height=32, font=_f(11),
        ).pack(pady=(4, 14))

        self.lift()
        self.focus()
        self.after(150, self.grab_set)
        self.after(40, lambda: _titulo_oscuro(self))

    def _poblar(self):
        for w in self.cuerpo.winfo_children():
            w.destroy()
        if not self.opciones:
            ctk.CTkLabel(
                self.cuerpo, text=self.vacio, font=_f(12), text_color=TEXTO3, justify="left", wraplength=360, anchor="w"
            ).pack(anchor="w", padx=6, pady=(2, 8))
        for texto, valor in self.opciones:
            es_activo = valor == self.activo
            if self.eliminar_cmd:
                fila = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
                fila.grid_columnconfigure(0, weight=1)
                fila.pack(fill="x", pady=4)
                btn = ctk.CTkButton(
                    fila,
                    text=("\u2713  " if es_activo else "") + texto,
                    anchor="w",
                    height=40,
                    corner_radius=10,
                    font=_f(12, "bold" if es_activo else "normal"),
                    fg_color="#1d3a6e" if es_activo else CARD,
                    hover_color="#254a86" if es_activo else CARD_2,
                    border_width=1,
                    border_color=ACENTO if es_activo else BORDE,
                    text_color="#ffffff" if es_activo else TEXTO,
                    command=lambda v=valor: self._elegir(v),
                )
                btn.grid(row=0, column=0, sticky="ew")
                _btn_ghost(
                    fila, "", lambda v=valor: self._eliminar(v), icono="trash", color="#fca5a5",
                    borde=BORDE, hover="#2a1215", width=40, height=40,
                ).grid(row=0, column=1, padx=(6, 0))
            else:
                btn = ctk.CTkButton(
                    self.cuerpo,
                    text=("\u2713  " if es_activo else "") + texto,
                    anchor="w",
                    height=40,
                    corner_radius=10,
                    font=_f(12, "bold" if es_activo else "normal"),
                    fg_color="#1d3a6e" if es_activo else CARD,
                    hover_color="#254a86" if es_activo else CARD_2,
                    border_width=1,
                    border_color=ACENTO if es_activo else BORDE,
                    text_color="#ffffff" if es_activo else TEXTO,
                    command=lambda v=valor: self._elegir(v),
                )
                btn.pack(fill="x", pady=4)

    def _recargar(self):
        self.opciones = self.obtener_opciones() if self.obtener_opciones else self.opciones
        self.activo = self.activo_cmd() if self.activo_cmd else self.activo
        self._poblar()

    def _eliminar(self, valor):
        if not messagebox.askyesno(
            "Eliminar servicio",
            f"Se eliminará PERMANENTEMENTE el servicio:\n\n{valor}\n\n"
            "Incluye su historial de escaneos, revisión física y reparaciones. Esta acción no se puede deshacer.\n\n¿Eliminar?",
        ):
            return
        if self.eliminar_cmd and self.eliminar_cmd(valor):
            self._recargar()

    def _elegir(self, valor):
        cb = self.al_elegir
        self.grab_release()
        self.destroy()
        if cb:
            cb(valor)

    def _crear(self, cmd):
        self.grab_release()
        self.destroy()
        cmd()


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        _cargar_fuentes()
        _detectar_fuentes()

        self.title(f"OptiChek v{nucleo.VERSION}")
        self._actualizar_titulo()
        try:
            self.iconbitmap(nucleo.recurso("optichek_logo.ico"))
        except Exception:
            pass
        self.geometry("1080x760")
        self.minsize(980, 640)
        self.configure(fg_color=FONDO)
        self.after(40, lambda: _titulo_oscuro(self))

        self.servicios = []
        self.servicio_activo = None
        self.historial = []
        self.comparaciones = []
        self.opciones = {}
        self.sel_a = None
        self.sel_b = None
        self.ocupado = False

        self._construir()
        self.after(200, self._iniciar_contexto)

    def _actualizar_titulo(self):
        lic = nucleo.tecnico_licenciado()
        sufijo = f" · Técnico: {lic['nombre']}" if lic else ""
        self.title(f"OptiChek v{nucleo.VERSION}{sufijo}")
        self._refrescar_permisos()
        if getattr(self, "pie_lat", None) is None:
            return
        for w in self.pie_lat.winfo_children():
            w.destroy()
        if lic:
            fila = ctk.CTkFrame(self.pie_lat, fg_color="transparent")
            fila.pack(fill="x")
            ctk.CTkLabel(fila, text="●", font=_f(8), text_color=VERDE_CLARO).pack(side="left", padx=(0, 6))
            ctk.CTkLabel(fila, text="MODO TÉCNICO", font=_fm(8), text_color=VERDE_CLARO).pack(side="left")
            ctk.CTkLabel(self.pie_lat, text=lic["nombre"], font=_f(12, "bold"), text_color=TEXTO).pack(anchor="w", pady=(2, 0))
            ctk.CTkLabel(self.pie_lat, text="Licencia activa", font=_f(10), text_color=TEXTO3).pack(anchor="w")
        else:
            ctk.CTkLabel(self.pie_lat, text="VERSIÓN GRATUITA", font=_fm(8), text_color=TEXTO3).pack(anchor="w")
            ctk.CTkLabel(
                self.pie_lat, text="Activá tu licencia desde\nModo técnico", font=_f(10), text_color=TEXTO2, justify="left"
            ).pack(anchor="w", pady=(2, 0))

    def _refrescar_permisos(self):
        if getattr(self, "btn_revision_fisica", None) is None:
            return
        lic = nucleo.tecnico_licenciado() is not None
        for w in ([self.btn_revision_fisica, self.lbl_reparacion] + list(getattr(self, "btns_reparacion", []))):
            if w is None:
                continue
            if lic:
                w.pack(**w._pack_args)
            else:
                w.pack_forget()

    def _construir(self):
        barra_estado = ctk.CTkFrame(self, height=30, corner_radius=0, fg_color=BARRA)
        barra_estado.pack(fill="x", side="bottom")
        self.lbl_estado = ctk.CTkLabel(
            barra_estado, text="Listo.", font=_f(10), text_color=TEXTO2, anchor="w"
        )
        self.lbl_estado.pack(side="left", padx=(26, 16), pady=5)
        ctk.CTkLabel(
            barra_estado, text=f"OptiChek v{nucleo.VERSION}", font=_fm(8), text_color=TEXTO3, anchor="e"
        ).pack(side="right", padx=18, pady=5)

        medio = ctk.CTkFrame(self, fg_color="transparent")
        medio.pack(fill="both", expand=True)
        medio.grid_columnconfigure(0, weight=0)
        medio.grid_columnconfigure(1, weight=1)
        medio.grid_rowconfigure(0, weight=1)

        barra_lat = ctk.CTkFrame(medio, width=248, corner_radius=0, fg_color=BARRA)
        barra_lat.grid(row=0, column=0, sticky="nsew")
        barra_lat.grid_propagate(False)
        ctk.CTkFrame(barra_lat, width=1, corner_radius=0, fg_color="#162033").pack(side="right", fill="y")

        marca = ctk.CTkFrame(barra_lat, fg_color="transparent")
        marca.pack(fill="x", padx=16, pady=(18, 16))
        fila_marca = ctk.CTkFrame(marca, fg_color="transparent")
        fila_marca.pack(fill="x")
        logo = _logo(38)
        if logo is not None:
            ctk.CTkLabel(fila_marca, image=logo, text="").pack(side="left", padx=(0, 10))
        textos_marca = ctk.CTkFrame(fila_marca, fg_color="transparent")
        textos_marca.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(textos_marca, text="OptiChek", font=_f(19, "bold"), text_color=TEXTO).pack(anchor="w")
        ctk.CTkLabel(
            textos_marca, text=f"DIAGNÓSTICO TÉCNICO · V{nucleo.VERSION}", font=_fm(7, "normal"), text_color=TEXTO3
        ).pack(anchor="w", pady=(1, 0))

        sec_srv = ctk.CTkFrame(barra_lat, fg_color="transparent")
        sec_srv.pack(fill="x", padx=14, pady=(2, 12))
        _kicker(sec_srv, "Servicio activo", color=TEXTO3, tam=8).pack(anchor="w", padx=4, pady=(0, 6))
        self.btn_servicio = ctk.CTkButton(
            sec_srv,
            text="-- Sin servicios --",
            height=42,
            corner_radius=10,
            anchor="w",
            font=_fm(10),
            fg_color="#172134",
            hover_color="#1d2a40",
            border_width=1,
            border_color="#2b3a52",
            text_color=ACENTO_CLARO,
            image=_icono("user", ACENTO_CLARO, 16),
            compound="left",
            border_spacing=8,
            command=self._abrir_selector_servicio,
        )
        self.btn_servicio.pack(fill="x")
        self.lbl_info_servicio = ctk.CTkLabel(
            sec_srv, text="", font=_f(10), text_color=TEXTO3, anchor="w", justify="left", wraplength=192
        )
        self.lbl_info_servicio.pack(anchor="w", padx=4, pady=(6, 0))
        _btn_ghost(
            sec_srv, "Nuevo servicio", self._dialogo_nuevo_servicio, icono="pulse", color=TEXTO,
            height=34, font=_f(11, "bold"),
        ).pack(fill="x", pady=(8, 0))

        sec_acc = ctk.CTkFrame(barra_lat, fg_color="transparent")
        sec_acc.pack(fill="x", padx=14, pady=(2, 0))
        _kicker(sec_acc, "Acciones", color=TEXTO3, tam=8).pack(anchor="w", padx=4, pady=(0, 6))
        self.btn_escanear = ctk.CTkButton(
            sec_acc,
            text="Iniciar escaneo",
            height=42,
            corner_radius=12,
            font=_f(12, "bold"),
            fg_color=ACENTO_FUERTE,
            hover_color=ACENTO_HOVER,
            border_width=1,
            border_color="#4f8df8",
            text_color="#ffffff",
            image=_icono("pulse", "#ffffff", 17),
            compound="left",
            command=self.iniciar_escaneo,
        )
        self.btn_escanear.pack(fill="x")
        _btn_nav(sec_acc, "Modo técnico", self._abrir_modo_tecnico, icono="shield", height=34, font=_f(11)).pack(
            fill="x", pady=(8, 0)
        )
        _btn_nav(sec_acc, "Abrir Descargas", self.abrir_descargas, icono="folder", height=34, font=_f(11)).pack(
            fill="x", pady=(2, 0)
        )
        _btn_nav(sec_acc, "Limpieza de temporales", self._iniciar_limpieza, icono="trash",
                 color=AMBAR_CLARO, height=34, font=_f(11)).pack(fill="x", pady=(2, 0))
        self.btn_revision_fisica = _btn_nav(
            sec_acc, "Revisión física", self._abrir_revision_fisica, icono="clipboard", height=34, font=_f(11)
        )
        self.btn_revision_fisica._pack_args = dict(fill="x", pady=(2, 0))
        self.btn_revision_fisica.pack(**self.btn_revision_fisica._pack_args)
        self.lbl_reparacion = _kicker(sec_acc, "Reparación", color=TEXTO3, tam=8)
        self.lbl_reparacion._pack_args = dict(anchor="w", padx=4, pady=(12, 4))
        self.lbl_reparacion.pack(**self.lbl_reparacion._pack_args)
        self.btns_reparacion = []
        for texto, accion, icono in (
            ("SFC (integridad)", "sfc", "shield"),
            ("DISM (imagen del sistema)", "dism", "wrench"),
            ("Reset de red", "red", "network"),
        ):
            btn_rep = _btn_nav(
                sec_acc, texto, lambda a=accion, t=texto: self._reparar(a, t), icono=icono,
                color=TEXTO2, height=30, font=_f(10),
            )
            btn_rep._pack_args = dict(fill="x", pady=(2, 0))
            btn_rep.pack(**btn_rep._pack_args)
            self.btns_reparacion.append(btn_rep)
        self._refrescar_permisos()

        lic = nucleo.tecnico_licenciado()
        self.pie_lat = ctk.CTkFrame(barra_lat, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDE)
        self.pie_lat.pack(side="bottom", fill="x", padx=14, pady=(8, 12))
        if lic:
            fila = ctk.CTkFrame(self.pie_lat, fg_color="transparent")
            fila.pack(fill="x", padx=12, pady=(10, 0))
            ctk.CTkLabel(fila, text="●", font=_f(8), text_color=VERDE_CLARO).pack(side="left", padx=(0, 6))
            ctk.CTkLabel(fila, text="MODO TÉCNICO", font=_fm(8), text_color=VERDE_CLARO).pack(side="left")
            ctk.CTkLabel(self.pie_lat, text=lic["nombre"], font=_f(12, "bold"), text_color=TEXTO).pack(
                anchor="w", padx=12, pady=(2, 0)
            )
            ctk.CTkLabel(self.pie_lat, text="Licencia activa", font=_f(10), text_color=TEXTO3).pack(
                anchor="w", padx=12, pady=(0, 10)
            )
        else:
            ctk.CTkLabel(self.pie_lat, text="VERSIÓN GRATUITA", font=_fm(8), text_color=TEXTO3).pack(
                anchor="w", padx=12, pady=(10, 0)
            )
            ctk.CTkLabel(
                self.pie_lat, text="Activá tu licencia desde\nModo técnico", font=_f(10), text_color=TEXTO2, justify="left"
            ).pack(anchor="w", padx=12, pady=(3, 10))

        principal = ctk.CTkFrame(medio, fg_color=PANEL)
        principal.grid(row=0, column=1, sticky="nsew")

        top = ctk.CTkFrame(principal, fg_color="transparent")
        top.pack(fill="x", padx=24, pady=(16, 2))
        tit = ctk.CTkFrame(top, fg_color="transparent")
        tit.pack(side="left")
        fila_kicker = ctk.CTkFrame(tit, fg_color="transparent")
        fila_kicker.pack(anchor="w")
        ctk.CTkLabel(fila_kicker, text="●", font=_f(7), text_color=VERDE).pack(side="left", padx=(0, 6))
        _kicker(fila_kicker, "Panel de servicio").pack(side="left")
        ctk.CTkLabel(tit, text="Diagnóstico del equipo", font=_f(20, "bold"), text_color=TEXTO).pack(
            anchor="w", pady=(1, 0)
        )
        self.chip_estado = ctk.CTkFrame(
            top, fg_color="#0b2a22", corner_radius=14, border_width=1, border_color="#14532d"
        )
        self.chip_estado.pack(side="right", anchor="n", pady=(6, 0))
        self.lbl_chip_dot = ctk.CTkLabel(self.chip_estado, text="●", font=_f(8), text_color=VERDE_CLARO)
        self.lbl_chip_dot.pack(side="left", padx=(10, 5), pady=4)
        self.lbl_chip = ctk.CTkLabel(self.chip_estado, text="Listo", font=_f(10, "bold"), text_color=VERDE_CLARO)
        self.lbl_chip.pack(side="left", padx=(0, 10), pady=4)

        self.lbl_aviso = ctk.CTkLabel(
            principal, text="", font=_f(11, "bold"), text_color=AMBAR_CLARO, anchor="w", justify="left", wraplength=740
        )
        self.lbl_aviso.pack(fill="x", padx=24, pady=(2, 0))

        cuerpo = ctk.CTkFrame(principal, fg_color="transparent")
        cuerpo.pack(fill="both", expand=True, padx=24, pady=(10, 0))
        cuerpo.grid_columnconfigure(0, weight=0)
        cuerpo.grid_columnconfigure(1, weight=1)
        cuerpo.grid_rowconfigure(0, weight=1)

        card_scan = ctk.CTkFrame(cuerpo, width=328, corner_radius=18, fg_color=CARD, border_width=1, border_color=BORDE)
        card_scan.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        card_scan.grid_propagate(False)

        cab_scan = ctk.CTkFrame(card_scan, fg_color="transparent")
        cab_scan.pack(fill="x", padx=20, pady=(18, 0))
        ctk.CTkLabel(
            cab_scan, text="NUEVO ESCANEO", font=_fm(8), text_color=ACENTO_CLARO, anchor="w",
            image=_icono("pulse", ACENTO_CLARO, 13), compound="left",
        ).pack(anchor="w")
        ctk.CTkLabel(cab_scan, text="Escaneo completo", font=_f(17, "bold"), text_color=TEXTO, anchor="w").pack(
            anchor="w", pady=(3, 0)
        )

        for linea in (
            "Hardware, discos y SMART",
            "RAM, CPU y temperaturas",
            "Programas de inicio",
            "Batería del equipo",
        ):
            ctk.CTkLabel(
                card_scan, text=linea, font=_f(11), text_color=TEXTO2, anchor="w", justify="left",
                image=_icono("check", VERDE_CLARO, 13), compound="left",
            ).pack(anchor="w", padx=20, pady=2)

        ctk.CTkLabel(
            card_scan, text="El PDF se genera directamente en Descargas.", font=_f(10), text_color=TEXTO3, anchor="w"
        ).pack(anchor="w", padx=20, pady=(4, 0))

        ctk.CTkLabel(
            card_scan, text="Nombre del escaneo (opcional)", font=_f(10, "bold"), text_color="#cbd5e1", anchor="w"
        ).pack(fill="x", padx=20, pady=(12, 4))
        self.ent_nombre = _entrada(card_scan, "Ej: Limpieza inicial", height=36)
        self.ent_nombre.pack(fill="x", padx=20)

        self.barra = ctk.CTkProgressBar(
            card_scan, height=6, corner_radius=3, fg_color="#16233a", progress_color=ACENTO
        )
        self.barra.set(0)
        self.barra.pack(fill="x", padx=20, pady=(14, 0))

        self.lbl_progreso = ctk.CTkLabel(
            card_scan, text="", font=_fm(9, "normal"), text_color=TEXTO2, wraplength=284, justify="left", anchor="w"
        )
        self.lbl_progreso.pack(anchor="w", fill="x", padx=20, pady=(8, 14))

        card_hist = ctk.CTkFrame(cuerpo, corner_radius=18, fg_color=CARD, border_width=1, border_color=BORDE)
        card_hist.grid(row=0, column=1, sticky="nsew")

        cab_hist = ctk.CTkFrame(card_hist, fg_color="transparent")
        cab_hist.pack(fill="x", padx=20, pady=(16, 8))
        izq_hist = ctk.CTkFrame(cab_hist, fg_color="transparent")
        izq_hist.pack(side="left")
        _kicker(izq_hist, "Historial del servicio").pack(anchor="w")
        ctk.CTkLabel(izq_hist, text="Escaneos del equipo", font=_f(15, "bold"), text_color=TEXTO).pack(
            anchor="w", pady=(1, 0)
        )
        self.lbl_cantidad = ctk.CTkLabel(
            cab_hist, text="0 escaneos", font=_f(10, "bold"), text_color=TEXTO2,
            fg_color=CAMPO, corner_radius=11, padx=10, pady=4, border_width=1, border_color=BORDE,
        )
        self.lbl_cantidad.pack(side="right", anchor="n", pady=(6, 0))

        self.frame_lista = ctk.CTkScrollableFrame(
            card_hist, fg_color="transparent",
            scrollbar_fg_color="transparent", scrollbar_button_color="#1c2b44",
            scrollbar_button_hover_color=BORDE_FUERTE,
        )
        self.frame_lista.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        card_comp = ctk.CTkFrame(principal, corner_radius=18, fg_color=CARD, border_width=1, border_color=BORDE)
        card_comp.pack(fill="x", padx=24, pady=(12, 16))

        zona = ctk.CTkFrame(card_comp, fg_color="transparent")
        zona.pack(fill="x", padx=18, pady=(14, 14))
        zona.grid_columnconfigure(1, weight=1, uniform="sel")
        zona.grid_columnconfigure(3, weight=1, uniform="sel")

        ctk.CTkLabel(
            zona, text="COMPARAR ESCANEOS", font=_fm(8), text_color=ACENTO_CLARO, anchor="w",
            image=_icono("compare", ACENTO_CLARO, 13), compound="left",
        ).grid(row=0, column=0, columnspan=5, sticky="w", pady=(0, 9))

        ctk.CTkLabel(zona, text="Antes", font=_f(10, "bold"), text_color=TEXTO2).grid(
            row=1, column=0, padx=(0, 8), sticky="w"
        )
        self.btn_sel_a = ctk.CTkButton(
            zona,
            text="-- elegir escaneo --",
            width=150,
            height=36,
            corner_radius=10,
            anchor="w",
            border_spacing=8,
            font=_f(11),
            fg_color=CAMPO,
            border_width=1,
            border_color=BORDE,
            hover_color="#16233a",
            text_color=TEXTO,
            image=_icono("chevron", TEXTO3, 13),
            compound="left",
            command=self._elegir_escaneo_a,
        )
        self.btn_sel_a.grid(row=1, column=1, sticky="ew", padx=(0, 8))

        ctk.CTkLabel(zona, text="Después", font=_f(10, "bold"), text_color=TEXTO2).grid(
            row=1, column=2, padx=(0, 8), sticky="w"
        )
        self.btn_sel_b = ctk.CTkButton(
            zona,
            text="-- elegir escaneo --",
            width=150,
            height=36,
            corner_radius=10,
            anchor="w",
            border_spacing=8,
            font=_f(11),
            fg_color=CAMPO,
            border_width=1,
            border_color=BORDE,
            hover_color="#16233a",
            text_color=TEXTO,
            image=_icono("chevron", TEXTO3, 13),
            compound="left",
            command=self._elegir_escaneo_b,
        )
        self.btn_sel_b.grid(row=1, column=3, sticky="ew", padx=(0, 12))

        self.btn_comparar = ctk.CTkButton(
            zona,
            text="Generar PDF de diferencias",
            height=36,
            corner_radius=12,
            border_width=1,
            border_color="#4f8df8",
            font=_f(11, "bold"),
            fg_color=ACENTO_FUERTE,
            hover_color=ACENTO_HOVER,
            text_color="#ffffff",
            image=_icono("report", "#ffffff", 15),
            compound="left",
            command=self.comparar,
        )
        self.btn_comparar.grid(row=1, column=4)

    def _iniciar_contexto(self):
        self._refrescar_servicios()
        if not self.servicio_activo:
            self.after(300, self._dialogo_nuevo_servicio)

    def _refrescar_servicios(self):
        self.servicios = nucleo.listar_servicios()
        cfg = nucleo.leer_config()
        ultimo = cfg.get("ultimo_servicio")

        if not self.servicios:
            self.servicio_activo = None
            self.btn_servicio.configure(text="-- Sin servicios --", state="disabled")
            self.lbl_info_servicio.configure(text="")
            self._refrescar_historial()
            return

        ids = [s["Id"] for s in self.servicios]
        if ultimo in ids:
            activo = ultimo
        else:
            activo = ids[0]
        self._activar_servicio(activo, guardar=False)

    def _abrir_selector_servicio(self):
        sel = SelectorLista(
            self,
            "Elegir servicio",
            [(f"{s['Id']}  ·  {s['Cliente']}", s["Id"]) for s in self.servicios],
            activo=self.servicio_activo,
            vacio="Todavía no hay servicios creados.",
            crear_cmd=self._dialogo_nuevo_servicio,
            eliminar_cmd=self._eliminar_servicio_selector,
            obtener_opciones=lambda: [(f"{s['Id']}  ·  {s['Cliente']}", s["Id"]) for s in nucleo.listar_servicios()],
            activo_cmd=lambda: self.servicio_activo,
        )
        sel.al_elegir = self._al_elegir_servicio

    def _activar_servicio(self, sid, guardar=True):
        self.servicio_activo = sid
        meta = nucleo.cargar_servicio(sid) or {}
        self.btn_servicio.configure(text=sid, state="normal")

        cliente = (meta.get("Cliente") or "").strip()
        tec = (meta.get("Tecnico") or "").strip()
        creado = meta.get("Creado", "")
        lineas = []
        if cliente:
            lineas.append(cliente)
        detalle = f"Creado: {creado}" if creado else ""
        if tec:
            detalle += ("  ·  " if detalle else "") + f"Téc: {tec}"
        if detalle:
            lineas.append(detalle)
        self.lbl_info_servicio.configure(text="\n".join(lineas))

        if guardar:
            cfg = nucleo.leer_config()
            cfg["ultimo_servicio"] = sid
            nucleo.escribir_config(cfg)
        self._refrescar_historial()

    def _al_elegir_servicio(self, sid):
        if nucleo.cargar_servicio(sid):
            self._activar_servicio(sid)

    def _dialogo_nuevo_servicio(self):
        DialogoServicio(self, al_crear=self._servicio_creado)

    def _servicio_creado(self, sid):
        self._refrescar_servicios()
        self._activar_servicio(sid)

    def _eliminar_servicio_selector(self, sid):
        if nucleo.eliminar_servicio(sid):
            if self.servicio_activo == sid:
                self.servicio_activo = None
                cfg = nucleo.leer_config()
                if cfg.get("ultimo_servicio") == sid:
                    cfg["ultimo_servicio"] = ""
                    nucleo.escribir_config(cfg)
            self._estado(f"Servicio {sid} eliminado.", AMBAR)
            self._refrescar_servicios()
            return True
        return False

    def _ui(self, fn):
        try:
            self.after(0, fn)
        except Exception:
            pass

    def _traer_al_frente(self):
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:
            pass

    def _progreso(self, texto):
        self._ui(lambda: self.lbl_progreso.configure(text=texto))

    def _set_ocupado(self, ocupado):
        self.ocupado = ocupado

        def upd():
            puede = (not self.ocupado) and len(getattr(self, "historial", [])) >= 2
            estado_acciones = "disabled" if self.ocupado else "normal"
            self.btn_escanear.configure(state=estado_acciones)
            self.btn_comparar.configure(state="normal" if puede else "disabled")
            chip = getattr(self, "chip_estado", None)
            if chip is not None:
                try:
                    if self.ocupado:
                        chip.configure(fg_color="#2a1f0a", border_color="#5a3d0d")
                        self.lbl_chip_dot.configure(text_color=AMBAR_CLARO)
                        self.lbl_chip.configure(text="Trabajando...", text_color=AMBAR_CLARO)
                    else:
                        chip.configure(fg_color="#0b2a22", border_color="#14532d")
                        self.lbl_chip_dot.configure(text_color=VERDE_CLARO)
                        self.lbl_chip.configure(text="Listo", text_color=VERDE_CLARO)
                except Exception:
                    pass

        self._ui(upd)

    def _valor_alternativo(self, etiqueta):
        etiquetas = list(self.opciones.keys())
        try:
            idx = etiquetas.index(etiqueta)
        except ValueError:
            return None
        if idx > 0:
            return etiquetas[idx - 1]
        if idx < len(etiquetas) - 1:
            return etiquetas[idx + 1]
        return None

    def _elegir_escaneo_a(self):
        self._abrir_selector_escaneo("a")

    def _elegir_escaneo_b(self):
        self._abrir_selector_escaneo("b")

    def _abrir_selector_escaneo(self, lado):
        if len(self.historial) < 2 or self.ocupado:
            return
        actual = self.sel_a if lado == "a" else self.sel_b
        sel = SelectorLista(
            self,
            f"Elegir escaneo ({'primero' if lado == 'a' else 'segundo'})",
            [(e, e) for e in self.opciones.keys()],
            activo=actual,
        )
        sel.al_elegir = lambda v, ld=lado: self._fijar_seleccion(ld, v)

    def _fijar_seleccion(self, lado, valor):
        if lado == "a":
            self.sel_a = valor
            if len(self.historial) > 1 and valor == self.sel_b:
                otro = self._valor_alternativo(valor)
                if otro:
                    self.sel_b = otro
        else:
            self.sel_b = valor
            if len(self.historial) > 1 and valor == self.sel_a:
                otro = self._valor_alternativo(valor)
                if otro:
                    self.sel_a = otro
        self.btn_sel_a.configure(text=self.sel_a or "-- elegir escaneo --")
        self.btn_sel_b.configure(text=self.sel_b or "-- elegir escaneo --")

    def _refrescar_historial(self):
        for w in self.frame_lista.winfo_children():
            w.destroy()

        if not self.servicio_activo:
            self.historial = []
            self.comparaciones = []
        else:
            self.historial = nucleo.cargar_historial(self.servicio_activo)
            self.comparaciones = nucleo.cargar_comparaciones(self.servicio_activo)

        n_esc = len(self.historial)
        n_cmp = len(self.comparaciones)
        conteo = f"{n_esc} escaneo" + ("" if n_esc == 1 else "s")
        if n_cmp:
            conteo += f" · {n_cmp} comparación" + ("" if n_cmp == 1 else "es")
        self.lbl_cantidad.configure(text=conteo)

        if not self.historial:
            vacio = ctk.CTkFrame(self.frame_lista, fg_color="transparent")
            vacio.pack(fill="x", pady=44)
            ctk.CTkLabel(vacio, text="", image=_icono("pulse", TEXTO3, 26)).pack()
            if not self.servicio_activo:
                titulo_vacio = "Sin servicio activo"
                texto_vacio = "Creá o elegí un servicio para empezar."
            else:
                titulo_vacio = "Todavía no hay escaneos"
                texto_vacio = "Iniciá el primero para comenzar el historial\ndel servicio."
            ctk.CTkLabel(vacio, text=titulo_vacio, font=_f(13, "bold"), text_color=TEXTO2).pack(pady=(8, 2))
            ctk.CTkLabel(vacio, text=texto_vacio, font=_f(11), text_color=TEXTO3, justify="center").pack()
            self._filas_comparaciones()
            self.lbl_aviso.configure(text="")
            self.sel_a = None
            self.sel_b = None
            self.btn_sel_a.configure(text="-- elegir escaneo --", state="disabled")
            self.btn_sel_b.configure(text="-- elegir escaneo --", state="disabled")
            self.btn_comparar.configure(state="disabled")
            return

        etiquetas = []
        self.opciones = {}
        for item in self.historial:
            etiqueta = f"#{item['num']:03d} · {nucleo.nombre_escaneo(item['datos'], item['num'])}"
            etiquetas.append(etiqueta)
            self.opciones[etiqueta] = item

        for item in self.historial:
            self._fila_historial(item)

        self._filas_comparaciones()

        if len(self.historial) == 1:
            self.lbl_aviso.configure(
                text=f"Solo existe el escaneo {etiquetas[0]}. Realizá otro escaneo para habilitar la comparación."
            )
            self.sel_a = None
            self.sel_b = None
            self.btn_sel_a.configure(text=etiquetas[0], state="disabled")
            self.btn_sel_b.configure(text=etiquetas[0], state="disabled")
            self.btn_comparar.configure(state="disabled")
            return

        if self.sel_a not in self.opciones or self.sel_b not in self.opciones or self.sel_a == self.sel_b:
            self.sel_a = etiquetas[0]
            self.sel_b = etiquetas[-1]
        self.btn_sel_a.configure(text=self.sel_a, state="normal")
        self.btn_sel_b.configure(text=self.sel_b, state="normal")
        self.lbl_aviso.configure(text="")

        if not self.ocupado:
            self.btn_comparar.configure(state="normal")
        else:
            self.btn_comparar.configure(state="disabled")

    def _fila_historial(self, item):
        fila = ctk.CTkFrame(
            self.frame_lista, corner_radius=12, fg_color="#0f1827", border_width=1, border_color="#1b2940"
        )
        fila.pack(fill="x", pady=4, padx=2)

        info = ctk.CTkFrame(fila, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True, padx=(10, 4), pady=9)

        datos = item["datos"]
        hallazgos = nucleo.diagnosticar(datos)
        _estado, clase_estado = nucleo.estado_general(hallazgos)
        color_estado, fondo_estado, borde_estado = _estado_colores(clase_estado)

        linea1 = ctk.CTkFrame(info, fg_color="transparent")
        linea1.pack(fill="x")
        ctk.CTkLabel(
            linea1, text=f"#{item['num']:03d}", font=_fm(8), text_color=ACENTO_CLARO,
            fg_color="#14243d", corner_radius=6, padx=6, pady=1,
        ).pack(side="left", padx=(0, 7))
        ctk.CTkLabel(
            linea1, text=nucleo.nombre_escaneo(datos, item["num"]), font=_f(12, "bold"), text_color=TEXTO,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        linea2 = ctk.CTkFrame(info, fg_color="transparent")
        linea2.pack(fill="x", pady=(4, 0))
        ctk.CTkLabel(linea2, text=str(datos.get("Fecha", "")), font=_fm(8, "normal"), text_color=TEXTO3).pack(
            side="left"
        )
        ctk.CTkLabel(
            linea2, text=_estado_corto(clase_estado), font=_f(9, "bold"), text_color=color_estado,
            fg_color=fondo_estado, corner_radius=8, border_width=1, border_color=borde_estado,
            padx=7, pady=1,
        ).pack(side="left", padx=(8, 0))

        _btn_ghost(
            fila, "", lambda it=item: self._eliminar_item(it), icono="trash", color="#fca5a5",
            borde="#3a1a1e", hover="#2a1215", width=32, height=30,
        ).pack(side="right", padx=(0, 8), pady=9)

        _btn_ghost(
            fila, "PDF", lambda it=item: self._pdf_de_item(it), icono="report", color=TEXTO,
            borde=BORDE, hover="#1d3a6e", width=58, height=30, font=_f(10, "bold"),
        ).pack(side="right", padx=(0, 6), pady=9)

        _btn_ghost(
            fila, "Sugerencias", lambda it=item: self._abrir_recomendaciones(it), icono="spark",
            color=TEXTO, borde=BORDE, hover=CARD_2, width=98, height=30, font=_f(10),
        ).pack(side="right", padx=(0, 6), pady=9)

    def _eliminar_item(self, item):
        if self.ocupado:
            return
        nombre = nucleo.nombre_escaneo(item["datos"], item["num"])
        if not messagebox.askyesno(
            "Eliminar escaneo",
            f"Se eliminará el escaneo #{item['num']:03d} ({nombre}) del servicio {self.servicio_activo}.\n\n"
            "Esta acción no se puede deshacer. ¿Continuar?",
        ):
            return
        if nucleo.eliminar_escaneo(self.servicio_activo, item["num"]):
            self._estado(f"Escaneo #{item['num']:03d} ({nombre}) eliminado del historial.", AMBAR)
        else:
            self._estado(f"No se pudo eliminar el escaneo #{item['num']:03d}.", ROJO)
        self._refrescar_historial()

    def _filas_comparaciones(self):
        if not self.comparaciones:
            return
        ctk.CTkLabel(
            self.frame_lista,
            text="COMPARACIONES GUARDADAS",
            font=_fm(8),
            text_color=TEXTO3,
            anchor="w",
        ).pack(fill="x", padx=6, pady=(16, 4))
        for comp in self.comparaciones:
            self._fila_comparacion(comp)

    def _fila_comparacion(self, comp):
        fila = ctk.CTkFrame(
            self.frame_lista, corner_radius=12, fg_color="#0f1827", border_width=1, border_color="#1b2940"
        )
        fila.pack(fill="x", pady=4, padx=2)

        info = ctk.CTkFrame(fila, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True, padx=(10, 4), pady=9)

        a = int(comp.get("Num_A", 0) or 0)
        b = int(comp.get("Num_B", 0) or 0)
        ctk.CTkLabel(
            info,
            text=f"#{a:03d}  →  #{b:03d}",
            font=_fm(10),
            text_color=TEXTO,
            anchor="w",
        ).pack(anchor="w")

        linea2 = ctk.CTkFrame(info, fg_color="transparent")
        linea2.pack(fill="x", pady=(4, 0))
        ctk.CTkLabel(
            linea2,
            text=f"{comp.get('Creado', '')}",
            font=_fm(8, "normal"),
            text_color=TEXTO3,
        ).pack(side="left")
        ctk.CTkLabel(
            linea2,
            text="PDF de diferencias",
            font=_f(9, "bold"),
            text_color=ACENTO_CLARO,
            fg_color="#14243d",
            corner_radius=8,
            padx=7,
            pady=1,
        ).pack(side="left", padx=(8, 0))

        _btn_ghost(
            fila, "", lambda c=comp: self._eliminar_comparacion(c), icono="trash", color="#fca5a5",
            borde="#3a1a1e", hover="#2a1215", width=32, height=30,
        ).pack(side="right", padx=(0, 8), pady=9)

        _btn_ghost(
            fila, "Abrir PDF", lambda c=comp: self._abrir_comparacion(c), icono="report", color=TEXTO,
            borde=BORDE, hover="#1d3a6e", height=30, font=_f(10, "bold"), width=92,
        ).pack(side="right", padx=(0, 6), pady=9)

    def _abrir_comparacion(self, comp):
        if self.ocupado:
            return
        ruta = (comp.get("Archivo") or "").strip()
        if ruta and os.path.isfile(ruta):
            try:
                os.startfile(ruta)
                return
            except Exception:
                pass
        self._regenerar_comparacion(comp)

    def _regenerar_comparacion(self, comp):
        if self.ocupado:
            return
        self._set_ocupado(True)
        self._estado(
            f"Regenerando comparación #{int(comp.get('Num_A', 0)):03d} vs #{int(comp.get('Num_B', 0)):03d}...",
            GRIS,
        )
        threading.Thread(target=self._hilo_regenerar_comparacion, args=(comp,), daemon=True).start()

    def _hilo_regenerar_comparacion(self, comp):
        with nucleo.contexto_com():
            try:
                num_a = int(comp.get("Num_A", 0))
                num_b = int(comp.get("Num_B", 0))
                item_a = next((i for i in self.historial if i["num"] == num_a), None)
                item_b = next((i for i in self.historial if i["num"] == num_b), None)
                if not item_a or not item_b:
                    raise ValueError("Los escaneos de esta comparación ya no existen en el historial.")
                servicio = nucleo.cargar_servicio(self.servicio_activo)
                et_a = f"#{num_a:03d}"
                et_b = f"#{num_b:03d}"
                salida, _ = nucleo.generar_informe_comparacion(
                    item_a["datos"], item_b["datos"], et_a, et_b, servicio
                )
                try:
                    nucleo.actualizar_comparacion(self.servicio_activo, comp.get("Id", ""), salida)
                except Exception:
                    pass
                self._terminar(True, f"Comparación regenerada en Descargas: {os.path.basename(salida)}")
                self._ui(lambda r=salida: os.startfile(r))
            except Exception as e:
                self._terminar(False, f"Error al regenerar la comparación: {e}")

    def _eliminar_comparacion(self, comp):
        if self.ocupado:
            return
        a = int(comp.get("Num_A", 0) or 0)
        b = int(comp.get("Num_B", 0) or 0)
        if not messagebox.askyesno(
            "Eliminar comparación",
            f"Se quitará la comparación #{a:03d} vs #{b:03d} del historial del servicio.\n\n"
            "El PDF que ya está en Descargas no se borra. ¿Continuar?",
        ):
            return
        if nucleo.eliminar_comparacion(self.servicio_activo, comp.get("Id", "")):
            self._estado(f"Comparación #{a:03d} vs #{b:03d} eliminada del historial.", AMBAR)
        else:
            self._estado("No se pudo eliminar la comparación.", ROJO)
        self._refrescar_historial()

    def iniciar_escaneo(self):
        if self.ocupado:
            self._estado("Esperá a que termine la tarea actual para escanear de nuevo.", AMBAR)
            return
        if not self.servicio_activo:
            self._estado("Primero creá un servicio para asociar los escaneos.", AMBAR)
            self._traer_al_frente()
            messagebox.showinfo("Sin servicio", "Primero creá un servicio para asociar los escaneos.")
            self._dialogo_nuevo_servicio()
            return
        if not nucleo.es_admin():
            self._traer_al_frente()
            seguir = messagebox.askyesno(
                "Sin permisos de administrador",
                "No se están ejecutando permisos de administrador:\n"
                "no se podrán leer temperaturas ni SMART detallado.\n\n¿Querés continuar de todos modos?",
            )
            if not seguir:
                return
        self._set_ocupado(True)
        self._estado("Iniciando escaneo...", GRIS)
        nombre = self.ent_nombre.get().strip()
        threading.Thread(target=self._hilo_escaneo, args=(nombre,), daemon=True).start()

    def _hilo_escaneo(self, nombre):
        with nucleo.contexto_com():
            try:
                sid = self.servicio_activo
                servicio = nucleo.cargar_servicio(sid)
                datos = nucleo.escanear(progreso=self._progreso)
                self._progreso("Guardando en el historial del servicio...")
                num, _ruta = nucleo.guardar_escaneo(datos, sid, nombre)
                self._progreso("Generando PDF en Descargas...")
                salida, _ = nucleo.generar_informe_escaneo(datos, num, servicio)
                self._terminar(True, f"Escaneo #{num:03d} completado. PDF guardado en Descargas: {os.path.basename(salida)}")
            except Exception as e:
                self._terminar(False, f"Error durante el escaneo: {e}")

    def _iniciar_limpieza(self):
        if self.ocupado:
            self._estado("Esperá a que termine la tarea actual para limpiar temporales.", AMBAR)
            return
        if not nucleo.es_admin():
            self._traer_al_frente()
            seguir = messagebox.askyesno(
                "Sin permisos de administrador",
                "La limpieza de temporales del sistema requiere administrador.\n"
                "Sin elevación solo se limpiará la carpeta temporal del usuario.\n\n¿Querés continuar de todos modos?",
            )
            if not seguir:
                return
        self._set_ocupado(True)
        self._estado("Limpiando archivos temporales...", GRIS)
        threading.Thread(target=self._hilo_limpieza, daemon=True).start()

    def _hilo_limpieza(self):
        try:
            res = nucleo.limpiar_temporales() or {}
            mb = res.get("MB") or 0
            arch = res.get("Archivos") or 0
            err = res.get("Errores") or 0
            msg = "Limpieza de temporales completada. Liberado: " + nucleo.formato_tamano_mb(mb)
            msg += f" ({arch} elementos eliminados"
            if err:
                msg += f"; {err} en uso o bloqueados"
            msg += ")."
            self._terminar(True, msg)
        except Exception as e:
            self._terminar(False, f"Error en la limpieza: {e}")

    def _abrir_revision_fisica(self):
        if self.ocupado:
            return
        if not nucleo.tecnico_licenciado():
            messagebox.showinfo("Modo técnico", "La revisión física es una opción del modo técnico licenciado.")
            return
        if not self.servicio_activo:
            messagebox.showinfo("Sin servicio", "Primero creá un servicio para asociar la revisión.")
            self._dialogo_nuevo_servicio()
            return
        sid = self.servicio_activo
        prev = nucleo.cargar_checklist(sid) or {}
        prev_items = {item.get("Titulo"): bool(item.get("Ok")) for item in prev.get("Items", [])}

        tipo = ""
        try:
            historial = nucleo.cargar_historial(sid)
            if historial:
                tipo = ((historial[-1]["datos"].get("Sistema") or {}).get("Tipo") or "").lower()
        except Exception:
            tipo = ""
        es_escritorio = any(p in tipo for p in ("escritorio", "torre", "todo en uno", "mini pc", "servidor"))
        items_checklist = list(nucleo.CHECKLIST_FISICA)
        if es_escritorio:
            items_checklist = [
                t for t in items_checklist
                if not t.lower().startswith(("bateria", "bisagras", "carga:"))
            ]

        dialogo = ctk.CTkToplevel(self)
        dialogo.title("Revisión física del equipo")
        dialogo.configure(fg_color=FONDO)
        dialogo.geometry("580x700")
        dialogo.transient(self)
        dialogo.grab_set()
        dialogo.after(40, lambda: _titulo_oscuro(dialogo))

        cab = ctk.CTkFrame(dialogo, fg_color="transparent")
        cab.pack(fill="x", padx=24, pady=(20, 0))
        _kicker(cab, "Modo técnico").pack(anchor="w")
        ctk.CTkLabel(
            cab, text="Revisión física del equipo", font=_f(18, "bold"), text_color=TEXTO, anchor="w"
        ).pack(anchor="w", pady=(2, 0))
        ctk.CTkLabel(cab, text=sid, font=_fm(9, "normal"), text_color=TEXTO3, anchor="w").pack(
            anchor="w", pady=(3, 0)
        )

        panel = ctk.CTkScrollableFrame(
            dialogo, width=520, height=330, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDE,
            scrollbar_fg_color="transparent", scrollbar_button_color="#1c2b44",
            scrollbar_button_hover_color=BORDE_FUERTE,
        )
        panel.pack(padx=24, pady=(12, 6), fill="both", expand=True)
        vars_chk = {}
        for titulo in items_checklist:
            var = BooleanVar(value=prev_items.get(titulo, False))
            vars_chk[titulo] = var
            _check(panel, titulo, var).pack(anchor="w", padx=12, pady=5)

        ctk.CTkLabel(
            dialogo, text="Observaciones del técnico", font=_f(11, "bold"), text_color="#cbd5e1", anchor="w"
        ).pack(anchor="w", padx=24, pady=(10, 4))
        obs_txt = _textbox(dialogo, height=88)
        obs_txt.pack(fill="x", padx=24, pady=(0, 12))
        if prev.get("Observaciones"):
            obs_txt.insert("1.0", prev["Observaciones"])

        def _guardar():
            try:
                items = [(t, bool(v.get())) for t, v in vars_chk.items()]
                nucleo.guardar_checklist(sid, items, obs_txt.get("1.0", "end").strip())
            except Exception as e:
                messagebox.showerror("Error", str(e))
                return
            dialogo.destroy()
            self._estado("Revisión física guardada y vinculada al servicio.", VERDE)

        botones = ctk.CTkFrame(dialogo, fg_color="transparent")
        botones.pack(fill="x", padx=24, pady=(0, 18))
        _btn_ghost(botones, "Cancelar", dialogo.destroy, height=40, font=_f(12, "bold")).pack(
            side="left", expand=True, fill="x", padx=(0, 6)
        )
        _btn_primario(botones, "Guardar revisión", _guardar, icono="check", height=40).pack(
            side="left", expand=True, fill="x", padx=(6, 0)
        )

    def _reparar(self, accion, titulo):
        if self.ocupado:
            self._estado(f"Esperá a que termine la tarea actual para ejecutar {titulo}.", AMBAR)
            return
        if not nucleo.tecnico_licenciado():
            self._estado(f"{titulo}: necesitás iniciar sesión como técnico licenciado.", AMBAR)
            self._traer_al_frente()
            messagebox.showinfo("Modo técnico", "La sección de reparación es del modo técnico licenciado.")
            return
        if not self.servicio_activo:
            self._estado(f"{titulo}: primero creá un servicio.", AMBAR)
            self._traer_al_frente()
            messagebox.showinfo("Sin servicio", "Primero creá un servicio para registrar la reparación.")
            self._dialogo_nuevo_servicio()
            return
        if not nucleo.es_admin():
            self._estado(f"{titulo}: requiere permisos de administrador.", AMBAR)
            self._traer_al_frente()
            messagebox.showwarning("Permisos", f"{titulo} requiere permisos de administrador.")
            return
        self._traer_al_frente()
        if not messagebox.askyesno(
            titulo,
            f"Se ejecutará {titulo}.\nPuede tardar varios minutos y el equipo podría pedir un reinicio.\n\n¿Continuar?",
        ):
            self._estado(f"{titulo}: cancelado.", AMBAR)
            return

        origen = None
        if accion == "dism":
            self._traer_al_frente()
            con_origen = messagebox.askyesno(
                "DISM: origen de reparacion",
                "¿Querés indicar un ISO de Windows (o un install.wim) como origen?\n\n"
                "Elegí «Sí» si DISM falló con 0x800f0915 o si no hay Internet.\n"
                "Elegí «No» para que Windows busque los archivos por Internet.",
            )
            if con_origen:
                ruta = filedialog.askopenfilename(
                    title="Elegir ISO o archivo de instalacion de Windows",
                    filetypes=[
                        ("Imagenes de Windows", "*.iso *.wim *.esd"),
                        ("Todos los archivos", "*.*"),
                    ],
                )
                if not ruta:
                    self._estado("DISM cancelado: no se eligió origen.", AMBAR)
                    return
                origen = ruta

        self._set_ocupado(True)
        self._estado(f"Ejecutando {titulo}...", AMBAR)
        self.barra.set(0)
        self.lbl_progreso.configure(text=f"{titulo}: iniciando...")

        def _cb_pct(pct):
            self._ui(lambda: (self.barra.set(pct / 100.0),
                              self.lbl_progreso.configure(text=f"{titulo}: {pct}%")))

        threading.Thread(target=self._hilo_reparar, args=(accion, titulo, _cb_pct, origen), daemon=True).start()

    def _hilo_reparar(self, accion, titulo, cb_pct, origen=None):
        try:
            res = nucleo.reparar(accion, progreso=cb_pct, origen=origen) or {}
            ok = bool(res.get("Ok"))
            detalle = (res.get("Detalle") or res.get("Salida") or "Finalizado.")
            lineas = [l for l in detalle.splitlines() if l.strip()][-4:]
            msg = f"{titulo}: " + ("OK" if ok else "FALLO")
            if lineas:
                msg += " :: " + " | ".join(lineas)[:400]
            try:
                if self.servicio_activo:
                    nucleo.registrar_reparacion(self.servicio_activo, titulo, ok, " | ".join(lineas)[:300])
            except Exception:
                pass
            self._terminar(ok, msg)
            self._ui(lambda m=msg: messagebox.showinfo(f"{titulo} finalizado", m[:1200]))
        except Exception as e:
            self._terminar(False, f"Error en {titulo}: {e}")
            self._ui(lambda m=f"Error en {titulo}: {e}": messagebox.showerror(f"{titulo} finalizado", m[:1200]))
        finally:
            self._ui(lambda: (self.barra.set(0), self.lbl_progreso.configure(text="")))

    def comparar(self):
        if self.ocupado or len(self.historial) < 2:
            return
        et_a = self.sel_a
        et_b = self.sel_b
        if not et_a or not et_b or et_a == et_b:
            self._estado("Seleccioná dos escaneos distintos para comparar.", AMBAR)
            return
        item_a = self.opciones.get(et_a)
        item_b = self.opciones.get(et_b)
        if not item_a or not item_b:
            return

        self._set_ocupado(True)
        self._estado("Generando comparación...", GRIS)
        threading.Thread(target=self._hilo_comparar, args=(item_a, item_b), daemon=True).start()

    def _hilo_comparar(self, item_a, item_b):
        with nucleo.contexto_com():
            try:
                servicio = nucleo.cargar_servicio(self.servicio_activo)
                et_a = f"#{item_a['num']:03d}"
                et_b = f"#{item_b['num']:03d}"
                salida, _ = nucleo.generar_informe_comparacion(item_a["datos"], item_b["datos"], et_a, et_b, servicio)
                try:
                    nucleo.guardar_comparacion(self.servicio_activo, item_a["num"], item_b["num"], salida)
                except Exception:
                    pass
                self._terminar(
                    True,
                    f"Comparación {et_a} vs {et_b} lista. PDF guardado en Descargas y agregado al historial: "
                    f"{os.path.basename(salida)}",
                )
            except Exception as e:
                self._terminar(False, f"Error al generar la comparación: {e}")

    def _abrir_recomendaciones(self, item):
        if self.ocupado:
            return
        if not nucleo.tecnico_licenciado():
            self._estado("Las recomendaciones manuales son del modo técnico licenciado.", AMBAR)
            messagebox.showinfo("Modo técnico", "Iniciá sesión como técnico licenciado para editar las recomendaciones.")
            return

        def _guardado():
            self._refrescar_historial()
            self._estado(
                f"Recomendaciones del escaneo #{item['num']:03d} guardadas. Genera el PDF de nuevo para incluirlas.",
                VERDE,
            )

        DialogoRecomendaciones(
            self, self.servicio_activo, item["num"], item["datos"], al_guardar=_guardado,
        )

    def _pdf_de_item(self, item):
        if self.ocupado:
            return
        self._set_ocupado(True)
        self._estado(f"Generando PDF del escaneo #{item['num']:03d}...", GRIS)
        threading.Thread(target=self._hilo_pdf_item, args=(item,), daemon=True).start()

    def _hilo_pdf_item(self, item):
        with nucleo.contexto_com():
            try:
                servicio = nucleo.cargar_servicio(self.servicio_activo)
                salida, _ = nucleo.generar_informe_escaneo(item["datos"], item["num"], servicio)
                self._terminar(True, f"PDF del escaneo #{item['num']:03d} guardado en Descargas: {os.path.basename(salida)}")
            except Exception as e:
                self._terminar(False, f"Error al generar el PDF: {e}")

    def _terminar(self, ok, mensaje, abrir=None):
        def ap():
            self.barra.stop()
            self.barra.set(0)
            self.lbl_progreso.configure(text="")
            try:
                self.ent_nombre.delete(0, "end")
            except Exception:
                pass
            self._refrescar_historial()
            self._set_ocupado(False)
            texto = mensaje
            if ok and len(self.historial) >= 2 and (self.sel_a is not None) and (self.sel_b is not None):
                if self.sel_a != self.sel_b:
                    texto += f" Comparación habilitada: {self.sel_a} vs {self.sel_b}."
            self._estado(texto, VERDE if ok else ROJO)
            if abrir:
                try:
                    destino = nucleo.url_reporte(abrir)
                    if destino.startswith("http"):
                        webbrowser.open(destino)
                    else:
                        os.startfile(destino)
                except Exception:
                    pass
        self._ui(ap)

    def _estado(self, texto, color_txt=GRIS):
        self._ui(lambda: self.lbl_estado.configure(text=texto, text_color=color_txt))

    def _abrir_modo_tecnico(self):
        DialogoModoTecnico(self)

    def abrir_descargas(self):
        try:
            os.startfile(nucleo.carpeta_descargas())
        except Exception as e:
            self._estado(f"No se pudo abrir la carpeta: {e}", ROJO)


def main():
    try:
        App().mainloop()
    except Exception:
        detalle = traceback.format_exc()
        try:
            messagebox.showerror("Error inesperado", detalle[-1500:])
        except Exception:
            pass

if __name__ == "__main__":
    main()
