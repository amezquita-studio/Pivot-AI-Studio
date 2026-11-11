# modules/chat.py — Chat general con IA (Gemini, Claude, ChatGPT y más)
import sys
from modules.config import openai_client, gemini_client, claude_key  # noqa: F401

SYSTEM = ("Eres Pivot AI, un editor de video con IA integrado en Adobe Premiere Pro y un asistente general. "
          "Responde en el idioma del usuario (normalmente español), claro y conciso. "
          "Herramientas de Pivot que puedes recomendar: Eliminar Silencios, Zooms automáticos, Clips IA (reels, hooks, segmentos), "
          "Estructura IA, Estrategia IA, Kit de Publicación, Crear Reel con IA, Multicámara IA, Laboratorio IA y el Buscador de recursos.")


async def handle_chat(prompt, info, selected_model, attachments=None):
    """Envía el mensaje (y los archivos adjuntos, si hay) a la IA elegida y muestra la respuesta."""
    video_name = info.get('name', '') if info else ''
    if video_name:
        context_line = f"El usuario tiene un video llamado '{video_name}' en su línea de tiempo."
    else:
        context_line = "El usuario está en Adobe Premiere Pro."

    from modules import llm
    try:
        prov = llm.provider(selected_model)
    except RuntimeError as e:
        print(f"❌ {e}")
        sys.exit(1)
    print(f"🧠 Procesando con {llm.LABELS[prov]}...")
    try:
        if attachments:
            from modules.attachments import ask
            text = await ask(prompt, attachments, selected_model, SYSTEM + " " + context_line,
                             log=lambda m: print(m, flush=True))
        else:
            response = await llm.generate(
                f"{context_line}\n\nMensaje del usuario: {prompt}", selected=selected_model, task="smart", system=SYSTEM
            )
            text = response.text
        print(text)
    except Exception as e:
        print(f"❌ Error de {llm.LABELS.get(prov, prov)}: {str(e)}")
