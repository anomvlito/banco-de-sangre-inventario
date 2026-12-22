from datetime import date, datetime, timedelta
from pathlib import Path

FECHA_REFERENCIA = date(2026, 12, 16)

CARPETA_DATOS = Path(__file__).resolve().parent.parent / "datos"

ARCHIVO_UNIDADES = "unidades.csv"
ARCHIVO_SOLICITUDES = "solicitudes.jsonl"
ARCHIVO_DONANTES = "donantes.csv"
ARCHIVO_ESTABLECIMIENTOS = "establecimientos.csv"
ARCHIVO_UMBRALES = "umbrales.json"

CARPETA_CATALOGOS = "codigos_n231"
ARCHIVOS_CATALOGOS = {
    "region": "region_v1.0.0.csv",
    "comuna": "comuna_v1.0.0.csv",
    "servicio_salud": "servicios_salud_v1.0.0.csv",
    "tipo_identificador": "tipo_identificador_v1.0.0.csv",
}

VIDA_UTIL_DIAS = {
    "globulos_rojos": 42,
    "plaquetas": 5,
    "plasma": 365,
}

FORMATO_FECHA_HORA = "%Y-%m-%d %H:%M"

SE_USA_EL_DIA_QUE_VENCE = False

RESERVA_PARCIAL = True

AHORA_REFERENCIA = datetime(2026, 12, 16, 15, 0)

INICIO_RESERVAS_SIN_FECHA = datetime(2026, 12, 16, 0, 0)

DURACION_RESERVA = timedelta(hours=24)

DIAS_ENTRE_DONACIONES = 90

DIAS_RECOMENDACION = 7

PATRON_REQUEST_ID = r"REQ-[A-Z0-9]+"

PATRON_PACIENTE_ID = r"PAC-[0-9]+"
