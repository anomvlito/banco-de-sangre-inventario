import sys
from datetime import timedelta
from threading import Barrier, Thread

import pytest
from conftest import AHORA, crear_banco, crear_solicitud, crear_unidad, grupo

from banco_sangre import parametros
from banco_sangre.excepciones import DatoInvalido, SolicitudConflictiva

GRUPOS = ("O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+")
RECIBE = {
    "O-": {"O-"}, "O+": {"O-", "O+"}, "A-": {"O-", "A-"}, "A+": {"O-", "O+", "A-", "A+"},
    "B-": {"O-", "B-"}, "B+": {"O-", "O+", "B-", "B+"}, "AB-": {"O-", "A-", "B-", "AB-"}, "AB+": set(GRUPOS),
}


@pytest.mark.parametrize("receptor", GRUPOS)
@pytest.mark.parametrize("donante", GRUPOS)
def test_r3_tabla_completa_de_compatibilidad(receptor, donante):
    compatible = donante in RECIBE[receptor]
    assert grupo(receptor).puede_recibir_de(grupo(donante)) == compatible
    resultado = crear_banco([crear_unidad("U-1", donante, "2026-12-30")]).solicitar(
        crear_solicitud("REQ-1", receptor), AHORA)
    assert resultado.estado == ("reservada" if compatible else "rechazada")


@pytest.mark.parametrize("receptor, donante, nivel", [
    ("O-", "O-", 0), ("A+", "A+", 0), ("A+", "O+", 1), ("A+", "A-", 1), ("A+", "O-", 2), ("O+", "O-", 2)])
def test_r4_nivel_de_preferencia(receptor, donante, nivel):
    assert grupo(receptor).nivel_preferencia(grupo(donante)) == nivel


@pytest.mark.parametrize("texto", [" o - ", "O-", "o-"])
def test_grupo_acepta_espacios_y_minusculas(texto):
    assert str(grupo(texto)) == "O-"


@pytest.mark.parametrize("texto", ["0-", "", "C+", "AB", "O", "+", "O--"])
def test_grupo_invalido_muestra_los_validos(texto):
    with pytest.raises(DatoInvalido, match="AB-"):
        grupo(texto)


@pytest.mark.parametrize("campos", [
    {"request_id": "req-1"}, {"request_id": "REQ-"}, {"paciente": "Juan"}, {"paciente": "PAC-"},
    {"cantidad": 0}, {"cantidad": -1}, {"cantidad": 1.5}, {"cantidad": True}])
def test_solicitud_con_datos_invalidos_se_rechaza(campos):
    with pytest.raises(DatoInvalido):
        crear_solicitud(**({"request_id": "REQ-1", "receptor": "O+"} | campos))


def lanzar_a_la_vez(acciones):
    barrera, resultados = Barrier(len(acciones)), [None] * len(acciones)

    def correr(indice):
        barrera.wait()
        resultados[indice] = acciones[indice]()

    hilos = [Thread(target=correr, args=(i,)) for i in range(len(acciones))]
    intervalo = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()
    finally:
        sys.setswitchinterval(intervalo)
    return resultados


def test_r6_dos_solicitudes_simultaneas_no_comparten_unidad():
    for _ in range(50):
        banco = crear_banco([crear_unidad("U-1", "O+", "2026-12-30")])
        resultados = lanzar_a_la_vez([
            lambda i=i: banco.solicitar(crear_solicitud(f"REQ-{i}", "O+"), AHORA) for i in range(2)])
        assert sorted(r.estado for r in resultados) == ["rechazada", "reservada"]
        assert len(banco.unidad("U-1").historial) == 1


def test_r6_mismo_request_id_simultaneo_reserva_una_vez():
    for _ in range(50):
        banco = crear_banco([crear_unidad(f"U-{i}", "O+", "2026-12-30") for i in range(8)])
        resultados = lanzar_a_la_vez([lambda: banco.solicitar(crear_solicitud("REQ-1", "O+"), AHORA)] * 8)
        assert len({r.unidades for r in resultados}) == 1
        assert sum(not r.repetida for r in resultados) == 1
        assert sum(u.estado == "reservada" for u in banco.unidades) == 1


