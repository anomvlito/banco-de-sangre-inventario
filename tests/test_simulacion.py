import random
from datetime import timedelta

import pytest

from banco_sangre.excepciones import ErrorBancoDeSangre
from banco_sangre.modelos import Componente, EstadoUnidad, GrupoSanguineo, Unidad
from tests.conftest import AHORA, COMPATIBLES, banco_con, solicitud

ESCENARIOS = 500
PASOS = 30
GRUPOS = list(COMPATIBLES)
PERMITIDAS = {
    ("ingreso", "disponible"), ("disponible", "reservada"), ("disponible", "descartada"),
    ("reservada", "transfundida"), ("reservada", "descartada"), ("reservada", "disponible"),
}


def _nivel(receptor, donante):
    return 0 if donante == receptor else 2 if donante == "O-" else 1


def _en_estado(banco, estado):
    return [u for u in banco.unidades if u.estado is estado]


def _solicitar_y_verificar(banco, pedido, ahora):
    banco.liberar_reservas_expiradas(ahora)
    receptor = str(pedido.receptor)
    utiles = {
        u.unidad_id: (_nivel(receptor, str(u.grupo)), u.vence)
        for u in _en_estado(banco, EstadoUnidad.DISPONIBLE)
        if str(u.grupo) in COMPATIBLES[receptor] and u.vence > ahora.date()
    }
    resultado = banco.solicitar(pedido, ahora)
    elegidas = [utiles[u] for u in resultado.unidades]
    assert elegidas == sorted(utiles.values())[:pedido.cantidad]
    assert resultado.faltan == pedido.cantidad - len(elegidas)
    assert all(banco.unidad(u).reservada_para == pedido.request_id for u in resultado.unidades)


def _reenviar_y_verificar(banco, pedido, ahora):
    banco.liberar_reservas_expiradas(ahora)
    antes = {u.unidad_id: (u.estado, u.reservada_para) for u in banco.unidades}
    resultado = banco.solicitar(pedido, ahora)
    assert resultado.repetida
    assert {u.unidad_id: (u.estado, u.reservada_para) for u in banco.unidades} == antes
    asignadas = {
        u.unidad_id for u in banco.unidades
        if u.reservada_para == pedido.request_id
        and u.estado in (EstadoUnidad.RESERVADA, EstadoUnidad.TRANSFUNDIDA)
    }
    assert set(resultado.unidades) == asignadas
    assert len(resultado.unidades) + resultado.faltan == pedido.cantidad


def _verificar_registro(banco, iniciales):
    for unidad in banco.unidades:
        estado = iniciales.get(unidad.unidad_id, "ingreso")
        for cambio in unidad.historial:
            assert cambio.desde == estado
            assert (cambio.desde, cambio.hacia) in PERMITIDAS
            if cambio.hacia in ("reservada", "transfundida"):
                assert cambio.fecha_hora.date() < unidad.vence
            estado = cambio.hacia
        assert estado == unidad.estado


def _verificar_reservas_de_menos_de_24_horas(banco, ahora):
    banco.liberar_reservas_expiradas(ahora)
    for unidad in _en_estado(banco, EstadoUnidad.RESERVADA):
        assert ahora - unidad.historial[-1].fecha_hora < timedelta(hours=24)


def _operar(banco, azar, pedidos, ahora):
    accion = azar.choice(["solicitar", "solicitar", "reenviar", "donar", "transfundir", "alertas", "reasignar"])
    if accion == "solicitar":
        pedido = solicitud(f"REQ-{len(pedidos)}", azar.choice(GRUPOS), azar.randint(1, 4), ahora)
        pedidos.append(pedido)
        _solicitar_y_verificar(banco, pedido, ahora)
    elif accion == "reenviar" and pedidos:
        _reenviar_y_verificar(banco, azar.choice(pedidos), ahora)
    elif accion == "donar":
        extraccion = ahora.date() - timedelta(days=azar.randint(0, 41))
        banco.registrar_donacion(GrupoSanguineo.desde_texto(azar.choice(GRUPOS)),
                                 Componente.GLOBULOS_ROJOS, extraccion, ahora)
    elif accion == "transfundir":
        try:
            banco.transfundir(azar.choice(banco.unidades).unidad_id, ahora)
        except ErrorBancoDeSangre:
            pass
    elif accion == "alertas":
        banco.alertas(ahora)
        vigentes = _en_estado(banco, EstadoUnidad.DISPONIBLE) + _en_estado(banco, EstadoUnidad.RESERVADA)
        assert all(u.vence > ahora.date() for u in vigentes)
    elif accion == "reasignar":
        for sugerencia in banco.alertas(ahora).reasignaciones:
            receptor = str(sugerencia.receptor)
            assert str(sugerencia.grupo_sugerido) in COMPATIBLES[receptor]
            assert _nivel(receptor, str(sugerencia.grupo_sugerido)) < _nivel(receptor, str(sugerencia.grupo_actual))
            banco.reasignar(sugerencia.unidad_actual, sugerencia.unidad_sugerida, ahora)
            assert banco.unidad(sugerencia.unidad_sugerida).reservada_para == sugerencia.request_id


@pytest.mark.parametrize("semilla", range(ESCENARIOS))
def test_simulacion_las_reglas_se_cumplen_en_cualquier_orden(semilla):
    azar = random.Random(semilla)
    ahora = AHORA
    unidades = [
        Unidad(f"U-{i}", GrupoSanguineo.desde_texto(azar.choice(GRUPOS)), Componente.GLOBULOS_ROJOS,
               ahora.date() - timedelta(days=azar.randint(0, 45)))
        for i in range(1, azar.randint(1, 15) + 1)
    ]
    banco = banco_con(unidades)
    iniciales = {u.unidad_id: "disponible" for u in unidades}
    pedidos = []
    for _ in range(PASOS):
        ahora += timedelta(hours=azar.choice([0, 0, 1, 6, 24]))
        _operar(banco, azar, pedidos, ahora)
        _verificar_reservas_de_menos_de_24_horas(banco, ahora)
        _verificar_registro(banco, iniciales)
    for pedido in pedidos:
        _reenviar_y_verificar(banco, pedido, ahora)
