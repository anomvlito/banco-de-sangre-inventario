from datetime import timedelta
from itertools import count

from .. import parametros
from ..excepciones import DatoInvalido, TransicionInvalida, UnidadVencida
from .estado import CambioEstado, EstadoUnidad

TRANSICIONES = {
    EstadoUnidad.DISPONIBLE: {EstadoUnidad.RESERVADA, EstadoUnidad.DESCARTADA},
    EstadoUnidad.RESERVADA: {EstadoUnidad.DISPONIBLE, EstadoUnidad.TRANSFUNDIDA, EstadoUnidad.DESCARTADA},
    EstadoUnidad.TRANSFUNDIDA: set(),
    EstadoUnidad.DESCARTADA: set(),
}
SECUENCIA = count(1)


class Unidad:
    def __init__(self, unidad_id, grupo, componente, fecha_extraccion,
                 estado=EstadoUnidad.DISPONIBLE, reservada_desde=None):
        if estado == EstadoUnidad.RESERVADA and reservada_desde is None:
            raise DatoInvalido(f"la unidad reservada {unidad_id} necesita la fecha de su reserva")
        self.unidad_id = unidad_id
        self.grupo = grupo
        self.componente = componente
        self.fecha_extraccion = fecha_extraccion
        self._estado = EstadoUnidad(estado)
        self._reservada_desde = reservada_desde
        self._reservada_para = None
        self._historial = []

    @property
    def estado(self):
        return self._estado

    @property
    def reservada_desde(self):
        return self._reservada_desde

    @property
    def reservada_para(self):
        return self._reservada_para

    @property
    def historial(self):
        return tuple(self._historial)

    @property
    def vence(self):
        return self.fecha_extraccion + timedelta(days=parametros.VIDA_UTIL_DIAS[self.componente])

    @property
    def en_inventario(self):
        return self._estado in (EstadoUnidad.DISPONIBLE, EstadoUnidad.RESERVADA)

    def vencida_en(self, hoy):
        if parametros.SE_USA_EL_DIA_QUE_VENCE:
            return hoy > self.vence
        return hoy >= self.vence

    def reserva_expirada_en(self, ahora):
        return (self._estado == EstadoUnidad.RESERVADA
                and ahora - self._reservada_desde >= parametros.DURACION_RESERVA)

    def reservar(self, request_id, ahora):
        self._rechazar_si_vencida(ahora)
        self._cambiar(EstadoUnidad.RESERVADA, ahora, f"reservada para {request_id}")
        self._reservada_para = request_id
        self._reservada_desde = ahora

    def liberar(self, ahora, motivo):
        if self._estado != EstadoUnidad.RESERVADA:
            raise TransicionInvalida(f"la unidad {self.unidad_id} está {self._estado} y no tiene reserva que liberar")
        self._cambiar(EstadoUnidad.DISPONIBLE, ahora, motivo)
        self._quitar_reserva()

    def transfundir(self, ahora):
        self._rechazar_si_vencida(ahora)
        if self.reserva_expirada_en(ahora):
            raise TransicionInvalida(f"la reserva de la unidad {self.unidad_id} ya expiró")
        self._cambiar(EstadoUnidad.TRANSFUNDIDA, ahora, "transfundida")

    def descartar(self, ahora, motivo):
        self._cambiar(EstadoUnidad.DESCARTADA, ahora, motivo)
        self._quitar_reserva()

    def _rechazar_si_vencida(self, ahora):
        if self.en_inventario and self.vencida_en(ahora.date()):
            self.descartar(ahora, f"vencida el {self.vence}")
            raise UnidadVencida(f"la unidad {self.unidad_id} venció el {self.vence} y quedó descartada")

    def _quitar_reserva(self):
        self._reservada_para = None
        self._reservada_desde = None

    def _cambiar(self, hacia, ahora, motivo):
        if hacia not in TRANSICIONES[self._estado]:
            raise TransicionInvalida(f"la unidad {self.unidad_id} no puede pasar de {self._estado} a {hacia}")
        self._historial.append(
            CambioEstado(ahora, self.unidad_id, self._estado, hacia, motivo, next(SECUENCIA)))
        self._estado = hacia
