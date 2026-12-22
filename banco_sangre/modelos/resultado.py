from dataclasses import dataclass
from enum import StrEnum


class EstadoSolicitud(StrEnum):
    RESERVADA = "reservada"
    PARCIAL = "parcial"
    RECHAZADA = "rechazada"
    EXPIRADA = "expirada"


@dataclass(frozen=True)
class ResultadoSolicitud:
    request_id: str
    estado: EstadoSolicitud
    unidades: tuple[str, ...]
    faltan: int = 0
    motivo: str = ""
    repetida: bool = False
