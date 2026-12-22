from dataclasses import dataclass
from datetime import date

from .. import parametros
from .grupo import GrupoSanguineo


@dataclass(frozen=True)
class Donante:
    donante_id: str
    grupo: GrupoSanguineo
    fecha_ultima_donacion: date
    diferido: bool

    def elegible_en(self, hoy):
        dias = (hoy - self.fecha_ultima_donacion).days
        return not self.diferido and dias >= parametros.DIAS_ENTRE_DONACIONES
