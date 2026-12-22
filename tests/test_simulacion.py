import math
import random
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import pytest

from banco_sangre.banco import BancoDeSangre
from banco_sangre.excepciones import ErrorBancoDeSangre
from banco_sangre.modelos import Componente, GrupoSanguineo, Umbrales, Unidad
from tests.conftest import AHORA, COMPATIBLES, solicitud

ESCENARIOS = 500
PASOS = 30
GRUPOS = list(COMPATIBLES)
MINIMO = 2
VIDA_UTIL = {Componente.GLOBULOS_ROJOS: 42, Componente.PLAQUETAS: 5, Componente.PLASMA: 365}
DIAS_ALERTA = {Componente.GLOBULOS_ROJOS: 3, Componente.PLAQUETAS: 1, Componente.PLASMA: 3}
PERMITIDAS = {
    ("ingreso", "disponible"), ("disponible", "reservada"), ("disponible", "descartada"),
    ("reservada", "transfundida"), ("reservada", "descartada"), ("reservada", "disponible"),
}


def _nivel(receptor, donante):
    return 0 if donante == receptor else 2 if donante == "O-" else 1


@dataclass
class Bolsa:
    grupo: str
    componente: Componente
    vence: date
    estado: str = "disponible"
    para: str | None = None
    desde: datetime | None = None

    def pasar_a(self, estado, para=None, desde=None):
        self.estado, self.para, self.desde = estado, para, desde


class Modelo:
    def __init__(self):
        self.bolsas = {}
        self.pedidos = {}
        self.asignadas = {}

    def agregar(self, unidad):
        self.bolsas[unidad.unidad_id] = Bolsa(
            str(unidad.grupo), unidad.componente,
            unidad.fecha_extraccion + timedelta(days=VIDA_UTIL[unidad.componente]))

    def actualizar(self, ahora):
        for bolsa in self.bolsas.values():
            if bolsa.estado == "reservada" and ahora >= bolsa.desde + timedelta(hours=24):
                bolsa.pasar_a("disponible")
            if bolsa.estado in ("disponible", "reservada") and bolsa.vence <= ahora.date():
                bolsa.pasar_a("descartada")

    def globulos_disponibles(self, dia):
        return {
            i: b for i, b in self.bolsas.items()
            if b.estado == "disponible" and b.componente == "globulos_rojos" and b.vence > dia
        }

    def reservar(self, pedido, ahora):
        receptor = str(pedido.receptor)
        compatibles = {
            i: b for i, b in self.globulos_disponibles(ahora.date()).items()
            if pedido.componente == "globulos_rojos" and b.grupo in COMPATIBLES[receptor]
        }
        orden = sorted(
            compatibles, key=lambda i: (_nivel(receptor, compatibles[i].grupo), compatibles[i].vence))
        elegidas = orden[:pedido.cantidad]
        for unidad_id in elegidas:
            self.bolsas[unidad_id].pasar_a("reservada", pedido.request_id, ahora)
        self.pedidos[pedido.request_id] = pedido
        self.asignadas[pedido.request_id] = elegidas

    def respuesta(self, request_id):
        asignadas = self.asignadas[request_id]
        vigentes = tuple(i for i in asignadas if self.bolsas[i].para == request_id)
        faltan = self.pedidos[request_id].cantidad - len(vigentes)
        if not asignadas:
            return "rechazada", vigentes, faltan
        if not vigentes:
            return "expirada", vigentes, faltan
        return "parcial" if faltan else "reservada", vigentes, faltan

    def se_puede_mejorar(self, actual, nueva):
        receptor = str(self.pedidos[self.bolsas[actual].para].receptor)
        grupo = self.bolsas[nueva].grupo
        return grupo in COMPATIBLES[receptor] and _nivel(receptor, grupo) < _nivel(receptor, self.bolsas[actual].grupo)

    def mejorables(self, ahora):
        libres = self.globulos_disponibles(ahora.date())
        return {
            i for i, b in self.bolsas.items()
            if b.estado == "reservada" and any(self.se_puede_mejorar(i, n) for n in libres)
        }

    def reasignar(self, actual, nueva, ahora):
        request_id = self.bolsas[actual].para
        self.bolsas[nueva].pasar_a("reservada", request_id, ahora)
        self.bolsas[actual].pasar_a("disponible")
        self.asignadas[request_id] = [nueva if i == actual else i for i in self.asignadas[request_id]]

    def por_pedir(self, ahora):
        consumo, dias = Counter(), set()
        for request_id, pedido in self.pedidos.items():
            if pedido.componente == "globulos_rojos":
                asignadas = self.asignadas[request_id]
                consumo.update(self.bolsas[i].grupo for i in asignadas)
                consumo[str(pedido.receptor)] += pedido.cantidad - len(asignadas)
                dias.add(pedido.fecha_hora.date())
        vigentes = Counter(b.grupo for b in self.globulos_disponibles(ahora.date() + timedelta(days=7)).values())
        return {
            g: max(0, MINIMO + math.ceil(consumo[g] / max(len(dias), 1) * 7) - vigentes[g]) for g in GRUPOS
        }


