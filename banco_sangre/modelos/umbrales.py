from dataclasses import dataclass

from banco_sangre.modelos.grupo_sanguineo import GrupoSanguineo
from banco_sangre.modelos.unidad import Componente


@dataclass(frozen=True)
class Umbrales:
    stock_minimo_globulos_rojos: dict[GrupoSanguineo, int]
    dias_alerta_vencimiento: dict[Componente, int]
