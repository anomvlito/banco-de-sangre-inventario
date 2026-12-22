import threading
from datetime import date, timedelta

import pytest

from banco_sangre.excepciones import SolicitudConflictiva, TransicionInvalida
from banco_sangre.modelos import Componente, EstadoSolicitud, EstadoUnidad, GrupoSanguineo, Unidad
from tests.conftest import AHORA, banco_con, solicitud, unidad_de_ejemplo


def test_ca1_receptor_o_pos_reserva_la_que_vence_antes(ejemplos):
    caso = ejemplos["CA1"]
    banco = banco_con([unidad_de_ejemplo(u) for u in caso["unidades"]])
    resultado = banco.solicitar(solicitud("REQ-CA1", caso["receptor"]), AHORA)
    assert resultado.unidades == (caso["esperado_reserva"],)


def test_ca2_a_pos_prefiere_o_pos_y_deja_o_neg_al_final(ejemplos):
    caso = ejemplos["CA2"]
    banco = banco_con([unidad_de_ejemplo(u) for u in caso["unidades"]])
    primera = banco.solicitar(solicitud("REQ-CA2", caso["receptor"]), AHORA)
    assert primera.unidades == (caso["esperado_reserva"],)
    banco = banco_con([unidad_de_ejemplo(u) for u in caso["unidades"]])
    todas = banco.solicitar(solicitud("REQ-CA2B", caso["receptor"], cantidad=3), AHORA)
    assert todas.unidades[-1] == caso["queda_para_el_final"]


def test_ca3_a_neg_sin_compatibles_se_rechaza(ejemplos):
    caso = ejemplos["CA3"]
    banco = banco_con([unidad_de_ejemplo(u) for u in caso["unidades"]])
    resultado = banco.solicitar(solicitud("REQ-CA3", caso["receptor"]), AHORA)
    assert f"{resultado.estado}: {resultado.motivo}" == caso["esperado"]
    assert all(u.estado is EstadoUnidad.DISPONIBLE for u in banco.unidades)


def test_ca5_solicitud_repetida_una_sola_reserva(ejemplos):
    caso = ejemplos["CA5"]
    banco = banco_con([unidad_de_ejemplo({"unidad_id": f"U-{i}", "grupo": "O+",
                                           "vence": "2026-12-30"}) for i in range(3)])
    resultados = [
        banco.solicitar(solicitud(caso["request_id"], "O+",
                                  fecha_hora=AHORA + timedelta(minutes=2 * i)), AHORA)
        for i in range(caso["enviada_veces"])
    ]
    reservadas = [u for u in banco.unidades if u.estado is EstadoUnidad.RESERVADA]
    assert len(reservadas) == caso["esperado_reservas"]
    assert resultados[1].repetida and resultados[1].unidades == resultados[0].unidades


def test_ca6_unidad_vencida_se_rechaza_y_queda_descartada(ejemplos):
    caso = ejemplos["CA6"]
    vencida = unidad_de_ejemplo(caso["unidad"])
    banco = banco_con([vencida])
    resultado = banco.solicitar(solicitud("REQ-CA6", "O+"), AHORA)
    assert resultado.estado is EstadoSolicitud.RECHAZADA
    assert vencida.estado is EstadoUnidad.DESCARTADA
    assert vencida.vence == date(2026, 12, 13)


def test_r2_transiciones_invalidas_se_rechazan():
    unidad = Unidad("U-1", GrupoSanguineo.desde_texto("O+"), Componente.GLOBULOS_ROJOS,
                    date(2026, 12, 1))
    with pytest.raises(TransicionInvalida):
        unidad.transfundir(AHORA)
    unidad.reservar("REQ-1", AHORA)
    unidad.transfundir(AHORA)
    for transicion in (lambda: unidad.liberar(AHORA), lambda: unidad.descartar(AHORA, "baja"),
                       lambda: unidad.transfundir(AHORA)):
        with pytest.raises(TransicionInvalida):
            transicion()


def test_r6_dos_solicitudes_simultaneas_no_comparten_unidad():
    unica = Unidad("U-1", GrupoSanguineo.desde_texto("O+"), Componente.GLOBULOS_ROJOS,
                   date(2026, 12, 10))
    banco = banco_con([unica])
    barrera = threading.Barrier(2)
    resultados = []

    def enviar(request_id):
        barrera.wait()
        resultados.append(banco.solicitar(solicitud(request_id, "O+"), AHORA))

    hilos = [threading.Thread(target=enviar, args=(r,)) for r in ("REQ-A", "REQ-B")]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    estados = sorted(r.estado for r in resultados)
    assert estados == [EstadoSolicitud.RECHAZADA, EstadoSolicitud.RESERVADA]


def test_r6_mismo_request_id_simultaneo_reserva_una_vez():
    unidades = [Unidad(f"U-{i}", GrupoSanguineo.desde_texto("O+"), Componente.GLOBULOS_ROJOS,
                       date(2026, 12, 10)) for i in range(5)]
    banco = banco_con(unidades)
    barrera = threading.Barrier(4)

    def enviar():
        barrera.wait()
        banco.solicitar(solicitud("REQ-9001", "O+"), AHORA)

    hilos = [threading.Thread(target=enviar) for _ in range(4)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    assert sum(u.estado is EstadoUnidad.RESERVADA for u in unidades) == 1


def test_r6_mismo_request_id_con_otro_contenido_se_rechaza():
    banco = banco_con([unidad_de_ejemplo({"unidad_id": "U-1", "grupo": "O+",
                                           "vence": "2026-12-30"})])
    banco.solicitar(solicitud("REQ-1", "O+"), AHORA)
    with pytest.raises(SolicitudConflictiva):
        banco.solicitar(solicitud("REQ-1", "O+", cantidad=2), AHORA)


def test_reserva_parcial_informa_cuantas_faltan():
    banco = banco_con([unidad_de_ejemplo({"unidad_id": f"U-{i}", "grupo": "O-",
                                           "vence": "2026-12-30"}) for i in range(12)])
    resultado = banco.solicitar(solicitud("REQ-30", "O-", cantidad=30), AHORA)
    assert (resultado.estado, len(resultado.unidades), resultado.faltan) == (
        EstadoSolicitud.PARCIAL, 12, 18)


def test_paquete_real_repetidas_no_reservan_dos_veces():
    from banco_sangre.carga import cargar_banco
    banco = cargar_banco()
    procesadas = banco.procesar_solicitudes()
    repetidas = [r for _, r in procesadas if r.repetida]
    assert {r.request_id for r in repetidas} == {
        "REQ-0004", "REQ-0012", "REQ-0021", "REQ-0029", "REQ-0034"}
    reservas = [u.reservada_para for u in banco.unidades if u.reservada_para]
    pedidas = {r.request_id: r for _, r in procesadas if not r.repetida}
    assert len(reservas) == sum(len(r.unidades) for r in pedidas.values())
