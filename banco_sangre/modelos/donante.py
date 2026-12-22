from dataclasses import dataclass
from datetime import date

from banco_sangre.modelos.grupo_sanguineo import GrupoSanguineo
from banco_sangre.parametros import DIAS_ENTRE_DONACIONES


@dataclass(frozen=True)
class Donante:
    donante_id: str
    grupo: GrupoSanguineo
    fecha_ultima_donacion: date
    diferido: bool

    def dias_sin_donar(self, hoy: date) -> int:
        return (hoy - self.fecha_ultima_donacion).days

    def elegible_en(self, hoy: date) -> bool:
        return not self.diferido and self.dias_sin_donar(hoy) >= DIAS_ENTRE_DONACIONES