class Simulacion:
    def __init__(self, semilla):
        self.azar = random.Random(semilla)
        self.ahora = AHORA
        self.modelo = Modelo()
        unidades = [
            Unidad(f"U-{i}", self._grupo(), self._componente(),
                   AHORA.date() - timedelta(days=self.azar.randint(0, 45)))
            for i in range(1, self.azar.randint(1, 15) + 1)
        ]
        for unidad in unidades:
            self.modelo.agregar(unidad)
        self.iniciales = {u.unidad_id for u in unidades}
        minimos = {GrupoSanguineo.desde_texto(g): MINIMO for g in GRUPOS}
        self.banco = BancoDeSangre(unidades, [], [], [], Umbrales(minimos, DIAS_ALERTA), {})

    def _grupo(self):
        return GrupoSanguineo.desde_texto(self.azar.choice(GRUPOS))

    def _componente(self):
        return self.azar.choices(list(VIDA_UTIL), weights=(8, 1, 1))[0]

    def avanzar(self):
        self.ahora += timedelta(hours=self.azar.choice([0, 0, 1, 6, 24]))
        operaciones = (self.solicitar, self.reenviar, self.donar, self.transfundir,
                       self.alertar, self.reasignar, self.recomendar)
        self.azar.choices(operaciones, weights=(4, 2, 2, 2, 1, 2, 1))[0]()

    def solicitar(self):
        pedido = solicitud(f"REQ-{len(self.modelo.pedidos)}", str(self._grupo()), self.azar.randint(1, 4),
                           self.ahora, self._componente())
        self.modelo.actualizar(self.ahora)
        self.modelo.reservar(pedido, self.ahora)
        self._enviar(pedido, repetida=False)

    def reenviar(self):
        if self.modelo.pedidos:
            self.modelo.actualizar(self.ahora)
            self._enviar(self.azar.choice(list(self.modelo.pedidos.values())), repetida=True)

    def _enviar(self, pedido, repetida):
        resultado = self.banco.solicitar(pedido, self.ahora)
        assert resultado.repetida is repetida
        assert (resultado.estado, resultado.unidades, resultado.faltan) == self.modelo.respuesta(pedido.request_id)

    def donar(self):
        componente = self._componente()
        extraccion = self.ahora.date() - timedelta(days=self.azar.randrange(VIDA_UTIL[componente]))
        self.modelo.actualizar(self.ahora)
        self.modelo.agregar(self.banco.registrar_donacion(self._grupo(), componente, extraccion, self.ahora))

    def transfundir(self):
        self.modelo.actualizar(self.ahora)
        unidad_id = self.azar.choice(list(self.modelo.bolsas))
        bolsa = self.modelo.bolsas[unidad_id]
        if bolsa.estado == "reservada":
            self.banco.transfundir(unidad_id, self.ahora)
            bolsa.estado = "transfundida"
        else:
            with pytest.raises(ErrorBancoDeSangre):
                self.banco.transfundir(unidad_id, self.ahora)

    def alertar(self):
        self.modelo.actualizar(self.ahora)
        hoy = self.ahora.date()
        alertas = self.banco.alertas(self.ahora)
        stock = Counter(b.grupo for b in self.modelo.globulos_disponibles(hoy).values())
        assert {str(a.grupo): a.disponibles for a in alertas.stock_bajo} == {
            g: stock[g] for g in GRUPOS if stock[g] < MINIMO}
        assert {a.unidad_id for a in alertas.por_vencer} == {
            i for i, b in self.modelo.bolsas.items()
            if b.estado == "disponible" and (b.vence - hoy).days <= DIAS_ALERTA[b.componente]}

    def reasignar(self):
        self.modelo.actualizar(self.ahora)
        sugerencias = self.banco.alertas(self.ahora).reasignaciones
        mejorables = self.modelo.mejorables(self.ahora)
        assert {s.unidad_actual for s in sugerencias} <= mejorables
        assert bool(sugerencias) == bool(mejorables)
        for s in sugerencias:
            assert self.modelo.se_puede_mejorar(s.unidad_actual, s.unidad_sugerida)
            self.banco.reasignar(s.unidad_actual, s.unidad_sugerida, self.ahora)
            self.modelo.reasignar(s.unidad_actual, s.unidad_sugerida, self.ahora)

    def recomendar(self):
        self.modelo.actualizar(self.ahora)
        recomendacion = self.banco.recomendacion_semanal(self.ahora)
        assert {str(r.grupo): r.pedir for r in recomendacion} == self.modelo.por_pedir(self.ahora)

    def verificar_inventario(self):
        self.modelo.actualizar(self.ahora)
        self.banco.liberar_reservas_expiradas(self.ahora)
        assert {u.unidad_id: (u.estado, u.vence) for u in self.banco.unidades} == {
            i: (b.estado, b.vence) for i, b in self.modelo.bolsas.items()}
        for unidad_id, bolsa in self.modelo.bolsas.items():
            if bolsa.estado in ("reservada", "transfundida"):
                assert self.banco.unidad(unidad_id).reservada_para == bolsa.para

    def verificar_registro(self):
        for unidad in self.banco.unidades:
            estado = "disponible" if unidad.unidad_id in self.iniciales else "ingreso"
            for cambio in unidad.historial:
                assert cambio.desde == estado
                assert (cambio.desde, cambio.hacia) in PERMITIDAS
                estado = cambio.hacia
            assert estado == unidad.estado


@pytest.mark.parametrize("semilla", range(ESCENARIOS))
def test_simulacion_las_reglas_se_cumplen_en_cualquier_orden(semilla):
    simulacion = Simulacion(semilla)
    for paso in range(PASOS):
        simulacion.avanzar()
        if paso % 3 == 0:
            simulacion.verificar_inventario()
    simulacion.verificar_inventario()
    simulacion.verificar_registro()
