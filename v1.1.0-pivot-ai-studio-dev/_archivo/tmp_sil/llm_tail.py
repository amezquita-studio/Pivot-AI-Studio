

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
