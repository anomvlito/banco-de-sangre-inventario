from collections.abc import Mapping
from dataclasses import dataclass

from .componente import Componente
from .grupo import GrupoSanguineo


@dataclass(frozen=True)
class Umbrales:
    stock_minimo_globulos_rojos: Mapping[GrupoSanguineo, int]
    dias_alerta_vencimiento: Mapping[Componente, int]
