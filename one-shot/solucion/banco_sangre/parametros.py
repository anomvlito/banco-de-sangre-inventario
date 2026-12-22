from datetime import datetime, timedelta
from pathlib import Path

VIDA_UTIL_DIAS = {"globulos_rojos": 42, "plaquetas": 5, "plasma": 365}
SE_USA_EL_DIA_QUE_VENCE = False
RESERVA_PARCIAL = True
DURACION_RESERVA = timedelta(hours=24)
DIAS_ENTRE_DONACIONES = 90
DIAS_RECOMENDACION = 7
INICIO_RESERVAS_SIN_FECHA = datetime(2026, 12, 16, 0, 0)
AHORA_POR_DEFECTO = "2026-12-16 15:00"
CARPETA_DATOS = Path(__file__).resolve().parent.parent / "datos"
