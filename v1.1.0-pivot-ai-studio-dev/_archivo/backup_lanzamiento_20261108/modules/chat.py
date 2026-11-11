# modules/chat.py — Chat general con IA (OpenAI / Gemini / Claude)
import sys
from modules.config import openai_client, gemini_client, claude_key  # noqa: F401

async def handle_chat(prompt, info, selected_model):
    """Envía el prompt al modelo de IA seleccionado y muestra la respuesta."""
    video_name = info.get('name', '') if info else ''
    if video_name:
        context_line = f"El usuario tiene un archivo de video llamado '{video_name}' importado y listo en su línea de tiempo."
    else:
        context_line = "El usuario está en Adobe Premiere Pro pero no tiene una secuencia activa en este momento."

    prompt_completo = f"""
    Eres Pivot AI, un editor de video autónomo integrado dentro de Adobe Premiere Pro, y un Asistente General inteligente.
    {context_line}
    
    Petición del usuario: "{prompt}"
    
    Instrucciones de Personalidad:
    1. Si el usuario pide editar el video o aplicar atajos, responde de manera amigable (en español) confirmando que prepararás las herramientas.
    2. Si el usuario te hace una pregunta general (ej: cómo está el clima, cuéntame un chiste, dame una receta, cómo funciona Premiere), ¡respóndele con naturalidad! Tienes permiso para hablar de cualquier tema y ayudarlo como lo haría ChatGPT o Gemini en la web.
    """
    
    # v1.1.0: una sola ruta para Gemini, Claude y ChatGPT (modules/llm.py)
    from modules import llm
    try:
        prov = llm.provider(selected_model)
    except RuntimeError as e:
        print(f"❌ {e}")
        sys.exit(1)
    print(f"🧠 Procesando con {llm.LABELS[prov]}...")
    try:
        response = await llm.generate(
            prompt_completo, selected=selected_model, task="smart",
            system="Eres Pivot AI, un editor de video AI premium integrado en Premiere Pro. Responde en español."
        )
        print(response.text)
    except Exception as e:
        print(f"❌ Error de {llm.LABELS[prov]}: {str(e)}")
