# modules/chat_actions.py: lo que se pide en el chat (o por voz) ejecuta la herramienta nueva (v1.1.0)
# - Silencios y Zooms se ejecutan directamente con los ajustes automáticos.
# - Las herramientas con formulario (Clips, Estructura, Estrategia, Kit, Crear Reel, Multicámara, Recursos)
#   se abren ya preparadas en el panel: "[OPEN_TOOL]" + JSON.
# - Importar pone los archivos adjuntos en el proyecto (y las imágenes en la línea de tiempo, en una pista vacía).
import json
import os

from modules.attachments import kind

LABELS = {"clips": "Clips IA", "estructura": "Estructura IA", "estrategia": "Estrategia IA", "kit": "Kit de Publicación",
          "crear_reel": "Crear Reel con IA", "multicam": "Multicámara IA", "recursos": "Recursos IA"}


def open_tool(tool, preset=None, text=""):
    print(f"🧭 Abro {LABELS.get(tool, tool)} con lo que pediste. Revisa las opciones y pulsa el botón para empezar.")
    print("[OPEN_TOOL]")
    print(json.dumps({"tool": tool, "preset": preset or {}, "text": text or ""}, ensure_ascii=False))


async def run_zooms_default(intent, selected):
    from modules import llm
    from modules.zooms import run_zooms
    cantidad = intent.get("cantidad") if intent.get("cantidad") in ("pocos", "normal", "muchos") else "normal"
    estilo = intent.get("estilo") if intent.get("estilo") in ("suave", "rapido", "corte", "mixto") else "mixto"
    opts = {"fuente": "ia" if llm.ready() else "voz", "cantidad": cantidad, "estilo": estilo, "intensidad": "auto",
            "centro": "centro", "efecto": "transformar", "reemplazar": True, "pistas": "1", "transcripcion": "auto"}
    print("ℹ️ Uso los ajustes automáticos. Para cambiarlos, abre el botón Zooms automáticos.")
    try:
        await run_zooms(opts, selected)
    except Exception as e:
        print(f"❌ Zooms automáticos: {e}")


async def import_files(paths, timeline):
    from modules.bridge import jsx_eval
    images = [p for p in paths if kind(p) == "image"]
    cfg = {"paths": [p.replace("\\", "/") for p in paths], "images": [os.path.basename(p) for p in images],
           "timeline": bool(timeline)}
    print(f"📥 Importando {len(paths)} archivo(s) a tu proyecto...")
    res = await jsx_eval(f"pivotImportFiles({json.dumps(json.dumps(cfg))})", timeout=180)
    if not isinstance(res, dict) or res.get("error"):
        err = res.get("error") if isinstance(res, dict) else str(res)[:200]
        print(f"❌ No pude importar: {err}")
        return
    msg = f"✅ {res.get('imported', 0)} archivo(s) en la carpeta \"Pivot - Archivos\" de tu proyecto."
    if res.get("placed"):
        msg += f" Puse {res['placed']} imagen(es) en la línea de tiempo, en la pista V{res.get('track')} donde está el cursor (sin tocar tus clips)."
    others = len(paths) - len(images)
    if timeline and others:
        msg += " Los videos y audios quedaron en el proyecto: arrástralos a la línea de tiempo donde los quieras (así no se pisa nada)."
    print(msg)


async def handle(intent, attachments, clean_text, selected):
    """True si la acción se atendió aquí. Las demás siguen el flujo normal de ai_editor."""
    a = intent.get("action")
    if a == "zooms":
        await run_zooms_default(intent, selected)
        return True
    if a == "importar":
        if not attachments:
            print("📎 Adjunta primero el archivo con los botones de imagen, video o archivo, y pídeme importarlo.")
            return True
        await import_files(attachments, intent.get("timeline"))
        return True
    if a == "clips":
        modo = intent.get("modo") if intent.get("modo") in ("reels", "hooks", "segmentos") else "reels"
        open_tool("clips", {"modo": modo, "cantidad": intent.get("count")})
        return True
    if a == "estrategia":
        modo = intent.get("modo") if intent.get("modo") in ("director", "retencion", "ideas", "gancho") else "director"
        open_tool("estrategia", {"modo": modo})
        return True
    if a in ("estructura", "kit", "multicam"):
        open_tool(a)
        return True
    if a == "crear_reel":
        open_tool("crear_reel", text=intent.get("tema") or clean_text)
        return True
    if a == "recursos":
        tipo = intent.get("tipo") if intent.get("tipo") in ("imagen", "video", "audio") else "imagen"
        open_tool("recursos", {"tipo": tipo}, text=intent.get("descripcion") or clean_text)
        return True
    return False
