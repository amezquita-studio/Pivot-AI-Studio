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
    # v1.1.0 (nov 2026): Gemini 2.5 ya no se habilita para cuentas nuevas; 3.8 Flash y 4 Argon son los estables
    "gemini": {"smart": "gemini-4-argon", "fast": "gemini-3.8-flash"},
    "claude": {"smart": "claude-sonnet-5-5", "fast": "claude-haiku-5-5"},  # Sonnet 4.5 se retira el 30 nov 2026
    "openai": {"smart": "gpt-4o", "fast": "gpt-4o-mini"},
}
LABELS = {"gemini": "Gemini", "claude": "Claude", "openai": "ChatGPT"}

# v1.1.0: más IAs por API compatible con OpenAI (chat completions). Si un modelo deja de existir,
# Pivot pide la lista de modelos al proveedor y elige uno solo (ver _discover_model).
# Cada una se configura en Ajustes API: llave {key}API, y opcionales {key}Model, {key}FastModel, {key}BaseURL.
COMPAT = {
    "deepseek":   {"label": "DeepSeek", "base": "https://api.deepseek.com", "smart": "deepseek-v4-pro", "fast": "deepseek-flash",
                   "prefer": ["pro", "chat", "v4"], "prefer_fast": ["flash", "chat"]},
    "grok":       {"label": "Grok (xAI)", "base": "https://api.x.ai/v1", "smart": "grok-4.7", "fast": "grok-4.7",
                   "prefer": ["grok-4", "grok"], "prefer_fast": ["fast", "mini", "grok"]},
    "mistral":    {"label": "Mistral", "base": "https://api.mistral.ai/v1", "smart": "mistral-large-latest", "fast": "mistral-small-latest",
                   "prefer": ["large-latest", "large", "medium"], "prefer_fast": ["small-latest", "small", "ministral"]},
    "groq":       {"label": "Groq", "base": "https://api.groq.com/openai/v1", "smart": "openai/gpt-oss-120b", "fast": "openai/gpt-oss-20b",
                   "prefer": ["120b", "70b", "versatile"], "prefer_fast": ["20b", "8b", "instant"]},
    "openrouter": {"label": "OpenRouter", "base": "https://openrouter.ai/api/v1", "smart": "openrouter/auto", "fast": "openrouter/auto",
                   "prefer": ["openrouter/auto"], "prefer_fast": ["openrouter/auto"]},
    "kimi":       {"label": "Kimi (Moonshot)", "base": "https://api.moonshot.ai/v1", "smart": "kimi-latest", "fast": "kimi-latest",
                   "prefer": ["kimi-k", "kimi-latest", "kimi"], "prefer_fast": ["kimi-latest", "kimi"]},
    "qwen":       {"label": "Qwen (Alibaba)", "base": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "smart": "qwen-max", "fast": "qwen-plus",
                   "prefer": ["max", "plus"], "prefer_fast": ["plus", "turbo", "flash"]},
    "ollama":     {"label": "Ollama (local)", "base": "http://localhost:11434/v1", "smart": "", "fast": "", "nokey": True,
                   "prefer": [], "prefer_fast": []},
    "custom":     {"label": "Otra IA", "base": "", "smart": "", "fast": "", "prefer": [], "prefer_fast": []},
}
for _k, _v in COMPAT.items():
    LABELS[_k] = _v["label"]

_claude_client = None
_notice_shown = False
_uploaded = []  # archivos subidos a Gemini en esta ejecución (se borran al terminar)
CLAUDE_FALLBACKS = ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"]
# Si un modelo deja de existir o no está habilitado para la cuenta, se prueba el siguiente
GEMINI_FALLBACKS = ["gemini-3.8-flash", "gemini-4-argon", "gemini-3.5-flash-lite", "gemini-3.1-pro-preview", "gemini-2.5-flash", "gemini-2.5-pro"]
OPENAI_FALLBACKS = ["gpt-4o", "gpt-4o-mini", "gpt-6.1-sol", "gpt-6-luna"]


def _model_unavailable(err):
    t = str(err).lower()
    return any(k in t for k in ("not found", "not_found", "404", "no longer available", "is not supported",
                                "deprecated", "does not exist", "model_not_found", "unknown model", "invalid model"))


