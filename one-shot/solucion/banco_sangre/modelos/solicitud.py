import re
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from ..excepciones import DatoInvalido
from .componente import Componente
from .grupo import GrupoSanguineo


class EstadoSolicitud(StrEnum):
    RESERVADA = "reservada"
    PARCIAL = "parcial"
    RECHAZADA = "rechazada"
    EXPIRADA = "expirada"


@dataclass(frozen=True)
class Solicitud:
    request_id: str
    establecimiento_deis: int
    paciente_id: str
    tipo_identificador: int
    receptor: GrupoSanguineo
    componente: Componente
    cantidad: int
    fecha_hora: datetime

    def __post_init__(self):
        if not re.fullmatch(r"REQ-[A-Z0-9]+", str(self.request_id)):
            raise DatoInvalido(f"request_id {self.request_id!r} no válido; use REQ- y letras mayúsculas o números")
        if not re.fullmatch(r"PAC-[0-9]+", str(self.paciente_id)):
            raise DatoInvalido(f"paciente_id {self.paciente_id!r} no válido; use PAC- y un número")
        if type(self.cantidad) is not int or self.cantidad < 1:
            raise DatoInvalido(f"cantidad {self.cantidad!r} no válida; use un entero de 1 o más")
        if not isinstance(self.receptor, GrupoSanguineo):
            raise DatoInvalido(f"receptor {self.receptor!r} no es un grupo sanguíneo")
        if not isinstance(self.componente, Componente):
            raise DatoInvalido(f"componente {self.componente!r} no válido")

    def mismo_contenido(self, otra):
        return replace(self, fecha_hora=otra.fecha_hora) == otra


@dataclass(frozen=True)
class ResultadoSolicitud:
    request_id: str
    estado: EstadoSolicitud
    unidades: tuple[str, ...]
    faltan: int = 0
    motivo: str = ""
    repetida: bool = False
