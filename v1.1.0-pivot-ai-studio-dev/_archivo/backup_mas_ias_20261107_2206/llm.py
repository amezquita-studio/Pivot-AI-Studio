# modules/llm.py: capa multi IA de Pivot (Gemini, Claude y ChatGPT)
#
# Todos los módulos piden texto a la IA a través de aquí, así cambiar de proveedor
# es elegirlo en el desplegable del panel. Reglas:
#  - El modelo elegido en el panel llega en la variable PIVOT_MODEL (ai_editor.py la fija).
#  - Si falta la llave de ese proveedor, se usa el siguiente disponible y se avisa.
#  - Claude y ChatGPT no "escuchan" audio: cuando un módulo sube audio, aquí se transcribe
#    palabra por palabra (modules/engine/transcript.py) y se envía la transcripción con
#    tiempos. Gemini sigue recibiendo el audio directamente.
#  - Generar imágenes, video y voz sigue siendo cosa de Gemini/OpenAI/ElevenLabs en sus módulos.
#
# Modelos por defecto (se pueden cambiar en config.json: claudeModel, geminiModel, openaiModel,
# y las versiones rápidas claudeFastModel, geminiFastModel, openaiFastModel).
import json
import os

from modules.config import BASE_DIR, gemini_client, openai_client, claude_key

DEFAULTS = {
    "gemini": {"smart": "gemini-2.5-pro", "fast": "gemini-2.5-flash"},
    "claude": {"smart": "claude-sonnet-5-5", "fast": "claude-haiku-5-5"},  # Sonnet 4.5 se retira el 30 nov 2026
    "openai": {"smart": "gpt-4o", "fast": "gpt-4o-mini"},
}
LABELS = {"gemini": "Gemini", "claude": "Claude", "openai": "ChatGPT"}

_claude_client = None
_notice_shown = False
_uploaded = []  # archivos subidos a Gemini en esta ejecución (se borran al terminar)
CLAUDE_FALLBACKS = ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"]


