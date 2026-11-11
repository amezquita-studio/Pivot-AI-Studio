# Archivo: test_davinci.py
# Este script está diseñado para ser ejecutado a través del entorno de Antigravity -> DaVinci

def saludar_davinci():
    # En entornos dinámicos (exec), es más seguro extraer las variables directamente de globals()
    globales = globals()
    
    if 'resolve' not in globales or not globales['resolve']:
        print("❌ Error: No se detectó la instancia de DaVinci Resolve.")
        print("Asegúrate de ejecutar este script mediante el comando 'DaVinci: Ejecutar Script' (Ctrl+Shift+R).")
        return

    # Extraemos el proyecto directamente de las variables inyectadas por el puente
    project = globales.get('project')

    if not project:
        print("⚠️ Conectado a DaVinci, pero no hay ningún proyecto abierto o activo.")
        return

    nombre_proyecto = project.GetName()
    print(f"--- Info desde DaVinci Code Studio ---")
    print(f"✅ Conectado exitosamente al proyecto: '{nombre_proyecto}'")
    
    timeline = project.GetCurrentTimeline()
    if timeline:
        print(f"🎬 Línea de tiempo activa: '{timeline.GetName()}'")
        print(f"🎞️ Número de pistas de video: {timeline.GetTrackCount('video')}")
    else:
        print("ℹ️ No hay ninguna línea de tiempo activa en la pestaña de Edición.")

# Ejecutamos la función
saludar_davinci()
