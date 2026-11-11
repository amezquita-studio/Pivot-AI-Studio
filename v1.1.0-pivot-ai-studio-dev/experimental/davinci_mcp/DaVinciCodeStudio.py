#!/usr/bin/env python
"""
DaVinci Code Studio v1.0 Beta
Plugin de automatización para DaVinci Resolve Studio

Instalación:
    Copiar este archivo + las automatizaciones (.py) a:
    C:\\ProgramData\\Blackmagic Design\\DaVinci Resolve\\Fusion\\Scripts\\Utility\\

Ejecución:
    DaVinci Resolve > Workspace > Scripts > DaVinciCodeStudio
"""

import sys
import os
import io
import traceback

# ============================================================
# CONEXIÓN CON DAVINCI RESOLVE
# ============================================================
try:
    ui = fusion.UIManager
    disp = bmd.UIDispatcher(ui)
except NameError:
    print("=" * 55)
    print("  DaVinci Code Studio v1.0 Beta")
    print("=" * 55)
    print()
    print("  Este plugin debe ejecutarse DESDE DaVinci Resolve Studio.")
    print()
    print("  Instalacion:")
    print(r"     C:\ProgramData\Blackmagic Design\DaVinci Resolve\Fusion\Scripts\Utility")
    print()
    print("  Ejecucion: Workspace > Scripts > DaVinciCodeStudio")
    print("=" * 55)
    raise SystemExit(1)

# Objetos de Resolve
resolve = bmd.scriptapp("Resolve")
pm = resolve.GetProjectManager() if resolve else None
project = pm.GetCurrentProject() if pm else None
project_name = project.GetName() if project else "Sin proyecto"
tl = project.GetCurrentTimeline() if project else None
timeline_name = tl.GetName() if tl else "Sin timeline"

# Directorio del plugin
PLUGIN_DIR = os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"),
                          "Blackmagic Design", "DaVinci Resolve",
                          "Fusion", "Scripts", "Utility")

# ============================================================
# PROPORCIONES (basadas en el mockup con acotaciones)
# ============================================================
# Ventana total: 954 x 578 px aprox
# Consola: ~75% del alto disponible
# Input + botones: ~15% del alto
# Status: ~5% (una sola línea compacta)
# Círculos: ~80px de diámetro

WIN_W = 620
WIN_H = 380
CIRCLE_SIZE = 52
CIRCLE_RADIUS = CIRCLE_SIZE // 2
BTN_RUN_H = 46
BTN_W = 50
INPUT_H = 46

# ============================================================
# COLORES Y ESTILOS
# ============================================================
# Fondo ventana: casi negro
# Paneles (consola, input, círculos): #1f1f1f
# Texto consola: verde suave
# Botones: azul DaVinci

STYLE_WINDOW = """
    QWidget {
        background-color: #141414;
        color: #c8c8c8;
        font-family: 'Segoe UI', 'Consolas', sans-serif;
        font-size: 11px;
    }
"""

STYLE_CONSOLE = """
    QTextEdit {
        background-color: #1f1f1f;
        color: #a0cca0;
        border: none;
        border-radius: 12px;
        padding: 14px;
        font-family: 'Consolas', 'Courier New', monospace;
        font-size: 11px;
        selection-background-color: #0078d7;
    }
"""

STYLE_INPUT = """
    QTextEdit {
        background-color: #1f1f1f;
        color: #d0d0d0;
        border: none;
        border-radius: 10px;
        padding: 10px 14px;
        font-family: 'Consolas', 'Courier New', monospace;
        font-size: 11px;
        selection-background-color: #0078d7;
    }
"""

STYLE_BTN_SAVE = """
    QPushButton {
        background-color: #0078d7;
        color: white;
        border: none;
        border-radius: 8px;
        font-size: 14px;
    }
    QPushButton:hover { background-color: #1a8fe8; }
    QPushButton:pressed { background-color: #005ea6; }
"""

