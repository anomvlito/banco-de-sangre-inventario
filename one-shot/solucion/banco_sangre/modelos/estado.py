from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class EstadoUnidad(StrEnum):
    DISPONIBLE = "disponible"
    RESERVADA = "reservada"
    TRANSFUNDIDA = "transfundida"
    DESCARTADA = "descartada"


@dataclass(frozen=True)
class CambioEstado:
    fecha_hora: datetime
    unidad_id: str
    desde: EstadoUnidad
    hacia: EstadoUnidad
    motivo: str
    secuencia: int
