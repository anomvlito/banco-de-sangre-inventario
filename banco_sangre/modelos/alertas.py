from dataclasses import dataclass
from datetime import date

from banco_sangre.modelos.grupo_sanguineo import GrupoSanguineo


@dataclass(frozen=True)
class AlertaVencimiento:
    unidad_id: str
    componente: str
    grupo: GrupoSanguineo
    vence: date
    dias: int

    @property
    def mensaje(self) -> str:
        if self.dias == 0:
            return "vence hoy"
        return f"vence en {self.dias} {'día' if self.dias == 1 else 'días'}"


@dataclass(frozen=True)
class AlertaStock:
    grupo: GrupoSanguineo
    disponibles: int
    minimo: int

    @property
    def mensaje(self) -> str:
        return f"stock bajo: {self.disponibles} disponibles, mínimo {self.minimo}"


@dataclass(frozen=True)
class SugerenciaReasignacion:
    request_id: str
    receptor: GrupoSanguineo
    unidad_actual: str
    grupo_actual: GrupoSanguineo
    unidad_sugerida: str
    grupo_sugerido: GrupoSanguineo

    @property
    def mensaje(self) -> str:
        return (f"{self.request_id} ({self.receptor}) tiene {self.unidad_actual} {self.grupo_actual}; "
                f"hay {self.unidad_sugerida} {self.grupo_sugerido} compatible y preferida por R4")


@dataclass(frozen=True)
class Alertas:
    por_vencer: tuple[AlertaVencimiento, ...]
    stock_bajo: tuple[AlertaStock, ...]
    reasignaciones: tuple[SugerenciaReasignacion, ...] = ()


@dataclass(frozen=True)
class RecomendacionPedido:
    grupo: GrupoSanguineo
    demanda_semanal: int
    vigentes: int
    minimo: int

    @property
    def pedir(self) -> int:
        return max(0, self.minimo + self.demanda_semanal - self.vigentes)
