import random
from datetime import date, datetime, timedelta

import pytest
from conftest import VIDA_UTIL, crear_banco, crear_solicitud, crear_unidad, grupo

from banco_sangre.excepciones import ErrorBancoDeSangre
from banco_sangre.modelos import Componente

GRUPOS = ("O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+")
RECIBE = {
    "O-": ("O-",), "O+": ("O+", "O-"), "A-": ("A-", "O-"), "A+": ("A+", "A-", "O+", "O-"),
    "B-": ("B-", "O-"), "B+": ("B+", "B-", "O+", "O-"), "AB-": ("AB-", "A-", "B-", "O-"), "AB+": GRUPOS,
}
MINIMOS = {"O-": 2, "O+": 3, "A+": 2, "B-": 1}
DIAS_ALERTA = {"globulos_rojos": 3, "plaquetas": 1, "plasma": 3}
PASOS = (timedelta(minutes=1), timedelta(hours=1), timedelta(hours=6), timedelta(hours=12),
         timedelta(hours=23, minutes=59), timedelta(hours=24), timedelta(days=2))


def nivel(receptor, donante):
    if receptor == donante:
        return 0
    return 2 if donante == "O-" else 1


class Modelo:
    def __init__(self):
        self.unidades = {}
        self.solicitudes = {}

    def agregar(self, unidad_id, texto_grupo, componente, vence):
        self.unidades[unidad_id] = {"id": unidad_id, "grupo": texto_grupo, "componente": componente,
                                    "vence": vence, "estado": "disponible", "para": None, "desde": None}

    def evaluar(self, ahora):
        for u in self.unidades.values():
            if u["estado"] == "reservada" and ahora >= u["desde"] + timedelta(hours=24):
                u.update(estado="disponible", para=None, desde=None)
            if u["estado"] in ("disponible", "reservada") and u["vence"] <= ahora.date():
                u.update(estado="descartada", para=None, desde=None)

    def disponibles(self):
        return [u for u in self.unidades.values()
                if u["estado"] == "disponible" and u["componente"] == "globulos_rojos"]

    def solicitar(self, solicitud, ahora):
        self.evaluar(ahora)
        rid, receptor = solicitud.request_id, str(solicitud.receptor)
        if rid in self.solicitudes:
            asignadas = self.solicitudes[rid]["ids"]
            vigentes = {i for i in asignadas if self.unidades[i]["para"] == rid}
            if not asignadas:
                return "rechazada", vigentes
            if not vigentes:
                return "expirada", vigentes
        else:
            candidatas = [u for u in self.disponibles() if u["grupo"] in RECIBE[receptor]]
            if solicitud.componente != "globulos_rojos":
                candidatas = []
            candidatas.sort(key=lambda u: (nivel(receptor, u["grupo"]), u["vence"], len(u["id"]), u["id"]))
            elegidas = candidatas[:solicitud.cantidad]
            for u in elegidas:
                u.update(estado="reservada", para=rid, desde=ahora)
            vigentes = {u["id"] for u in elegidas}
            self.solicitudes[rid] = {"ids": set(vigentes), "receptor": receptor, "solicitud": solicitud}
            if not vigentes:
                return "rechazada", vigentes
        return "reservada" if len(vigentes) == solicitud.cantidad else "parcial", vigentes

    def puede_transfundir(self, unidad_id, ahora):
        self.evaluar(ahora)
        return self.unidades[unidad_id]["estado"] == "reservada"

    def puede_reasignar(self, actual, nueva, ahora):
        self.evaluar(ahora)
        vieja, otra = self.unidades[actual], self.unidades[nueva]
        if vieja["estado"] != "reservada" or otra not in self.disponibles():
            return False
        receptor = self.solicitudes[vieja["para"]]["receptor"]
        return otra["grupo"] in RECIBE[receptor] and nivel(receptor, otra["grupo"]) < nivel(receptor, vieja["grupo"])

    def reasignar(self, actual, nueva, ahora):
        vieja, otra = self.unidades[actual], self.unidades[nueva]
        ids = self.solicitudes[vieja["para"]]["ids"]
        otra.update(estado="reservada", para=vieja["para"], desde=ahora)
        vieja.update(estado="disponible", para=None, desde=None)
        ids.remove(actual)
        ids.add(nueva)