def _cfg():
    try:
        with open(os.path.join(BASE_DIR, "config.json"), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def normalize(selected):
    s = (selected or os.getenv("PIVOT_MODEL") or "gemini").strip().lower()
    if s in COMPAT:
        return s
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
    cfg = _cfg()
    for k, v in COMPAT.items():
        if v.get("nokey"):
            if cfg.get(f"{k}Enabled"):
                out.append(k)
        elif (cfg.get(f"{k}API") or "").strip() and (v["base"] or (cfg.get(f"{k}BaseURL") or "").strip()):
            out.append(k)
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
    for p in ("gemini", "claude", "openai") + tuple(COMPAT):
        if p in av:
            if not _notice_shown:
                print(f"ℹ️ No hay llave de {LABELS[want]}; uso {LABELS[p]} para esta tarea.", flush=True)
                _notice_shown = True
            return p
    raise RuntimeError("No hay ninguna llave de IA configurada. Añade la de Gemini, Claude u OpenAI en Ajustes.")


def model_name(prov, task="smart"):
    cfg = _cfg()
    if prov in COMPAT:
        own = (cfg.get(f"{prov}FastModel") if task == "fast" else None) or cfg.get(f"{prov}Model")
        return (own or COMPAT[prov]["fast" if task == "fast" else "smart"] or "").strip()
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
        # v1.1.0: model_hint (p. ej. "gemini-2.5-pro" en módulos antiguos) solo elige rápido o inteligente;
        # el modelo real es el de config.json o el vigente por defecto
        cfg_model = _cfg().get("geminiFastModel" if task == "fast" else "geminiModel")
        first = cfg_model or model_name("gemini", task)
        kwargs = {"contents": contents}
        if config is not None:
            kwargs["config"] = config
        elif system:
            from google.genai import types
            kwargs["config"] = types.GenerateContentConfig(system_instruction=system)
        return await gemini_call(first, **kwargs)

    text = "\n\n".join(_to_text_parts(contents))
    if _wants_json(config):
        text += "\n\nIMPORTANTE: responde ÚNICAMENTE con JSON válido, sin markdown ni texto adicional."
    if prov == "claude":
        return _Reply(await _claude(text, system, model_name("claude", task), max_tokens))
    if prov in COMPAT:
        return _Reply(await _compat(prov, text, system, task, max_tokens))
    return _Reply(await _openai(text, system, model_name("openai", task), max_tokens))


async def _claude(text, system, model, max_tokens, content=None):
    global _claude_client
    import anthropic
    if _claude_client is None:
        _claude_client = anthropic.AsyncAnthropic(api_key=claude_key)
    # Sin streaming, la API de Anthropic rechaza peticiones con max_tokens muy alto
    kwargs = {"model": model, "max_tokens": min(int(max_tokens), 16000), "messages": [{"role": "user", "content": content or text}]}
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


async def gemini_call(first_model, **kwargs):
    """generate_content con el primer modelo que la cuenta tenga disponible."""
    last = None
    tried = []
    for m in [first_model] + [x for x in GEMINI_FALLBACKS if x != first_model]:
        tried.append(m)
        try:
            r = await gemini_client.aio.models.generate_content(model=m, **kwargs)
            if m != first_model:
                print(f"ℹ️ El modelo {first_model} no está disponible en tu cuenta de Gemini; usé {m}.", flush=True)
            return r
        except Exception as e:
            if not _model_unavailable(e):
                raise
            last = e
    raise RuntimeError(f"Ningún modelo de Gemini disponible en tu cuenta ({last})")


async def _openai(text, system, model, max_tokens, content=None):
    import asyncio
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": content or text}]
    last = None
    for m in [model] + [x for x in OPENAI_FALLBACKS if x != model]:
        # Los modelos o1/o3/o4/gpt-5/gpt-6 usan max_completion_tokens en lugar de max_tokens
        limit_key = "max_completion_tokens" if m.startswith(("o1", "o3", "o4", "gpt-5", "gpt-6")) else "max_tokens"
        kwargs = {"model": m, "messages": msgs, limit_key: min(int(max_tokens), 16000)}
        try:
            r = await asyncio.to_thread(openai_client.chat.completions.create, **kwargs)
        except Exception as e:
            if not _model_unavailable(e):
                raise
            last = e
            continue
        if m != model:
            print(f"ℹ️ El modelo {model} no está disponible en tu cuenta de OpenAI; usé {m}.", flush=True)
        return r.choices[0].message.content or ""
    raise RuntimeError(f"Ningún modelo de ChatGPT disponible en tu cuenta ({last})")

# ======================================================================== v1.1.0: IAs compatibles con OpenAI
_MODEL_CACHE = os.path.join(os.path.expanduser("~"), ".pivot", "models_cache.json")


def _compat_conf(prov):
    cfg = _cfg()
    base = (cfg.get(f"{prov}BaseURL") or COMPAT[prov]["base"] or "").strip().rstrip("/")
    key = (cfg.get(f"{prov}API") or "").strip()
    if not base:
        raise RuntimeError(f"Falta la dirección (URL) de {LABELS[prov]} en Ajustes API.")
    return base, key


def _headers(prov, key):
    h = {"Content-Type": "application/json"}
    if key:
        h["Authorization"] = f"Bearer {key}"
    if prov == "openrouter":
        h["HTTP-Referer"] = "https://pivotaistudio.com"
        h["X-Title"] = "Pivot AI Studio"
    return h


def _cache_get(prov, task):
    try:
        with open(_MODEL_CACHE, "r", encoding="utf-8") as f:
            return json.load(f).get(f"{prov}:{task}")
    except Exception:
        return None


def _cache_put(prov, task, model):
    try:
        data = {}
        if os.path.exists(_MODEL_CACHE):
            with open(_MODEL_CACHE, "r", encoding="utf-8") as f:
                data = json.load(f)
        data[f"{prov}:{task}"] = model
        os.makedirs(os.path.dirname(_MODEL_CACHE), exist_ok=True)
        with open(_MODEL_CACHE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass


async def list_models(prov):
    """Modelos que ofrece el proveedor (GET /models)."""
    import httpx
    base, key = _compat_conf(prov)
    async with httpx.AsyncClient(timeout=30.0) as c:
        r = await c.get(f"{base}/models", headers=_headers(prov, key))
    if r.status_code >= 400:
        raise RuntimeError(f"{LABELS[prov]} respondió {r.status_code} al pedir la lista de modelos")
    data = r.json()
    items = data.get("data") or data.get("models") or []
    ids = []
    for it in items:
        mid = it.get("id") or it.get("name") or it.get("model") if isinstance(it, dict) else str(it)
        if mid:
            ids.append(str(mid))
    skip = ("embed", "whisper", "tts", "audio", "image", "vision-preview", "moderation", "guard", "rerank", "ocr", "transcri")
    return [m for m in ids if not any(x in m.lower() for x in skip)]


async def _discover_model(prov, task):
    ids = await list_models(prov)
    if not ids:
        raise RuntimeError(f"{LABELS[prov]} no tiene modelos disponibles para tu llave")
    prefer = COMPAT[prov]["prefer_fast" if task == "fast" else "prefer"]
    for kw in prefer:
        for m in ids:
            if kw in m.lower():
                return m
    return ids[0]


async def _compat(prov, text, system, task, max_tokens):
    import httpx
    base, key = _compat_conf(prov)
    if not key and not COMPAT[prov].get("nokey"):
        raise RuntimeError(f"Falta tu llave de {LABELS[prov]} en Ajustes API.")
    cfgd = _cfg()
    own = (cfgd.get(f"{prov}FastModel") if task == "fast" else None) or cfgd.get(f"{prov}Model")
    model = (own or _cache_get(prov, task) or COMPAT[prov]["fast" if task == "fast" else "smart"] or "").strip()
    if not model:
        model = await _discover_model(prov, task)
        _cache_put(prov, task, model)
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": text}]

    async def call(m):
        body = {"model": m, "messages": msgs, "max_tokens": min(int(max_tokens), 16000), "stream": False}
        async with httpx.AsyncClient(timeout=600.0) as c:
            return await c.post(f"{base}/chat/completions", headers=_headers(prov, key), json=body)

    r = await call(model)
    if r.status_code in (400, 404) and "model" in r.text.lower():
        # El modelo ya no existe o cambió de nombre: se elige otro de la lista del proveedor
        new = await _discover_model(prov, task)
        if new and new != model:
            print(f"ℹ️ El modelo {model} no está disponible en {LABELS[prov]}; usé {new}.", flush=True)
            _cache_put(prov, task, new)
            model = new
            r = await call(model)
    if r.status_code == 401:
        raise RuntimeError(f"{LABELS[prov]} rechazó la llave (401). Revísala en Ajustes API.")
    if r.status_code == 402:
        raise RuntimeError(f"{LABELS[prov]}: sin saldo o créditos (402).")
    if r.status_code == 429:
        raise RuntimeError(f"{LABELS[prov]}: límite de uso alcanzado (429). Espera un momento.")
    if r.status_code >= 400:
        raise RuntimeError(f"{LABELS[prov]} respondió {r.status_code}: {r.text[:200]}")
    data = r.json()
    try:
        ch = data["choices"][0]
        msg = ch.get("message") or {}
        out = msg.get("content") or ""
        if isinstance(out, list):
            out = "".join(p.get("text", "") for p in out if isinstance(p, dict))
        if ch.get("finish_reason") == "length":
            print(f"⚠️ La respuesta de {LABELS[prov]} se cortó por largo; el resultado puede estar incompleto.", flush=True)
        return out
    except (KeyError, IndexError, TypeError):
        raise RuntimeError(f"{LABELS[prov]} devolvió una respuesta inesperada: {str(data)[:200]}")