def _cfg():
    try:
        with open(os.path.join(BASE_DIR, "config.json"), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def normalize(selected):
    s = (selected or os.getenv("PIVOT_MODEL") or "gemini").strip().lower()
    if s in ("chatgpt", "gpt", "openai"):
        return "openai"
    if s.startswith("claude") or s == "anthropic":
        return "claude"
    return "gemini"


def available():
    out = []
    if gemini_client:
        out.append("gemini")
    if claude_key and claude_key != "tu_api_key_aqui":
        out.append("claude")
    if openai_client:
        out.append("openai")
    return out


def ready():
    return bool(available())


def provider(selected=None):
    """Proveedor efectivo: el elegido si tiene llave; si no, el primero disponible."""
    global _notice_shown
    want = normalize(selected)
    av = available()
    if want in av:
        return want
    for p in ("gemini", "claude", "openai"):
        if p in av:
            if not _notice_shown:
                print(f"ℹ️ No hay llave de {LABELS[want]}; uso {LABELS[p]} para esta tarea.", flush=True)
                _notice_shown = True
            return p
    raise RuntimeError("No hay ninguna llave de IA configurada. Añade la de Gemini, Claude u OpenAI en Ajustes.")


def model_name(prov, task="smart"):
    cfg = _cfg()
    key = {"gemini": "gemini", "claude": "claude", "openai": "openai"}[prov] + ("FastModel" if task == "fast" else "Model")
    return cfg.get(key) or DEFAULTS[prov][task]


class _Reply:
    def __init__(self, text):
        self.text = text or ""


class _State:
    def __init__(self, name):
        self.name = name


class LocalMedia:
    """Audio que se queda en el equipo (para Claude/ChatGPT se envía su transcripción)."""

    def __init__(self, path):
        self.path = path
        self.name = None
        self.state = _State("ACTIVE")


async def upload_media(path, selected=None):
    """Sube el audio a Gemini si es el proveedor; si no, lo deja local."""
    if provider(selected) == "gemini":
        f = await gemini_client.aio.files.upload(file=path)
        _uploaded.append(f)
        return f
    return LocalMedia(path)


async def delete_media(media):
    if isinstance(media, LocalMedia) or media is None or not gemini_client:
        return
    try:
        await gemini_client.aio.files.delete(name=media.name)
    except Exception:
        pass
    if media in _uploaded:
        _uploaded.remove(media)


async def cleanup_uploads():
    """Borra de Gemini los audios que se subieron en esta ejecución (lo llama ai_editor al final)."""
    for f in list(_uploaded):
        await delete_media(f)


def _fmt(t):
    m, s = divmod(max(0.0, float(t)), 60)
    return f"{int(m):02d}:{s:05.2f}"


def transcript_text(path):
    """Transcripción con tiempos por frase, relativa al inicio de `path`."""
    from modules.engine.transcript import get_words
    words, _engine = get_words(path, log=lambda m: print(m, flush=True))
    if not words:
        return "(El audio no contiene voz reconocible.)"
    lines, cur = [], []
    for w in words:
        if cur and (w["s"] - cur[-1]["e"] > 0.6 or len(cur) >= 14):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    body = "\n".join(f"[{_fmt(l[0]['s'])} - {_fmt(l[-1]['e'])}] " + " ".join(x["w"] for x in l) for l in lines)
    return ("TRANSCRIPCIÓN DEL AUDIO (tiempos en MM:SS.ss desde el inicio del audio; "
            "úsalos como si hubieras escuchado el audio):\n" + body)


def _wants_json(config):
    try:
        return getattr(config, "response_mime_type", None) == "application/json"
    except Exception:
        return False


def _to_text_parts(contents):
    if isinstance(contents, str):
        return [contents]
    parts = []
    for c in contents or []:
        if isinstance(c, str):
            parts.append(c)
        elif isinstance(c, LocalMedia):
            print("📝 Transcribiendo el audio para la IA...", flush=True)
            parts.append(transcript_text(c.path))
        else:
            raise RuntimeError("Este paso necesita Gemini (contenido que solo Gemini puede leer).")
    return parts


async def generate(contents, selected=None, task="fast", config=None, model_hint=None, system=None, max_tokens=8192):
    """Equivalente a gemini_client.aio.models.generate_content(...) para cualquier proveedor.

    Devuelve un objeto con .text. `model_hint` es el modelo de Gemini que pedía el módulo
    (se respeta si el proveedor es Gemini). `task`: "fast" o "smart".
    """
    prov = provider(selected)
    if model_hint and "pro" in str(model_hint):
        task = "smart"
    # Límite de salida pedido por el módulo (p. ej. max_output_tokens=16384 en Reels)
    wanted = getattr(config, "max_output_tokens", None) if config is not None and not isinstance(config, dict) else (config or {}).get("max_output_tokens")
    if wanted:
        max_tokens = max(max_tokens, int(wanted))
    if prov == "gemini":
        if any(isinstance(c, LocalMedia) for c in (contents if isinstance(contents, list) else [])):
            contents = _to_text_parts(contents)
        cfg_model = _cfg().get("geminiFastModel" if task == "fast" else "geminiModel")
        kwargs = {"model": cfg_model or model_hint or model_name("gemini", task), "contents": contents}
        if config is not None:
            kwargs["config"] = config
        elif system:
            from google.genai import types
            kwargs["config"] = types.GenerateContentConfig(system_instruction=system)
        return await gemini_client.aio.models.generate_content(**kwargs)

    text = "\n\n".join(_to_text_parts(contents))
    if _wants_json(config):
        text += "\n\nIMPORTANTE: responde ÚNICAMENTE con JSON válido, sin markdown ni texto adicional."
    if prov == "claude":
        return _Reply(await _claude(text, system, model_name("claude", task), max_tokens))
    return _Reply(await _openai(text, system, model_name("openai", task), max_tokens))


async def _claude(text, system, model, max_tokens):
    global _claude_client
    import anthropic
    if _claude_client is None:
        _claude_client = anthropic.AsyncAnthropic(api_key=claude_key)
    # Sin streaming, la API de Anthropic rechaza peticiones con max_tokens muy alto
    kwargs = {"model": model, "max_tokens": min(int(max_tokens), 16000), "messages": [{"role": "user", "content": text}]}
    if system:
        kwargs["system"] = system
    candidates = [model] + [m for m in CLAUDE_FALLBACKS if m != model]
    last = None
    for m in candidates:
        kwargs["model"] = m
        try:
            r = await _claude_client.messages.create(**kwargs)
            if m != model:
                print(f"ℹ️ El modelo {model} no está disponible; usé {m}.", flush=True)
            break
        except anthropic.NotFoundError as e:
            last = e
            continue
    else:
        raise RuntimeError(f"Ningún modelo de Claude disponible en tu cuenta ({last})")
    if getattr(r, "stop_reason", None) == "max_tokens":
        print("⚠️ La respuesta de Claude se cortó por largo; el resultado puede estar incompleto.", flush=True)
    return "".join(getattr(b, "text", "") for b in r.content)


async def _openai(text, system, model, max_tokens):
    import asyncio
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": text}]
    # Los modelos o1/o3/o4/gpt-5 usan max_completion_tokens en lugar de max_tokens
    limit_key = "max_completion_tokens" if model.startswith(("o1", "o3", "o4", "gpt-5")) else "max_tokens"
    kwargs = {"model": model, "messages": msgs, limit_key: min(int(max_tokens), 16000)}
    r = await asyncio.to_thread(openai_client.chat.completions.create, **kwargs)
    return r.choices[0].message.content or ""
