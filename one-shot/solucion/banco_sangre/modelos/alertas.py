from dataclasses import dataclass
from datetime import date

from .componente import Componente
from .grupo import GrupoSanguineo


@dataclass(frozen=True)
class AlertaVencimiento:
    unidad_id: str
    grupo: GrupoSanguineo
    componente: Componente
    vence: date
    dias: int

    @property
    def mensaje(self):
        return f"vence en {self.dias} {'día' if self.dias == 1 else 'días'}"


@dataclass(frozen=True)
class AlertaStock:
    grupo: GrupoSanguineo
    disponibles: int
    minimo: int


@dataclass(frozen=True)
class SugerenciaReasignacion:
    request_id: str
    unidad_actual: str
    unidad_sugerida: str


@dataclass(frozen=True)
class Alertas:
    por_vencer: tuple[AlertaVencimiento, ...]
    stock_bajo: tuple[AlertaStock, ...]
    reasignaciones: tuple[SugerenciaReasignacion, ...]
