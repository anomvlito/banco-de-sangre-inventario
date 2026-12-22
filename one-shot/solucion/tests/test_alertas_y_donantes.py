from datetime import date, timedelta

import pytest
from conftest import AHORA, crear_banco, crear_solicitud, crear_unidad, grupo

from banco_sangre.excepciones import DatoInvalido
from banco_sangre.modelos import Componente, Donante

HOY = AHORA.date()


@pytest.mark.parametrize("componente, dias, alerta", [
    ("globulos_rojos", 3, True), ("globulos_rojos", 4, False), ("plasma", 3, True), ("plasma", 4, False),
    ("plaquetas", 1, True), ("plaquetas", 2, False)])
def test_r7_limites_de_alerta_por_vencer(componente, dias, alerta):
    banco = crear_banco([crear_unidad("U-1", "O+", HOY + timedelta(days=dias), componente)],
                        dias={"globulos_rojos": 3, "plasma": 3, "plaquetas": 1})
    mensajes = [a.mensaje for a in banco.alertas(AHORA).por_vencer]
    assert mensajes == ([f"vence en {dias} {'día' if dias == 1 else 'días'}"] if alerta else [])


@pytest.mark.parametrize("cantidad, alertas", [(1, [("O+", 1, 2)]), (2, [])])
def test_r7_alerta_stock_bajo_umbral(cantidad, alertas):
    unidades = [crear_unidad(f"U-{i}", "O+", "2026-12-30") for i in range(cantidad)]
    unidades += [crear_unidad("U-8", "O+", HOY), crear_unidad("U-9", "O+", "2026-12-20", "plaquetas")]
    banco = crear_banco(unidades, minimos={"O+": 2})
    assert [(str(a.grupo), a.disponibles, a.minimo) for a in banco.alertas(AHORA).stock_bajo] == alertas


def test_r7_las_alertas_liberan_y_descartan_antes_de_contar():
    banco = crear_banco([crear_unidad("U-1", "O+", "2026-12-30"), crear_unidad("U-2", "O+", "2026-12-17")],
                        minimos={"O+": 2})
    banco.solicitar(crear_solicitud("REQ-1", "O+", 2), AHORA)
    alerta, = banco.alertas(AHORA + timedelta(hours=24)).stock_bajo
    assert alerta.disponibles == 1
    assert [u.estado for u in banco.unidades] == ["disponible", "descartada"]


@pytest.mark.parametrize("dias, elegible", [(89, False), (90, True)])
def test_r8_limite_de_90_dias(dias, elegible):
    assert Donante("D-1", grupo("O-"), HOY - timedelta(days=dias), False).elegible_en(HOY) == elegible


def test_r8_diferido_no_es_elegible():
    fecha = HOY - timedelta(days=200)
    donantes = [Donante("D-1", grupo("O-"), fecha, True), Donante("D-2", grupo("O-"), fecha, False)]
    assert [d.donante_id for d in crear_banco(donantes=donantes).donantes_elegibles(HOY)] == ["D-2"]


def test_r8_convoca_solo_grupos_en_alerta_y_por_antiguedad():
    donantes = [Donante("D-1", grupo("O-"), HOY - timedelta(days=100), False),
                Donante("D-2", grupo("O-"), HOY - timedelta(days=300), False),
                Donante("D-3", grupo("A+"), HOY - timedelta(days=300), False)]
    convocatoria = crear_banco(donantes=donantes, minimos={"O-": 1, "A+": 0}).convocatoria(AHORA)
    assert {str(g): [d.donante_id for d in lista] for g, lista in convocatoria.items()} == {"O-": ["D-2", "D-1"]}


@pytest.mark.parametrize("extraccion", [HOY + timedelta(days=1), HOY - timedelta(days=42)])
def test_donacion_futura_o_vencida_se_rechaza(extraccion):
    banco = crear_banco()
    with pytest.raises(DatoInvalido):
        banco.registrar_donacion(grupo("O+"), Componente.GLOBULOS_ROJOS, extraccion, AHORA)
    assert banco.unidades == []


@pytest.mark.parametrize("componente, dias", [("globulos_rojos", 42), ("plaquetas", 5), ("plasma", 365)])
def test_r1_vida_util(componente, dias):
    unidad = crear_banco().registrar_donacion(grupo("O+"), Componente(componente), HOY, AHORA)
    assert unidad.vence == HOY + timedelta(days=dias)


def test_suma_recomendacion_semanal_cubre_demanda_y_minimo():
    unidades = [crear_unidad("U-1", "O+", "2026-12-30"), crear_unidad("U-2", "O+", "2026-12-23"),
                crear_unidad("U-3", "O+", "2026-12-24"), crear_unidad("U-4", "O-", "2026-12-30")]
    banco = crear_banco(unidades, minimos={"O+": 5, "A-": 1})
    banco.solicitar(crear_solicitud("REQ-1", "O-", 3), AHORA)
    filas = {str(r.grupo): r for r in banco.recomendacion_semanal(AHORA)}
    assert len(filas) == 8
    assert (filas["O-"].demanda_semanal, filas["O-"].vigentes, filas["O-"].pedir) == (21, 0, 21)
    assert (filas["O+"].demanda_semanal, filas["O+"].vigentes, filas["O+"].pedir) == (0, 2, 3)
    assert filas["A-"].pedir == 1
    propia = {str(r.grupo): r.pedir for r in banco.recomendacion_semanal(AHORA, {grupo("O+"): 2})}
    assert (propia["O+"], propia["O-"]) == (17, 0)


def test_suma_recomendacion_promedia_por_dia_con_solicitudes():
    banco = crear_banco()
    for dia in range(2):
        momento = AHORA + timedelta(days=dia)
        banco.solicitar(crear_solicitud(f"REQ-{dia}", "O-", 2, fecha_hora=momento), momento)
    demandas = {str(r.grupo): r.demanda_semanal for r in banco.recomendacion_semanal(AHORA)}
    assert demandas["O-"] == 14


def test_ids_de_donacion_siguen_al_mayor(banco_real):
    nuevas = [banco_real.registrar_donacion(grupo("O+"), Componente.PLASMA, date(2026, 12, 1), AHORA).unidad_id
              for _ in range(2)]
    assert nuevas == ["U-1201", "U-1202"]
