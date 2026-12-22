from dataclasses import dataclass

from .grupo import GrupoSanguineo


@dataclass(frozen=True)
class RecomendacionGrupo:
    grupo: GrupoSanguineo
    demanda_semanal: int
    vigentes: int
    minimo: int
    pedir: int
