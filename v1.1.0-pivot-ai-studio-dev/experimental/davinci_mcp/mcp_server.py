from mcp.server.fastmcp import FastMCP
import httpx
import json

# Inicializamos el Servidor MCP
mcp = FastMCP("Premiere Code Studio")

BRIDGE_URL = "http://127.0.0.1:" + __import__("os").getenv("PIVOT_BRIDGE_PORT", "3200")
def _pivot_token():
    import os
    t = os.getenv("PIVOT_BRIDGE_TOKEN", "").strip()
    if t: return t
    try:
        return open(os.path.join(os.path.expanduser("~"), ".pivot", "bridge_token"), encoding="utf-8").read().strip()
    except OSError:
        return ""
PIVOT_HEADERS = {"X-Pivot-Token": _pivot_token()}

@mcp.tool()
async def ping_premiere() -> str:
    """
    Pings the Adobe Premiere Pro local bridge to verify if Premiere is open
    and the CEP extension is running.
    """
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(f"{BRIDGE_URL}/ping")
            return f"Exito: {response.text}"
    except Exception as e:
        return f"Error conectando a Premiere: {e} (Asegurate de que el panel este abierto)"

@mcp.tool()
async def execute_jsx(script: str) -> str:
    """
    Executes an ExtendScript (JSX) snippet directly inside Premiere Pro.
    Returns the stringified result of the execution.
    
    You can use this tool to control Premiere Pro programmatically.
    Example:
    execute_jsx("app.project.activeSequence.name")
    """
    try:
        # Envolvemos el script en la función safeExecute para no crashear la interfaz
        wrapper_script = (
            "try {"
            f"  var result = eval({json.dumps(script)});"
            "  if (typeof result === 'undefined') { 'Completado' } else if (typeof result === 'object') { JSON.stringify(result) } else { String(result) };"
            "} catch(e) { 'ERROR_JSX: ' + e.message; }"
        )

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(f"{BRIDGE_URL}/execute", headers=PIVOT_HEADERS, 
                json={"script": wrapper_script}
            )
            
            data = response.json()
            if "error" in data:
                return f"❌ Error de Premiere: {data['error']} - {data.get('result', '')}"
            
            return f"✅ {data.get('result', 'OK')}"
            
    except Exception as e:
        return f"❌ Error enviando script a Premiere: {str(e)}"

# Más adelante agregaremos las herramientas de Jump Cutter y Diarización aquí
from auto_jump_cutter import run_jump_cutter

@mcp.tool()
async def apply_jump_cuts(umbral_db: float = -10.0, min_silence: float = 0.5, padding_in_frames: int = 5, padding_out_frames: int = 8) -> str:
    """
    Analiza el primer clip de la pista V1 de la secuencia activa, 
    detecta los silencios usando Inteligencia Artificial (FFmpeg),
    y genera una nueva secuencia en Premiere con los cortes aplicados.
    
    Parametros:
    umbral_db: Nivel de ruido en decibeles bajo el cual se considera silencio (ej. -10.0)
    min_silence: Duración mínima en segundos para ser considerado silencio (ej. 0.5)
    padding_in_frames: Frames de respiro a dejar ANTES de que empiece a hablar.
    padding_out_frames: Frames de respiro a dejar DESPUÉS de que termina de hablar.
    """
    try:
        result = await run_jump_cutter(umbral_db, min_silence, padding_in_frames, padding_out_frames)
        return json.dumps(result, indent=2)
    except Exception as e:
        return f"Error aplicando jump cuts: {str(e)}"

from auto_diarization import run_diarization

@mcp.tool()
async def separate_speakers(padding_frames: int = 5) -> str:
    """
    Analiza el primer clip de la pista V1 de la secuencia activa,
    usa IA (Pyannote) para separar a los diferentes locutores y genera
    una nueva secuencia en Premiere ordenando los cortes e identificando
    quién habla en el nombre de cada clip.
    """
    try:
        result = await run_diarization(padding_frames)
        return json.dumps(result, indent=2)
    except Exception as e:
        return f"Error separando locutores: {str(e)}"

if __name__ == "__main__":
    # Inicia el ciclo del servidor MCP por Stdio (Standard Input/Output)
    mcp.run()

