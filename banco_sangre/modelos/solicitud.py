import re
from dataclasses import dataclass, replace
from datetime import datetime

from banco_sangre.excepciones import DatoInvalido
from banco_sangre.modelos.grupo_sanguineo import GrupoSanguineo
from banco_sangre.modelos.unidad import Componente
from banco_sangre.parametros import PATRON_PACIENTE_ID, PATRON_REQUEST_ID


def validar_request_id(texto: str) -> str:
    if not re.fullmatch(PATRON_REQUEST_ID, texto):
        raise DatoInvalido(f"request_id debe tener la forma REQ-XXXX, llegó {texto!r}")
    return texto


def validar_paciente_id(texto: str) -> str:
    if not re.fullmatch(PATRON_PACIENTE_ID, texto):
        raise DatoInvalido(
            f"paciente_id debe ser un seudónimo PAC-<número>, sin nombre ni RUT; llegó {texto!r}")
    return texto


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

    def __post_init__(self) -> None:
        validar_request_id(self.request_id)
        validar_paciente_id(self.paciente_id)
        if self.cantidad < 1:
            raise DatoInvalido(f"cantidad debe ser al menos 1, llegó {self.cantidad}")

    def misma_peticion(self, otra: "Solicitud") -> bool:
        return replace(self, fecha_hora=otra.fecha_hora) == otra
