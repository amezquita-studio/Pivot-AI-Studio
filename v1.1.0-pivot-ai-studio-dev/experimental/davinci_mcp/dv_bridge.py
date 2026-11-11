# Archivo: dv_bridge.py
# Versión: Conexión Proactiva y Diagnóstico (Corregida para Resolve())
# Esta versión intenta forzar la carga de la API de DaVinci y detecta errores de configuración comunes.

import sys
import os
import platform
import ctypes
import io

# Forzar salida en utf-8 para evitar errores de consola en Windows (cp1252) con los emojis
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def force_windows_registry_hints():
    """
    Configura las variables de entorno necesarias para que fusionscript.dll
    se comunique con la instancia activa de DaVinci Resolve.
    """
    if platform.system() == "Windows":
        res_path = r"C:\Program Files\Blackmagic Design\DaVinci Resolve"
        # Añadir al PATH para que se encuentren las DLLs dependientes
        if res_path not in os.environ["PATH"]:
            os.environ["PATH"] = res_path + os.pathsep + os.environ.get("PATH", "")
        
        # Variables que definen dónde buscar la librería de scripting y la API
        script_api_path = os.path.expandvars(r"%PROGRAMDATA%\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting")
        os.environ["RESOLVE_SCRIPT_API"] = script_api_path
        os.environ["RESOLVE_SCRIPT_LIB"] = os.path.join(res_path, "fusionscript.dll")
        
        # Ruta de los módulos de Python de DaVinci
        module_path = os.path.join(script_api_path, "Modules")
        if os.path.exists(module_path) and module_path not in sys.path:
            sys.path.append(module_path)

def get_resolve_instance():
    """
    Intenta obtener la interfaz de Resolve probando varios métodos de importación y conexión.
    """
    print("--- Intentando conectar con DaVinci ---")
    
    # Método 1: Intentar importar DaVinciResolveScript (el wrapper estándar)
    try:
        import DaVinciResolveScript as dvr
        res = dvr.scriptapp("Resolve")
        if res: return res
    except Exception as e:
        print(f"Método 1 falló: {e}")

    # Método 2: Intentar cargar la librería dinámica (Desactivado porque puede causar crash crítico en versiones nuevas)
    try:
        pass
    except Exception as e:
        print(f"Método 2 falló: {e}")

    # Método 3: Intentar acceder a la variable global inyectada por el entorno de DaVinci
    try:
        import sys
        if 'bmd' in sys.modules:
            res = sys.modules['bmd'].scriptapp("Resolve")
            if res: return res
    except Exception as e:
        print(f"Método 3 falló: {e}")

    return None

def execute():
    print("--- Iniciando Proceso de Conexión con DaVinci Resolve ---")
    force_windows_registry_hints()
    
    resolve = get_resolve_instance()

    if not resolve:
        print("\n❌ NO SE PUDO ESTABLECER CONEXIÓN CON DA VINCI")
        print("-" * 50)
        print("El motor de scripting no responde. Esto suele ocurrir por:")
        print("\nACCIÓN REQUERIDA EN DAVINCI RESOLVE:")
        print("En la consola de DaVinci (Workspace -> Console -> Py3), asegúrate de")
        print("escribir el siguiente comando para probar si la API está viva:")
        print("   import sys")
        print("   print(bmd.scriptapp('Resolve'))")
        print("\nSi esto no devuelve <Remote Resolve...>, necesitas:")
        print("1. Ir a Preferencias de DaVinci -> Sistema -> General.")
        print("2. Activar 'External scripting using' en 'Local' o 'Network'.")
        print("3. Reiniciar DaVinci Resolve.")
        print("-" * 50)
        return

    # Obtener el gestor de proyectos y el proyecto actual
    pm = resolve.GetProjectManager()
    proj = pm.GetCurrentProject()
    
    print(f"✅ CONEXIÓN EXITOSA")
    if proj:
        print(f"Proyecto detectado: {proj.GetName()}")
    else:
        print("Conectado a DaVinci Resolve (Sin proyecto activo).")

    # Si hay argumentos, tratamos el primero como la ruta de un script a ejecutar
    if len(sys.argv) > 1:
        script_input = sys.argv[1]
        
        # Definimos un contexto global para el script del usuario
        context = {
            "resolve": resolve,
            "project_manager": pm,
            "project": proj,
            "fusion": resolve.Fusion(),
        }
        
        try:
            if os.path.exists(script_input):
                print(f"📄 Archivo recibido: {os.path.basename(script_input)}")
                with open(script_input, "r", encoding="utf-8") as f:
                    codigo = f.read()
                
                compiled_code = compile(codigo, script_input, 'exec')
                print(">> Ejecutando...\n")
                exec(compiled_code, context)
                print("\n✨ Ejecución completada con éxito.")
            else:
                print(f"💻 Ejecutando comando directo...")
                exec(script_input, context)
        except Exception as e:
            import traceback
            print(f"\n❌ ERROR EN EL SCRIPT DE PYTHON:")
            print("-" * 40)
            traceback.print_exc()
            print("-" * 40)
    else:
        # MODO INTERACTIVO (REPL): Si no hay argumentos, abrimos la consola viva.
        import code
        # Suprimido readline ya que en Windows no viene nativo y no es estrictamente necesario
        
        timeline = proj.GetCurrentTimeline() if proj else None
        context = {
            "resolve": resolve,
            "project_manager": pm,
            "project": proj,
            "timeline": timeline,
            "fusion": resolve.Fusion(),
        }
        
        banner = (
            "\n" + "="*60 + "\n"
            "   🛠️ MODO INTERACTIVO VIVO CON DAVINCI RESOLVE 🛠️\n"
            "="*60 + "\n"
            "Puedes enviar comandos a DaVinci directamente desde aquí.\n"
            "Variables globales listas para usarse:\n"
            " - resolve          (API Principal)\n"
            " - project          (Proyecto actual)\n"
            " - timeline         (Línea de tiempo actualmente abierta)\n\n"
            "Escribe salir() para terminar.\n"
            "------------------------------------------------------------"
        )
        
        # Pequeño truco para salir
        def salir():
            sys.exit(0)
        context["salir"] = salir
        
        code.interact(banner=banner, local=context, exitmsg="Conexión cerrada.")

if __name__ == "__main__":
    # Verificación de arquitectura (DaVinci es 64-bit)
    if sys.maxsize <= 2**32:
        print("❌ Error: Estás usando una versión de Python de 32 bits.")
        print("DaVinci Resolve requiere Python de 64 bits para funcionar.")
    else:
        execute()
