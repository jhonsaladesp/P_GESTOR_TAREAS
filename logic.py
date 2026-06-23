from datetime import datetime

def calcular_semaforo(fecha_str):
    if not fecha_str:
        return "grey" # Color neutral si no hay fecha

    try:
        # Convertimos el texto de la base de datos (AAAA-MM-DD) a fecha de Python
        fecha_limite = datetime.strptime(fecha_str, "%Y-%m-%d")
        hoy = datetime.now()
        dias_restantes = (fecha_limite - hoy).days

        # Lógica semafórica basada en urgencia
        if dias_restantes < 0:
            return "red"          # Vencido
        elif dias_restantes <= 1:
            return "orange800"    # Crítico (Hoy o mañana)
        elif dias_restantes <= 3:
            return "amber"        # Urgente
        elif dias_restantes <= 7:
            return "lightgreen"   # En tiempo
        else:
            return "blue"         # Futuro lejano
    except:
        return "white10" # Color de respaldo si el formato es incorrecto