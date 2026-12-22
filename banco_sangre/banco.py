import math
import threading
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from datetime import date, datetime, timedelta

from banco_sangre.excepciones import (
    DatoInvalido, ReasignacionInvalida, SolicitudConflictiva, UnidadVencida,
)
from banco_sangre.modelos import (
    AlertaStock, Alertas, AlertaVencimiento, CambioEstado, Catalogo, Componente, Donante,
    Establecimiento, EstadoSolicitud, EstadoUnidad, GrupoSanguineo, RecomendacionPedido,
    ResultadoSolicitud, Solicitud, SugerenciaReasignacion, Umbrales, Unidad,
)
from banco_sangre.parametros import DIAS_RECOMENDACION, RESERVA_PARCIAL

ESTADOS_VIGENTES = (EstadoUnidad.DISPONIBLE, EstadoUnidad.RESERVADA)
ESTADOS_ASIGNADOS = (EstadoUnidad.RESERVADA, EstadoUnidad.TRANSFUNDIDA)


class BancoDeSangre:
    def __init__(
        self,
        unidades: Iterable[Unidad],
        solicitudes: Iterable[Solicitud],
        donantes: Iterable[Donante],
        establecimientos: Iterable[Establecimiento],
        umbrales: Umbrales,
        catalogos: dict[str, Catalogo],
    ) -> None:
        self._unidades = _indexar(unidades, lambda u: u.unidad_id, "unidad")
        self._donantes = _indexar(donantes, lambda d: d.donante_id, "donante")
        self._establecimientos = _indexar(
            establecimientos, lambda e: e.codigo_deis, "establecimiento")
        self._solicitudes = list(solicitudes)
        self.umbrales = umbrales
        self.catalogos = catalogos
        self._procesadas: dict[str, tuple[Solicitud, ResultadoSolicitud]] = {}
        self._candado = threading.Lock()

    @property
    def unidades(self) -> tuple[Unidad, ...]:
        return tuple(self._unidades.values())

    @property
    def solicitudes(self) -> tuple[Solicitud, ...]:
        return tuple(self._solicitudes)

    @property
    def donantes(self) -> tuple[Donante, ...]:
        return tuple(self._donantes.values())

    @property
    def establecimientos(self) -> tuple[Establecimiento, ...]:
        return tuple(self._establecimientos.values())

    def unidad(self, unidad_id: str) -> Unidad:
        try:
            return self._unidades[unidad_id]
        except KeyError:
            raise DatoInvalido(f"no existe la unidad {unidad_id}") from None

    def solicitar(self, solicitud: Solicitud, ahora: datetime) -> ResultadoSolicitud:
        with self._candado:
            self._liberar_reservas_expiradas(ahora)
            previa = self._procesadas.get(solicitud.request_id)
            if previa is not None:
                original, resultado = previa
                if not original.misma_peticion(solicitud):
                    raise SolicitudConflictiva(
                        f"{solicitud.request_id} ya se procesó con otro contenido")
                return self._resultado_vigente(resultado)

            resultado = self._reservar(solicitud, ahora)
            self._procesadas[solicitud.request_id] = (solicitud, resultado)
            return resultado

    def registrar_donacion(
        self, grupo: GrupoSanguineo, componente: Componente, fecha_extraccion: date, ahora: datetime,
    ) -> Unidad:
        with self._candado:
            if fecha_extraccion > ahora.date():
                raise DatoInvalido("la fecha de extracción no puede ser futura")
            unidad = Unidad(self._siguiente_unidad_id(), grupo, componente, fecha_extraccion)
            if unidad.vencida_en(ahora.date()):
                raise DatoInvalido(f"la unidad ya venció el {unidad.vence.isoformat()}")
            unidad.registrar_ingreso(ahora)
            self._unidades[unidad.unidad_id] = unidad
            return unidad

    def procesar_solicitudes(self) -> list[tuple[Solicitud, ResultadoSolicitud]]:
        return [(s, self.solicitar(s, s.fecha_hora)) for s in self._solicitudes]

    def transfundir(self, unidad_id: str, ahora: datetime) -> None:
        with self._candado:
            self._liberar_reservas_expiradas(ahora)
            unidad = self.unidad(unidad_id)
            if unidad.vencida_en(ahora.date()):
                if unidad.estado in ESTADOS_VIGENTES:
                    unidad.descartar(ahora, f"vencida el {unidad.vence.isoformat()}")
                raise UnidadVencida(f"{unidad_id} venció el {unidad.vence.isoformat()}")
            unidad.transfundir(ahora)

    def liberar_reservas_expiradas(self, ahora: datetime) -> list[Unidad]:
        with self._candado:
            return self._liberar_reservas_expiradas(ahora)

    def alertas(self, ahora: datetime) -> Alertas:
        with self._candado:
            self._liberar_reservas_expiradas(ahora)
            self._descartar_vencidas(ahora)
            hoy = ahora.date()
            por_vencer = []
            for unidad in self._unidades.values():
                limite = self.umbrales.dias_alerta_vencimiento.get(unidad.componente)
                dias = (unidad.vence - hoy).days
                if unidad.estado == EstadoUnidad.DISPONIBLE and limite is not None and dias <= limite:
                    por_vencer.append(AlertaVencimiento(
                        unidad.unidad_id, str(unidad.componente), unidad.grupo, unidad.vence, dias))
            stock = self.stock_disponible(hoy)
            stock_bajo = [
                AlertaStock(grupo, stock[grupo], minimo)
                for grupo, minimo in self.umbrales.stock_minimo_globulos_rojos.items()
                if stock[grupo] < minimo
            ]
            por_vencer.sort(key=lambda a: (a.vence, a.unidad_id))
            return Alertas(tuple(por_vencer), tuple(stock_bajo),
                           tuple(self._sugerencias_reasignacion(hoy)))

    def reasignar(self, unidad_actual_id: str, unidad_nueva_id: str, ahora: datetime) -> None:
        with self._candado:
            self._liberar_reservas_expiradas(ahora)
            actual = self.unidad(unidad_actual_id)
            nueva = self.unidad(unidad_nueva_id)
            if actual.estado != EstadoUnidad.RESERVADA or actual.reservada_para not in self._procesadas:
                raise ReasignacionInvalida(f"{unidad_actual_id} no tiene una reserva de este sistema")
            solicitud, resultado = self._procesadas[actual.reservada_para]
            receptor = solicitud.receptor
            if nueva.estado != EstadoUnidad.DISPONIBLE or nueva.componente != actual.componente:
                raise ReasignacionInvalida(f"{unidad_nueva_id} no está disponible")
            if not receptor.puede_recibir_de(nueva.grupo):
                raise ReasignacionInvalida(f"{unidad_nueva_id} no es compatible con {receptor}")
            if nueva.vencida_en(ahora.date()):
                raise ReasignacionInvalida(f"{unidad_nueva_id} está vencida")
            if receptor.nivel_preferencia(nueva.grupo) >= receptor.nivel_preferencia(actual.grupo):
                raise ReasignacionInvalida(
                    f"{unidad_nueva_id} no mejora el nivel de preferencia de {unidad_actual_id}")

            nueva.reservar(solicitud.request_id, ahora)
            actual.liberar(ahora, f"reasignada a {unidad_nueva_id} (mejor nivel R4)")
            unidades = tuple(unidad_nueva_id if u == unidad_actual_id else u for u in resultado.unidades)
            self._procesadas[solicitud.request_id] = (solicitud, replace(resultado, unidades=unidades))

    def _sugerencias_reasignacion(self, hoy: date) -> list[SugerenciaReasignacion]:
        disponibles = [
            u for u in self._unidades.values()
            if u.estado == EstadoUnidad.DISPONIBLE and not u.vencida_en(hoy)
        ]
        reservas = []
        for unidad in self._unidades.values():
            if unidad.estado == EstadoUnidad.RESERVADA and unidad.reservada_para in self._procesadas:
                receptor = self._procesadas[unidad.reservada_para][0].receptor
                reservas.append((receptor.nivel_preferencia(unidad.grupo), receptor, unidad))
        reservas.sort(key=lambda r: (-r[0], r[2].unidad_id))

        tomadas: set[str] = set()
        sugerencias = []
        for nivel_actual, receptor, unidad in reservas:
            alternativas = [
                d for d in disponibles
                if d.unidad_id not in tomadas
                and d.componente == unidad.componente
                and receptor.puede_recibir_de(d.grupo)
                and receptor.nivel_preferencia(d.grupo) < nivel_actual
            ]
            if not alternativas:
                continue
            mejor = min(alternativas, key=lambda d: (receptor.nivel_preferencia(d.grupo), d.vence))
            tomadas.add(mejor.unidad_id)
            sugerencias.append(SugerenciaReasignacion(
                unidad.reservada_para, receptor, unidad.unidad_id, unidad.grupo,
                mejor.unidad_id, mejor.grupo))
        return sugerencias

    def stock_disponible(self, hoy: date) -> Counter[GrupoSanguineo]:
        return Counter(
            u.grupo for u in self._unidades.values()
            if u.componente == Componente.GLOBULOS_ROJOS
            and u.estado == EstadoUnidad.DISPONIBLE
            and not u.vencida_en(hoy)
        )

    def donantes_elegibles(self, hoy: date, grupo: GrupoSanguineo | None = None) -> list[Donante]:
        elegibles = [
            d for d in self._donantes.values()
            if d.elegible_en(hoy) and (grupo is None or d.grupo == grupo)
        ]
        return sorted(elegibles, key=lambda d: (d.fecha_ultima_donacion, d.donante_id))

    def convocatoria(self, ahora: datetime) -> dict[GrupoSanguineo, list[Donante]]:
        return {
            alerta.grupo: self.donantes_elegibles(ahora.date(), alerta.grupo)
            for alerta in self.alertas(ahora).stock_bajo
        }

    def recomendacion_semanal(
        self, ahora: datetime, demanda_diaria: dict[GrupoSanguineo, float] | None = None,
    ) -> list[RecomendacionPedido]:
        if demanda_diaria is None:
            demanda_diaria = self.demanda_diaria_observada()
        hoy = ahora.date()
        fin_semana = hoy + timedelta(days=DIAS_RECOMENDACION)
        vigentes = Counter(
            u.grupo for u in self._unidades.values()
            if u.componente == Componente.GLOBULOS_ROJOS
            and u.estado == EstadoUnidad.DISPONIBLE
            and not u.vencida_en(fin_semana)
        )
        minimos = self.umbrales.stock_minimo_globulos_rojos
        grupos = list(minimos) + [g for g in demanda_diaria if g not in minimos]
        return [
            RecomendacionPedido(
                grupo,
                math.ceil(demanda_diaria.get(grupo, 0) * DIAS_RECOMENDACION),
                vigentes[grupo],
                minimos.get(grupo, 0),
            )
            for grupo in grupos
        ]

    def demanda_diaria_observada(self) -> dict[GrupoSanguineo, float]:
        consumo: Counter[GrupoSanguineo] = Counter()
        dias = set()
        for solicitud, resultado in self._procesadas.values():
            dias.add(solicitud.fecha_hora.date())
            for unidad_id in resultado.unidades:
                consumo[self._unidades[unidad_id].grupo] += 1
            consumo[solicitud.receptor] += resultado.faltan
        if not dias:
            return {}
        return {grupo: total / len(dias) for grupo, total in consumo.items()}

    def registro_de_cambios(self) -> list[CambioEstado]:
        cambios = [c for u in self._unidades.values() for c in u.historial]
        return sorted(cambios, key=lambda c: (c.fecha_hora, c.secuencia))

    def conteo_por_componente_y_estado(self) -> Counter[tuple[Componente, EstadoUnidad]]:
        return Counter((u.componente, u.estado) for u in self._unidades.values())

    def request_ids_repetidos(self) -> dict[str, int]:
        veces = Counter(s.request_id for s in self._solicitudes)
        return {request_id: n for request_id, n in veces.items() if n > 1}

    def _resultado_vigente(self, resultado: ResultadoSolicitud) -> ResultadoSolicitud:
        vigentes = tuple(
            unidad_id for unidad_id in resultado.unidades
            if self._unidades[unidad_id].reservada_para == resultado.request_id
            and self._unidades[unidad_id].estado in ESTADOS_ASIGNADOS
        )
        perdidas = [u for u in resultado.unidades if u not in vigentes]
        if not perdidas:
            return replace(resultado, repetida=True)
        return replace(
            resultado,
            estado=EstadoSolicitud.PARCIAL if vigentes else EstadoSolicitud.EXPIRADA,
            unidades=vigentes,
            faltan=resultado.faltan + len(perdidas),
            motivo=f"reserva sin efecto: {', '.join(perdidas)}",
            repetida=True,
        )

    def _reservar(self, solicitud: Solicitud, ahora: datetime) -> ResultadoSolicitud:
        if solicitud.componente != Componente.GLOBULOS_ROJOS:
            return ResultadoSolicitud(solicitud.request_id, EstadoSolicitud.RECHAZADA, (),
                                      faltan=solicitud.cantidad,
                                      motivo="componente fuera de alcance")
        candidatas = self._candidatas(solicitud, ahora)
        if not candidatas:
            return ResultadoSolicitud(solicitud.request_id, EstadoSolicitud.RECHAZADA, (),
                                      faltan=solicitud.cantidad, motivo="sin unidades compatibles")

        elegidas = candidatas[:solicitud.cantidad]
        faltan = solicitud.cantidad - len(elegidas)
        if faltan and not RESERVA_PARCIAL:
            return ResultadoSolicitud(solicitud.request_id, EstadoSolicitud.RECHAZADA, (),
                                      faltan=faltan, motivo=f"faltan {faltan} unidades")

        for unidad in elegidas:
            unidad.reservar(solicitud.request_id, ahora)
        estado = EstadoSolicitud.PARCIAL if faltan else EstadoSolicitud.RESERVADA
        motivo = f"faltan {faltan} unidades" if faltan else ""
        return ResultadoSolicitud(solicitud.request_id, estado,
                                  tuple(u.unidad_id for u in elegidas), faltan, motivo)

    def _candidatas(self, solicitud: Solicitud, ahora: datetime) -> list[Unidad]:
        hoy = ahora.date()
        receptor = solicitud.receptor
        candidatas = []
        for unidad in self._unidades.values():
            if (unidad.componente != solicitud.componente
                    or unidad.estado != EstadoUnidad.DISPONIBLE
                    or not receptor.puede_recibir_de(unidad.grupo)):
                continue
            if unidad.vencida_en(hoy):
                unidad.descartar(ahora, f"vencida el {unidad.vence.isoformat()}")
                continue
            candidatas.append(unidad)

        return sorted(candidatas, key=lambda u: (receptor.nivel_preferencia(u.grupo), u.vence))

    def _siguiente_unidad_id(self) -> str:
        numeros = [int(i.split("-")[1]) for i in self._unidades if i.split("-")[-1].isdigit()]
        return f"U-{max(numeros, default=1000) + 1}"

    def _liberar_reservas_expiradas(self, ahora: datetime) -> list[Unidad]:
        liberadas = [u for u in self._unidades.values() if u.reserva_expirada_en(ahora)]
        for unidad in liberadas:
            unidad.liberar(ahora, "reserva sin usar por 24 h")
        return liberadas

    def _descartar_vencidas(self, ahora: datetime) -> None:
        for unidad in self._unidades.values():
            if unidad.estado in ESTADOS_VIGENTES and unidad.vencida_en(ahora.date()):
                unidad.descartar(ahora, f"vencida el {unidad.vence.isoformat()}")


def _indexar(objetos, clave, tipo: str) -> dict:
    indice = {}
    for objeto in objetos:
        identificador = clave(objeto)
        if identificador in indice:
            raise DatoInvalido(f"{tipo} repetido: {identificador}")
        indice[identificador] = objeto
    return indice