class Simulacion:
    def __init__(self, semilla):
        self.azar = random.Random(semilla)
        self.ahora = datetime(2026, 12, 16, 8, 0)
        self.modelo = Modelo()
        unidades = []
        for numero in range(1, 21):
            componente = self.azar.choices(tuple(VIDA_UTIL), weights=(8, 1, 1))[0]
            unidad = crear_unidad(f"U-{numero}", self.azar.choice(GRUPOS),
                                  self.ahora.date() + timedelta(days=self.azar.randint(-1, 5)), componente)
            unidades.append(unidad)
            self.modelo.agregar(unidad.unidad_id, str(unidad.grupo), componente, unidad.vence)
        self.banco = crear_banco(unidades, minimos=MINIMOS, dias=DIAS_ALERTA)

    def comparar(self):
        reales = {u.unidad_id: (str(u.estado), u.reservada_para, u.vence) for u in self.banco.unidades}
        assert reales == {i: (u["estado"], u["para"], u["vence"]) for i, u in self.modelo.unidades.items()}

    def intentar(self, permitido, operacion):
        if permitido:
            operacion()
        else:
            with pytest.raises(ErrorBancoDeSangre):
                operacion()

    def solicitar(self):
        componente = self.azar.choices(tuple(VIDA_UTIL), weights=(18, 1, 1))[0]
        solicitud = crear_solicitud(f"REQ-{len(self.modelo.solicitudes) + 1}", self.azar.choice(GRUPOS),
                                    self.azar.randint(1, 3), componente, self.ahora)
        self.enviar(solicitud, repetida=False)

    def reenviar(self):
        if self.modelo.solicitudes:
            previa = self.azar.choice(list(self.modelo.solicitudes.values()))
            self.enviar(previa["solicitud"], repetida=True)

    def enviar(self, solicitud, repetida):
        estado, vigentes = self.modelo.solicitar(solicitud, self.ahora)
        resultado = self.banco.solicitar(solicitud, self.ahora)
        assert (resultado.estado, set(resultado.unidades), resultado.repetida) == (estado, vigentes, repetida)
        assert len(resultado.unidades) + resultado.faltan == solicitud.cantidad

    def donar(self):
        texto, componente = self.azar.choice(GRUPOS), self.azar.choice(("globulos_rojos",) * 4 + ("plaquetas",))
        extraccion = self.ahora.date() - timedelta(days=self.azar.randint(0, VIDA_UTIL[componente] - 1))
        unidad = self.banco.registrar_donacion(grupo(texto), Componente(componente), extraccion, self.ahora)
        assert unidad.unidad_id not in self.modelo.unidades
        self.modelo.agregar(unidad.unidad_id, texto, componente, extraccion + timedelta(days=VIDA_UTIL[componente]))

    def transfundir(self):
        reservadas = [i for i, u in self.modelo.unidades.items() if u["estado"] == "reservada"]
        unidad_id = self.azar.choice(reservadas if reservadas and self.azar.random() < 0.7
                                     else list(self.modelo.unidades))
        permitido = self.modelo.puede_transfundir(unidad_id, self.ahora)
        self.intentar(permitido, lambda: self.banco.transfundir(unidad_id, self.ahora))
        if permitido:
            self.modelo.unidades[unidad_id].update(estado="transfundida")

    def alertar(self):
        self.modelo.evaluar(self.ahora)
        alertas = self.banco.alertas(self.ahora)
        limites = {i for i, u in self.modelo.unidades.items() if u["estado"] == "disponible"
                   and (u["vence"] - self.ahora.date()).days <= DIAS_ALERTA[u["componente"]]}
        assert {a.unidad_id for a in alertas.por_vencer} == limites
        libres = [u["grupo"] for u in self.modelo.disponibles()]
        assert {str(a.grupo): a.disponibles for a in alertas.stock_bajo} == {
            g: libres.count(g) for g, minimo in MINIMOS.items() if libres.count(g) < minimo}
        usadas = [s.unidad_sugerida for s in alertas.reasignaciones]
        assert len(set(usadas)) == len(usadas)
        posibles = any(self.modelo.puede_reasignar(a, u["id"], self.ahora)
                       for a in self.modelo.unidades for u in self.modelo.disponibles())
        assert bool(usadas) == posibles
        for s in alertas.reasignaciones:
            assert self.modelo.unidades[s.unidad_actual]["para"] == s.request_id
            assert self.modelo.puede_reasignar(s.unidad_actual, s.unidad_sugerida, self.ahora)

    def reasignar(self):
        sugerencias = self.banco.alertas(self.ahora).reasignaciones
        if sugerencias and self.azar.random() < 0.7:
            actual, nueva = sugerencias[0].unidad_actual, sugerencias[0].unidad_sugerida
        else:
            actual, nueva = self.azar.sample(list(self.modelo.unidades), 2)
        permitido = self.modelo.puede_reasignar(actual, nueva, self.ahora)
        self.intentar(permitido, lambda: self.banco.reasignar(actual, nueva, self.ahora))
        if permitido:
            self.modelo.reasignar(actual, nueva, self.ahora)

    def avanzar(self):
        self.ahora += self.azar.choice(PASOS)
        self.modelo.evaluar(self.ahora)
        self.banco.liberar_reservas_expiradas(self.ahora)

    def avanzar_sin_evaluar(self):
        self.ahora += self.azar.choice(PASOS)


@pytest.mark.parametrize("semilla", range(500))
def test_simulacion_las_reglas_se_cumplen_en_cualquier_orden(semilla):
    simulacion = Simulacion(semilla)
    acciones = (simulacion.solicitar, simulacion.reenviar, simulacion.donar, simulacion.transfundir,
                simulacion.alertar, simulacion.reasignar, simulacion.avanzar, simulacion.avanzar_sin_evaluar)
    for _ in range(40):
        simulacion.azar.choices(acciones, weights=(6, 3, 3, 3, 2, 2, 1, 1))[0]()
        simulacion.comparar()
    assert simulacion.banco.stock_disponible(date(2030, 1, 1)) == {grupo(g): 0 for g in GRUPOS}
