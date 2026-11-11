import json
from modules.config import openai_client, gemini_client  # noqa: F401

# v1.1.0: el chat entiende lo que pides y abre o ejecuta la herramienta nueva que corresponde.
ACTIONS = ("silencios", "zooms", "clips", "estructura", "estrategia", "kit", "crear_reel", "multicam",
           "recursos", "importar", "resumen", "mejores", "chat")


async def parse_intent(prompt: str, selected_model: str, attachments_desc: str = "") -> dict:
    """
    Devuelve {"action": ..., variables...}. Si no hay coincidencia o hay error, {"action": "chat", "prompt": prompt}.
    """
    system_prompt = """
Eres el Router Inteligente de Pivot AI para Premiere Pro.
El usuario escribe (o dicta por voz) en lenguaje natural. Extrae la intención y devuelve un objeto JSON estricto.

Acciones posibles (action):
- "silencios": eliminar pausas o silencios del video.
- "zooms": poner zooms automáticos / acercamientos en frases interesantes. Variables: "cantidad" ("pocos"|"normal"|"muchos"), "estilo" ("suave"|"rapido"|"corte"|"mixto").
- "clips": sacar reels/shorts/tiktoks, hooks o ganchos, o dividir el video en segmentos/partes. Variables: "modo" ("reels"|"hooks"|"segmentos"), "count" (entero).
- "estructura": ordenar/estructurar el video (inicio, desarrollo, cierre), quitar tomas repetidas y muletillas.
- "estrategia": estrategia de edición, retención, ideas para YouTube o mejorar el gancho. Variable "modo" ("director"|"retencion"|"ideas"|"gancho").
- "kit": títulos, descripciones, hashtags, capítulos o textos para publicar en redes.
- "crear_reel": crear un reel/video nuevo con IA desde un tema o guion. Variable "tema" (texto del tema o guion).
- "multicam": editar multicámara / podcast con varias cámaras.
- "recursos": generar con IA una imagen, un video o una voz/audio. Variables: "tipo" ("imagen"|"video"|"audio"), "descripcion".
- "importar": importar/agregar los archivos adjuntos al proyecto o a la línea de tiempo. Variable "timeline" (true si pide ponerlos en la línea de tiempo).
- "resumen": resumen del video o de qué trata.
- "mejores": los mejores X segundos del video. Variable "count" (segundos).
- "chat": preguntas generales, pedir opinión o análisis de un archivo adjunto (describir una imagen, revisar un guion...), o cualquier cosa que no sea una de las anteriores.

Reglas:
- Devuelve ÚNICAMENTE el JSON sin markdown.
- Si hay archivos adjuntos y el usuario pregunta por ellos o pide analizarlos, es "chat" (salvo que pida importarlos).
- Si no está claro, devuelve {"action": "chat"}.

Ejemplos:
"quita los silencios" -> {"action": "silencios"}
"ponle zooms a las partes importantes" -> {"action": "zooms"}
"hazme muchos zooms rápidos" -> {"action": "zooms", "cantidad": "muchos", "estilo": "rapido"}
"crea 5 reels" -> {"action": "clips", "modo": "reels", "count": 5}
"saca los mejores ganchos" -> {"action": "clips", "modo": "hooks"}
"divide el video en 4 partes" -> {"action": "clips", "modo": "segmentos", "count": 4}
"estructura el video" -> {"action": "estructura"}
"dame ideas de videos para mi canal" -> {"action": "estrategia", "modo": "ideas"}
"escribe la descripción y hashtags para instagram" -> {"action": "kit"}
"haz un reel sobre 5 datos del océano" -> {"action": "crear_reel", "tema": "5 datos del océano"}
"genera una imagen de un atardecer en la playa" -> {"action": "recursos", "tipo": "imagen", "descripcion": "un atardecer en la playa"}
"agrega esta imagen a la línea de tiempo" -> {"action": "importar", "timeline": true}
"¿qué ves en esta imagen?" -> {"action": "chat"}
"cuéntame un chiste" -> {"action": "chat"}
"""
    try:
        from modules import llm
        from modules.utils import extract_json
        if not llm.ready():
            return {"action": "chat", "prompt": prompt}
        extra = f"\n(El usuario adjuntó: {attachments_desc})" if attachments_desc else ""
        response = await llm.generate(
            system_prompt + "\n\nUsuario: " + prompt + extra + "\n\nResponde solo con el objeto JSON.",
            selected=selected_model, task="fast",
            config={"response_mime_type": "application/json"} if llm.provider(selected_model) == "gemini" else None,
        )
        data = extract_json(response.text)
        if not isinstance(data, dict) or data.get("action") not in ACTIONS:
            return {"action": "chat", "prompt": prompt}
        data["prompt"] = prompt
        return data
    except Exception as e:
        print(f"ℹ️ No pude interpretar el pedido ({e}); respondo como chat.", flush=True)
        return {"action": "chat", "prompt": prompt}