STYLE_BTN_RUN = """
    QPushButton {
        background-color: #0078d7;
        color: white;
        border: none;
        border-radius: 8px;
        font-size: 22px;
    }
    QPushButton:hover { background-color: #1a8fe8; }
    QPushButton:pressed { background-color: #005ea6; }
"""

STYLE_CIRCLE = (
    "QPushButton {"
    "  background-color: #1f1f1f;"
    "  color: #d0d0d0;"
    "  border: none;"
    "  border-radius: " + str(CIRCLE_RADIUS) + "px;"
    "  font-size: 22px;"
    "}"
    "QPushButton:hover {"
    "  background-color: #0078d7;"
    "}"
    "QPushButton:pressed {"
    "  background-color: #005ea6;"
    "}"
)

STYLE_STATUS = "color: #444450; font-size: 10px; padding: 2px 6px 0px 6px;"

# ============================================================
# VENTANA PRINCIPAL
# ============================================================
win = disp.AddWindow(
    {
        "ID": "DCSWin",
        "WindowTitle": "DaVinci Code Studio",
        "Geometry": [200, 150, WIN_W, WIN_H],
        "StyleSheet": STYLE_WINDOW,
        "WindowFlags": {
            "Window": True,
            "WindowStaysOnTopHint": True,
        },
    },
    # ── Raíz ──
    ui.HGroup({"ID": "root", "Spacing": 10, "Weight": 1.0}, [

        # ═══════════════════════════════════════
        #  COLUMNA IZQUIERDA (consola + input)
        # ═══════════════════════════════════════
        ui.VGroup({"Spacing": 6, "Weight": 1.0}, [

            # ── Consola (ocupa todo el espacio disponible) ──
            ui.TextEdit({
                "ID": "Console",
                "ReadOnly": True,
                "StyleSheet": STYLE_CONSOLE,
                "Weight": 1.0,
            }),

            # ── Fila inferior: Input + Botón Ejecutar ──
            ui.HGroup({"Spacing": 6, "Weight": 0.0}, [

                # Campo de código
                ui.TextEdit({
                    "ID": "CodeInput",
                    "FixedHeight": INPUT_H,
                    "StyleSheet": STYLE_INPUT,
                    "Weight": 1.0,
                }),

                # Botón Ejecutar (ocupa todo el alto del input)
                ui.Button({
                    "ID": "RunBtn",
                    "Text": "\u25b6",
                    "FixedWidth": BTN_W,
                    "FixedHeight": INPUT_H,
                    "ToolTip": "Ejecutar",
                    "StyleSheet": STYLE_BTN_RUN,
                }),
            ]),

            # ── Barra de estado (compacta) ──
            ui.HGroup({"Spacing": 0, "Weight": 0.0}, [
                ui.Label({
                    "ID": "StatusGreen",
                    "Text": "Conectado",
                    "FixedHeight": 18,
                    "StyleSheet": "color: #4CAF50; font-size: 10px; padding: 2px 0px 0px 6px;",
                }),
                ui.Label({
                    "ID": "StatusBar",
                    "Text": "",
                    "FixedHeight": 18,
                    "StyleSheet": STYLE_STATUS,
                }),
            ]),
        ]),

        # ═══════════════════════════════════════
        #  COLUMNA DERECHA (galería de herramientas)
        # ═══════════════════════════════════════
        ui.VGroup({"Spacing": 16, "Weight": 0.0}, [

            # Espacio flexible arriba para centrar verticalmente
            ui.VGap(0, 1.0),

            # Botón: Eliminar Silencios
            ui.Button({
                "ID": "BtnJumpCut",
                "Text": "\u2702",
                "FixedWidth": CIRCLE_SIZE,
                "FixedHeight": CIRCLE_SIZE,
                "ToolTip": "Eliminar Silencios",
                "StyleSheet": STYLE_CIRCLE,
            }),

            # Botón: Separar Locutores
            ui.Button({
                "ID": "BtnDiarize",
                "Text": "\U0001f3a4",
                "FixedWidth": CIRCLE_SIZE,
                "FixedHeight": CIRCLE_SIZE,
                "ToolTip": "Separar Locutores (IA)",
                "StyleSheet": STYLE_CIRCLE,
            }),

            # Espacio flexible abajo para centrar verticalmente
            ui.VGap(0, 1.0),
        ]),
    ]),
)

