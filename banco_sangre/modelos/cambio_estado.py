from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class CambioEstado:
    fecha_hora: datetime
    unidad_id: str
    desde: str
    hacia: str
    motivo: str
    secuencia: int = 0