def test_r6_reenvio_tras_24_horas_no_informa_una_reserva_que_ya_no_existe():
    banco = crear_banco([crear_unidad("U-1", "O+", "2026-12-30")])
    solicitud = crear_solicitud("REQ-1", "O+")
    banco.solicitar(solicitud, AHORA)
    antes = banco.solicitar(solicitud, AHORA + timedelta(hours=23, minutes=59))
    assert (antes.estado, antes.unidades) == ("reservada", ("U-1",))
    despues = banco.solicitar(solicitud, AHORA + timedelta(hours=24))
    assert (despues.estado, despues.unidades, despues.repetida) == ("expirada", (), True)
    otra = banco.solicitar(crear_solicitud("REQ-2", "O+"), AHORA + timedelta(hours=24))
    assert otra.unidades == ("U-1",)
    assert banco.solicitar(solicitud, AHORA + timedelta(hours=25)).estado == "expirada"


def test_r6_reenvio_parcial_conserva_las_transfundidas():
    banco = crear_banco([crear_unidad(f"U-{i}", "O+", "2026-12-30") for i in range(2)])
    solicitud = crear_solicitud("REQ-1", "O+", 2)
    banco.solicitar(solicitud, AHORA)
    banco.transfundir("U-0", AHORA)
    reenvio = banco.solicitar(solicitud, AHORA + timedelta(hours=24))
    assert (reenvio.estado, reenvio.unidades, reenvio.faltan) == ("parcial", ("U-0",), 1)


def test_r6_mismo_id_con_otro_contenido_es_conflicto():
    banco = crear_banco([crear_unidad(f"U-{i}", "O+", "2026-12-30") for i in range(3)])
    banco.solicitar(crear_solicitud("REQ-1", "O+"), AHORA)
    with pytest.raises(SolicitudConflictiva):
        banco.solicitar(crear_solicitud("REQ-1", "O+", 2), AHORA)
    assert sum(u.estado == "reservada" for u in banco.unidades) == 1


def test_r6_una_rechazada_sigue_rechazada_aunque_llegue_stock():
    banco = crear_banco([crear_unidad("U-1", "A+", "2026-12-30")])
    solicitud = crear_solicitud("REQ-1", "O-")
    banco.solicitar(solicitud, AHORA)
    banco.registrar_donacion(grupo("O-"), solicitud.componente, AHORA.date(), AHORA)
    assert banco.solicitar(solicitud, AHORA).estado == "rechazada"


def test_un_conflicto_no_detiene_el_lote():
    cola = [crear_solicitud("REQ-1", "O+"), crear_solicitud("REQ-1", "O+", 2), crear_solicitud("REQ-2", "O+")]
    banco = crear_banco([crear_unidad(f"U-{i}", "O+", "2026-12-30") for i in range(3)], cola)
    assert [r.estado for _, r in banco.procesar_solicitudes()] == ["reservada", "rechazada", "reservada"]


@pytest.mark.parametrize("parcial, estado, reservadas, faltan", [(True, "parcial", 12, 18), (False, "rechazada", 0, 30)])
def test_pedido_de_30_con_12_disponibles(monkeypatch, parcial, estado, reservadas, faltan):
    monkeypatch.setattr(parametros, "RESERVA_PARCIAL", parcial)
    banco = crear_banco([crear_unidad(f"U-{i}", "O-", "2026-12-30") for i in range(12)])
    resultado = banco.solicitar(crear_solicitud("REQ-30", "O-", 30), AHORA)
    assert (resultado.estado, len(resultado.unidades), resultado.faltan) == (estado, reservadas, faltan)


@pytest.mark.parametrize("componente", ["plaquetas", "plasma"])
def test_otros_componentes_quedan_fuera_de_alcance(componente):
    banco = crear_banco([crear_unidad("U-1", "O+", "2026-12-20", componente)])
    resultado = banco.solicitar(crear_solicitud("REQ-1", "O+", componente=componente), AHORA)
    assert (resultado.estado, resultado.motivo) == ("rechazada", "componente fuera de alcance")
    assert banco.unidad("U-1").estado == "disponible"