# ============================================================
# FUNCIONES
# ============================================================
itm = win.GetItems()


def console_log(text):
    """Agregar texto a la consola"""
    current = itm["Console"].PlainText or ""
    nuevo = current + ("\n" if current else "") + str(text)
    itm["Console"].PlainText = nuevo


def execute_code(ev):
    """Ejecutar el código del campo de input"""
    code = itm["CodeInput"].PlainText
    if not code or not code.strip():
        console_log("\u26a0\ufe0f Escribe o pega un codigo primero.")
        return

    # Mostrar comando en consola
    console_log("\n>>> " + code.strip())

    # Limpiar el campo de input inmediatamente
    itm["CodeInput"].PlainText = ""

    # Redirigir stdout/stderr
    old_stdout = sys.stdout
    old_stderr = sys.stderr
    buffer = io.StringIO()
    sys.stdout = buffer
    sys.stderr = buffer

    # Contexto de ejecución
    exec_context = {
        "resolve": resolve,
        "project": project,
        "project_manager": pm,
        "timeline": project.GetCurrentTimeline() if project else None,
        "fusion": fusion,
        "bmd": bmd,
        "__builtins__": __builtins__,
    }

    original_dir = os.getcwd()

    try:
        os.chdir(PLUGIN_DIR)
        exec(code, exec_context)

        output = buffer.getvalue()
        if output and output.strip():
            console_log(output.rstrip())
        else:
            console_log("\u2705 Ejecutado correctamente.")
    except Exception:
        output = buffer.getvalue()
        if output and output.strip():
            console_log(output.rstrip())
        console_log("\u274c Error:\n" + traceback.format_exc())
    finally:
        sys.stdout = old_stdout
        sys.stderr = old_stderr
        try:
            os.chdir(original_dir)
        except Exception:
            pass


def paste_jump_cutter(ev):
    itm["CodeInput"].PlainText = 'exec(open("auto_jump_cutter.py", encoding="utf-8").read())'
    console_log("\u2702\ufe0f  Jump Cutter cargado \u2192 Presiona \u25b6")


def paste_diarization(ev):
    itm["CodeInput"].PlainText = 'exec(open("auto_diarization.py", encoding="utf-8").read())'
    console_log("\U0001f3a4 Diarizacion IA cargada \u2192 Presiona \u25b6")


def save_code(ev):
    console_log("\U0001f516 Guardado \u2014 Proximamente con sistema de nube.")


def on_close(ev):
    disp.ExitLoop()


# ============================================================
# EVENTOS
# ============================================================
win.On.DCSWin.Close = on_close
win.On.RunBtn.Clicked = execute_code
win.On.BtnJumpCut.Clicked = paste_jump_cutter
win.On.BtnDiarize.Clicked = paste_diarization

# ============================================================
# ARRANQUE
# ============================================================
console_log("\u26a1 DaVinci Code Studio v1.0 Beta")
console_log("\u2500" * 42)
console_log("\u2705 Conectado a DaVinci Resolve")
console_log("\U0001f4c1 Proyecto: " + project_name)
console_log("\U0001f3ac Timeline: " + timeline_name)
console_log("\u2500" * 42)
console_log("Selecciona una herramienta o escribe codigo.\n")

# Status bar con "Conectado" en verde usando HTML
status_html = (
    '<span style="color: #4CAF50;">Conectado</span>'
    '<span style="color: #444450;"> | ' + project_name
    + ' | DaVinci Code Studio</span>'
)
itm["StatusBar"].Text = " | " + project_name + " | DaVinci Code Studio"

# Mostrar y correr
win.Show()
disp.RunLoop()
win.Hide()

