import json
from modules.config import openai_client, gemini_client

async def parse_intent(prompt: str, selected_model: str) -> dict:
    """
    Returns a dict matching one of the actions and its variables.
    If no match or error, returns {"action": "chat", "prompt": prompt}
    """
    system_prompt = """
Eres el Router Inteligente de Pivot AI para Premiere Pro.
El usuario ingresa un comando en lenguaje natural. Debes extraer la intención y devolver un objeto JSON estricto.

Posibles acciones (action):
1. "recursos": Para generar o buscar imágenes, audio, video.
2. "reels": Para extraer clips/reels cortos. Variables opcionales: "count" (entero), "method" ("text" o "audio").
3. "segmentos": Para dividir el video. Variables opcionales: "count" (entero), "method" ("text" o "audio").
4. "silencios": Para eliminar pausas o silencios.
5. "hooks": Para extraer ganchos. Variable opcional: "method" ("text" o "audio").
6. "contenido": Para crear publicaciones de redes. Variables opcionales: "method" ("text" o "audio"), "networks" (lista).
7. "estrategia_ia": Para ideas o estrategias para YouTube.
8. "mejores": Para extraer los mejores X segundos del video. Variables: "count" (segundos pedidos), "method" ("text" o "audio").
9. "resumen": Para hacer un resumen del video o decir de qué trata. Variable: "method" ("text" o "audio").
10. "estructura": Para estructurar o armar el video en introducción, desarrollo y conclusión usando la transcripción, eliminando tomas repetidas.
11. "chat": Si es una pregunta general ("cuéntame un chiste", "cómo estás") u otra cosa que no es un comando de edición.

Reglas:
- Devuelve ÚNICAMENTE el JSON sin markdown.
- Si el usuario menciona cantidades (ej. "crea 5 reels", "mejores 30 segundos"), agrega "count" con ese número.
- Para reels, segmentos, hooks, contenido, mejores, resumen: si dice "texto" o "transcripción", method="text". Si dice "audio", method="audio".
- Si no está claro, devuelve {"action": "chat"}

Ejemplos:
Usuario: "estructura el video" -> {"action": "estructura"}
Usuario: "organiza el video con la transcripcion" -> {"action": "estructura"}
Usuario: "extrae los mejores 40 segundo del video usando texto" -> {"action": "mejores", "count": 40, "method": "text"}
Usuario: "de que trata el video" -> {"action": "resumen"}
Usuario: "haz un resumen con audio" -> {"action": "resumen", "method": "audio"}
Usuario: "crea 5 reels" -> {"action": "reels", "count": 5}
Usuario: "divide el video en 4 partes con el audio" -> {"action": "segmentos", "count": 4, "method": "audio"}
Usuario: "crea el contenido para las redes" -> {"action": "contenido"}
Usuario: "cuéntame un chiste" -> {"action": "chat"}
"""
    # v1.1.0: ruteo con la IA elegida (Gemini, Claude o ChatGPT), en su versión rápida
    try:
        from modules import llm
        from modules.utils import extract_json
        if not llm.ready():
            return {"action": "chat", "prompt": prompt}
        response = await llm.generate(
            system_prompt + "\n\nUsuario: " + prompt + "\n\nResponde solo con el objeto JSON.",
            selected=selected_model, task="fast",
            config={"temperature": 0, "response_mime_type": "application/json"} if llm.provider(selected_model) == "gemini" else None,
        )
        data = extract_json(response.text)
        if not isinstance(data, dict) or "action" not in data:
            return {"action": "chat", "prompt": prompt}
        data["prompt"] = prompt
        return data
    except Exception as e:
        print(f"Error en intent_router: {e}")
        return {"action": "chat", "prompt": prompt}
