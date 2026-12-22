import itertools
from datetime import date, datetime, timedelta
from enum import StrEnum

from banco_sangre.excepciones import TransicionInvalida
from banco_sangre.modelos.cambio_estado import CambioEstado
from banco_sangre.modelos.grupo_sanguineo import GrupoSanguineo
from banco_sangre.parametros import DURACION_RESERVA, SE_USA_EL_DIA_QUE_VENCE, VIDA_UTIL_DIAS


class Componente(StrEnum):
    GLOBULOS_ROJOS = "globulos_rojos"
    PLAQUETAS = "plaquetas"
    PLASMA = "plasma"

    @property
    def vida_util(self) -> timedelta:
        return timedelta(days=VIDA_UTIL_DIAS[self.value])


class EstadoUnidad(StrEnum):
    DISPONIBLE = "disponible"
    RESERVADA = "reservada"
    TRANSFUNDIDA = "transfundida"
    DESCARTADA = "descartada"


TRANSICIONES = {
    EstadoUnidad.DISPONIBLE: {EstadoUnidad.RESERVADA, EstadoUnidad.DESCARTADA},
    EstadoUnidad.RESERVADA: {
        EstadoUnidad.TRANSFUNDIDA, EstadoUnidad.DESCARTADA, EstadoUnidad.DISPONIBLE,
    },
}

_SECUENCIA_CAMBIOS = itertools.count(1)


class Unidad:
    def __init__(
        self,
        unidad_id: str,
        grupo: GrupoSanguineo,
        componente: Componente,
        fecha_extraccion: date,
        estado: EstadoUnidad = EstadoUnidad.DISPONIBLE,
        reservada_desde: datetime | None = None,
    ) -> None:
        self.unidad_id = unidad_id
        self.grupo = grupo
        self.componente = componente
        self.fecha_extraccion = fecha_extraccion
        self._estado = estado
        self._reservada_para: str | None = None
        self._reservada_desde = reservada_desde
        self._historial: list[CambioEstado] = []

    @property
    def estado(self) -> EstadoUnidad:
        return self._estado

    @property
    def reservada_para(self) -> str | None:
        return self._reservada_para

    @property
    def historial(self) -> tuple[CambioEstado, ...]:
        return tuple(self._historial)

    @property
    def vence(self) -> date:
        return self.fecha_extraccion + self.componente.vida_util

    def vencida_en(self, hoy: date) -> bool:
        if SE_USA_EL_DIA_QUE_VENCE:
            return hoy > self.vence
        return hoy >= self.vence

    def reserva_expirada_en(self, ahora: datetime) -> bool:
        return (
            self._estado == EstadoUnidad.RESERVADA
            and self._reservada_desde is not None
            and ahora - self._reservada_desde >= DURACION_RESERVA
        )

    def registrar_ingreso(self, ahora: datetime) -> None:
        self._historial.append(CambioEstado(ahora, self.unidad_id, "ingreso", str(self._estado),
                                            "donación registrada", next(_SECUENCIA_CAMBIOS)))

    def reservar(self, request_id: str, ahora: datetime) -> None:
        self._cambiar_estado(EstadoUnidad.RESERVADA, ahora, f"reserva {request_id}")
        self._reservada_para = request_id
        self._reservada_desde = ahora

    def liberar(self, ahora: datetime, motivo: str = "reserva liberada") -> None:
        self._cambiar_estado(EstadoUnidad.DISPONIBLE, ahora, motivo)
        self._reservada_para = None
        self._reservada_desde = None

    def transfundir(self, ahora: datetime) -> None:
        self._cambiar_estado(EstadoUnidad.TRANSFUNDIDA, ahora,
                             f"transfusión {self._reservada_para or ''}".strip())

    def descartar(self, ahora: datetime, motivo: str) -> None:
        self._cambiar_estado(EstadoUnidad.DESCARTADA, ahora, motivo)

    def _cambiar_estado(self, nuevo: EstadoUnidad, ahora: datetime, motivo: str) -> None:
        if nuevo not in TRANSICIONES.get(self._estado, set()):
            raise TransicionInvalida(
                f"{self.unidad_id}: no se puede pasar de {self._estado} a {nuevo}")
        self._historial.append(
            CambioEstado(ahora, self.unidad_id, str(self._estado), str(nuevo), motivo,
                         next(_SECUENCIA_CAMBIOS)))
        self._estado = nuevo

    def __repr__(self) -> str:
        return (
            f"Unidad({self.unidad_id}, {self.grupo}, {self.componente}, "
            f"vence={self.vence.isoformat()}, {self.estado})"
        )
