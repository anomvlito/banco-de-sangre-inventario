import re
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta
from math import ceil
from threading import Lock

from . import parametros
from .excepciones import DatoInvalido, ReasignacionInvalida, SolicitudConflictiva, UnidadVencida
from .modelos import (
    GRUPOS,
    Alertas,
    AlertaStock,
    AlertaVencimiento,
    Componente,
    EstadoSolicitud,
    EstadoUnidad,
    RecomendacionGrupo,
    ResultadoSolicitud,
    SugerenciaReasignacion,
    Unidad,
)

SIN_COMPATIBLES = "sin unidades compatibles"
FUERA_DE_ALCANCE = "componente fuera de alcance"
INSUFICIENTES = "unidades compatibles insuficientes"
SIN_VIGENCIA = "la reserva ya no está vigente"


@dataclass
class _Atencion:
    solicitud: object
    unidades: list
    motivo: str


def _orden_id(identificador):
    return len(identificador), identificador


class BancoDeSangre:
    def __init__(self, unidades, solicitudes, donantes, establecimientos, umbrales, catalogos):
        self._unidades = {}
        for unidad in unidades:
            if unidad.unidad_id in self._unidades:
                raise DatoInvalido(f"unidad repetida {unidad.unidad_id}")
            self._unidades[unidad.unidad_id] = unidad
        self._cargadas = list(solicitudes)
        self._donantes = list(donantes)
        self._establecimientos = {e.codigo_deis: e for e in establecimientos}
        self._umbrales = umbrales
        self._catalogos = dict(catalogos)
        self._atenciones = {}
        self._candado = Lock()

    @property
    def unidades(self):
        with self._candado:
            return list(self._unidades.values())

    @property
    def solicitudes(self):
        with self._candado:
            conocidas = {s.request_id for s in self._cargadas}
            nuevas = [a.solicitud for r, a in self._atenciones.items() if r not in conocidas]
            return self._cargadas + nuevas

    @property
    def donantes(self):
        return list(self._donantes)

    @property
    def establecimientos(self):
        return list(self._establecimientos.values())

    @property
    def catalogos(self):
        return dict(self._catalogos)

    def unidad(self, unidad_id):
        with self._candado:
            return self._buscar(unidad_id)

    def solicitar(self, solicitud, ahora):
        with self._candado:
            return self._solicitar(solicitud, ahora)

    def procesar_solicitudes(self):
        with self._candado:
            procesadas = []
            for solicitud in sorted(self._cargadas, key=lambda s: s.fecha_hora):
                try:
                    resultado = self._solicitar(solicitud, solicitud.fecha_hora)
                except SolicitudConflictiva as error:
                    resultado = ResultadoSolicitud(solicitud.request_id, EstadoSolicitud.RECHAZADA, (),
                                                   solicitud.cantidad, str(error))
                procesadas.append((solicitud, resultado))
            return procesadas

    def registrar_donacion(self, grupo, componente, fecha_extraccion, ahora):
        with self._candado:
            if fecha_extraccion > ahora.date():
                raise DatoInvalido(f"la extracción {fecha_extraccion} es futura")
            numeros = [int(i[2:]) for i in self._unidades if re.fullmatch(r"U-[0-9]+", i)]
            unidad = Unidad(f"U-{max(numeros, default=0) + 1}", grupo, componente, fecha_extraccion)
            if unidad.vencida_en(ahora.date()):
                raise DatoInvalido(f"la donación extraída el {fecha_extraccion} venció el {unidad.vence}")
            self._unidades[unidad.unidad_id] = unidad
            return unidad

    def transfundir(self, unidad_id, ahora):
        with self._candado:
            unidad = self._buscar(unidad_id)
            vencida = unidad.en_inventario and unidad.vencida_en(ahora.date())
            self._actualizar(ahora)
            if vencida:
                raise UnidadVencida(f"la unidad {unidad_id} venció el {unidad.vence} y quedó descartada")
            unidad.transfundir(ahora)

    def liberar_reservas_expiradas(self, ahora):
        with self._candado:
            return self._actualizar(ahora)

    def alertas(self, ahora):
        with self._candado:
            self._actualizar(ahora)
            hoy = ahora.date()
            return Alertas(tuple(self._por_vencer(hoy)), tuple(self._stock_bajo(hoy)),
                           tuple(self._sugerir_reasignaciones()))

    def reasignar(self, unidad_actual, unidad_nueva, ahora):
        with self._candado:
            actual, nueva = self._buscar(unidad_actual), self._buscar(unidad_nueva)
            self._actualizar(ahora)
            atencion = self._atenciones.get(actual.reservada_para)
            if actual.estado != EstadoUnidad.RESERVADA or atencion is None:
                raise ReasignacionInvalida(f"la unidad {unidad_actual} no tiene una reserva vigente de una solicitud")
            if nueva.estado != EstadoUnidad.DISPONIBLE or nueva.componente != actual.componente:
                raise ReasignacionInvalida(f"la unidad {unidad_nueva} no está disponible para reasignar")
            receptor = atencion.solicitud.receptor
            if not self._mejora(receptor, actual, nueva):
                raise ReasignacionInvalida(
                    f"la unidad {unidad_nueva} no es compatible o no mejora la preferencia para {receptor}")
            nueva.reservar(atencion.solicitud.request_id, ahora)
            actual.liberar(ahora, f"reasignada a {unidad_nueva}")
            atencion.unidades[atencion.unidades.index(actual)] = nueva

    def stock_disponible(self, hoy):
        with self._candado:
            return self._stock(hoy)

    def donantes_elegibles(self, hoy, grupo=None):
        elegibles = [d for d in self._donantes if d.elegible_en(hoy) and grupo in (None, d.grupo)]
        return sorted(elegibles, key=lambda d: (d.fecha_ultima_donacion, _orden_id(d.donante_id)))

    def convocatoria(self, ahora):
        return {alerta.grupo: self.donantes_elegibles(ahora.date(), alerta.grupo)
                for alerta in self.alertas(ahora).stock_bajo}

    def recomendacion_semanal(self, ahora, demanda_diaria=None):
        with self._candado:
            self._actualizar(ahora)
            dias = parametros.DIAS_RECOMENDACION
            diaria = self._demanda_diaria() if demanda_diaria is None else demanda_diaria
            vigentes = self._stock(ahora.date() + timedelta(days=dias))
            recomendaciones = []
            for grupo in GRUPOS:
                demanda = ceil(diaria.get(grupo, 0) * dias)
                minimo = self._umbrales.stock_minimo_globulos_rojos.get(grupo, 0)
                pedir = max(0, minimo + demanda - vigentes[grupo])
                recomendaciones.append(RecomendacionGrupo(grupo, demanda, vigentes[grupo], minimo, pedir))
            return recomendaciones

    def registro_de_cambios(self):
        with self._candado:
            cambios = [cambio for unidad in self._unidades.values() for cambio in unidad.historial]
            return sorted(cambios, key=lambda c: (c.fecha_hora, c.secuencia))

    def _buscar(self, unidad_id):
        if unidad_id not in self._unidades:
            raise DatoInvalido(f"no existe la unidad {unidad_id}")
        return self._unidades[unidad_id]

    def _actualizar(self, ahora):
        liberadas = []
        for unidad in self._unidades.values():
            if unidad.reserva_expirada_en(ahora):
                unidad.liberar(ahora, "reserva sin usar por 24 horas")
                liberadas.append(unidad)
            if unidad.en_inventario and unidad.vencida_en(ahora.date()):
                unidad.descartar(ahora, f"vencida el {unidad.vence}")
        return liberadas

    def _solicitar(self, solicitud, ahora):
        previa = self._atenciones.get(solicitud.request_id)
        if previa is not None:
            if not previa.solicitud.mismo_contenido(solicitud):
                raise SolicitudConflictiva(f"{solicitud.request_id} ya se recibió con otro contenido")
            self._actualizar(ahora)
            return self._responder(previa, repetida=True)
        if self._establecimientos and solicitud.establecimiento_deis not in self._establecimientos:
            raise DatoInvalido(f"establecimiento {solicitud.establecimiento_deis!r} desconocido")
        self._actualizar(ahora)
        elegidas, motivo = self._elegir(solicitud)
        for unidad in elegidas:
            unidad.reservar(solicitud.request_id, ahora)
        atencion = _Atencion(solicitud, elegidas, motivo)
        self._atenciones[solicitud.request_id] = atencion
        return self._responder(atencion, repetida=False)

    def _elegir(self, solicitud):
        if solicitud.componente != Componente.GLOBULOS_ROJOS:
            return [], FUERA_DE_ALCANCE
        receptor = solicitud.receptor
        candidatas = sorted(
            (u for u in self._disponibles() if receptor.puede_recibir_de(u.grupo)),
            key=lambda u: self._preferencia(receptor, u))
        elegidas = candidatas[:solicitud.cantidad]
        if not elegidas:
            return [], SIN_COMPATIBLES
        if len(elegidas) == solicitud.cantidad:
            return elegidas, ""
        return (elegidas if parametros.RESERVA_PARCIAL else []), INSUFICIENTES

    def _responder(self, atencion, repetida):
        solicitud = atencion.solicitud
        if not atencion.unidades:
            return ResultadoSolicitud(solicitud.request_id, EstadoSolicitud.RECHAZADA, (),
                                      solicitud.cantidad, atencion.motivo, repetida)
        vigentes = tuple(
            u.unidad_id for u in atencion.unidades
            if u.reservada_para == solicitud.request_id
            and u.estado in (EstadoUnidad.RESERVADA, EstadoUnidad.TRANSFUNDIDA))
        faltan = solicitud.cantidad - len(vigentes)
        if not vigentes:
            estado, motivo = EstadoSolicitud.EXPIRADA, SIN_VIGENCIA
        elif faltan:
            estado = EstadoSolicitud.PARCIAL
            motivo = atencion.motivo or "parte de la reserva ya no está vigente"
        else:
            estado, motivo = EstadoSolicitud.RESERVADA, ""
        return ResultadoSolicitud(solicitud.request_id, estado, vigentes, faltan, motivo, repetida)

    def _disponibles(self):
        return [u for u in self._unidades.values()
                if u.estado == EstadoUnidad.DISPONIBLE and u.componente == Componente.GLOBULOS_ROJOS]

    def _preferencia(self, receptor, unidad):
        return receptor.nivel_preferencia(unidad.grupo), unidad.vence, _orden_id(unidad.unidad_id)

    def _mejora(self, receptor, actual, nueva):
        return (receptor.puede_recibir_de(nueva.grupo)
                and receptor.nivel_preferencia(nueva.grupo) < receptor.nivel_preferencia(actual.grupo))

    def _stock(self, dia):
        conteo = Counter(u.grupo for u in self._disponibles() if not u.vencida_en(dia))
        return {grupo: conteo[grupo] for grupo in GRUPOS}

    def _por_vencer(self, hoy):
        limites = self._umbrales.dias_alerta_vencimiento
        alertas = [
            AlertaVencimiento(u.unidad_id, u.grupo, u.componente, u.vence, (u.vence - hoy).days)
            for u in self._unidades.values()
            if u.estado == EstadoUnidad.DISPONIBLE and (u.vence - hoy).days <= limites.get(u.componente, -1)]
        return sorted(alertas, key=lambda a: (a.vence, _orden_id(a.unidad_id)))

    def _stock_bajo(self, hoy):
        stock = self._stock(hoy)
        minimos = self._umbrales.stock_minimo_globulos_rojos
        return [AlertaStock(grupo, stock[grupo], minimos[grupo])
                for grupo in GRUPOS if stock[grupo] < minimos.get(grupo, 0)]

    def _sugerir_reasignaciones(self):
        libres = self._disponibles()
        sugerencias = []
        for actual in self._unidades.values():
            atencion = self._atenciones.get(actual.reservada_para)
            if atencion is None or actual.estado != EstadoUnidad.RESERVADA:
                continue
            receptor = atencion.solicitud.receptor
            mejores = [u for u in libres if self._mejora(receptor, actual, u)]
            if mejores:
                elegida = min(mejores, key=lambda u: self._preferencia(receptor, u))
                libres.remove(elegida)
                sugerencias.append(SugerenciaReasignacion(
                    actual.reservada_para, actual.unidad_id, elegida.unidad_id))
        return sugerencias

    def _demanda_diaria(self):
        totales, dias = Counter(), set()
        for atencion in self._atenciones.values():
            solicitud = atencion.solicitud
            if solicitud.componente != Componente.GLOBULOS_ROJOS:
                continue
            dias.add(solicitud.fecha_hora.date())
            totales.update(u.grupo for u in atencion.unidades)
            totales[solicitud.receptor] += solicitud.cantidad - len(atencion.unidades)
        return {grupo: total / len(dias) for grupo, total in totales.items()}
