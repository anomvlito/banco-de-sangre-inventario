from datetime import date

from conftest import crear_banco, crear_solicitud, crear_unidad, grupo

from banco_sangre.modelos import Componente, Unidad


def banco_del_caso(caso):
    return crear_banco([crear_unidad(u["unidad_id"], u["grupo"], u["vence"]) for u in caso["unidades"]])


def test_ca1_receptor_o_pos_reserva_la_que_vence_antes(ejemplos, referencia):
    caso = ejemplos["CA1"]
    resultado = banco_del_caso(caso).solicitar(crear_solicitud("REQ-1", caso["receptor"]), referencia)
    assert resultado.unidades == (caso["esperado_reserva"],)
    assert resultado.estado == "reservada"


def test_ca2_a_pos_prefiere_o_pos_y_deja_o_neg_al_final(ejemplos, referencia):
    caso = ejemplos["CA2"]
    banco = banco_del_caso(caso)
    orden = [banco.solicitar(crear_solicitud(f"REQ-{n}", caso["receptor"]), referencia).unidades[0]
             for n in range(len(caso["unidades"]))]
    assert orden[0] == caso["esperado_reserva"]
    assert orden[-1] == caso["queda_para_el_final"]


def test_ca3_a_neg_sin_compatibles_se_rechaza(ejemplos, referencia):
    caso = ejemplos["CA3"]
    banco = banco_del_caso(caso)
    resultado = banco.solicitar(crear_solicitud("REQ-1", caso["receptor"]), referencia)
    assert f"{resultado.estado}: {resultado.motivo}" == caso["esperado"]
    assert resultado.unidades == ()
    assert {u.estado for u in banco.unidades} == {"disponible"}


def test_ca4_vencimientos_y_alerta_plaquetas_1_dia(ejemplos, referencia):
    caso = ejemplos["CA4"]
    banco = crear_banco(dias={"plaquetas": 1})
    rojos = banco.registrar_donacion(grupo("O+"), Componente.GLOBULOS_ROJOS,
                                     date.fromisoformat(caso["glóbulos_rojos_extraidos"]), referencia)
    plaquetas = banco.registrar_donacion(grupo("O+"), Componente.PLAQUETAS,
                                         date.fromisoformat(caso["plaquetas_extraidas"]), referencia)
    assert rojos.vence.isoformat() == caso["esperado_vence"]
    assert plaquetas.vence.isoformat() == caso["plaquetas_esperado_vence"]
    assert [(a.unidad_id, a.mensaje) for a in banco.alertas(referencia).por_vencer] == [
        (plaquetas.unidad_id, caso["esperado_alerta_plaquetas_en_fecha_referencia"])]


def test_ca5_solicitud_repetida_una_sola_reserva(ejemplos, referencia):
    caso = ejemplos["CA5"]
    banco = crear_banco([crear_unidad(f"U-{n}", "O+", "2026-12-25") for n in range(5)])
    solicitud = crear_solicitud(caso["request_id"], "O+")
    resultados = [banco.solicitar(solicitud, referencia) for _ in range(caso["enviada_veces"])]
    assert sum(u.estado == "reservada" for u in banco.unidades) == caso["esperado_reservas"]
    assert len({r.unidades for r in resultados}) == 1
    assert [r.repetida for r in resultados] == [False, True]


def test_ca6_unidad_vencida_se_rechaza_y_queda_descartada(ejemplos, referencia):
    caso = ejemplos["CA6"]
    datos = caso["unidad"]
    unidad = Unidad(datos["unidad_id"], grupo(datos["grupo"]), Componente(datos["componente"]),
                    date.fromisoformat(datos["fecha_extraccion"]))
    resultado = crear_banco([unidad]).solicitar(crear_solicitud("REQ-1", "O+"), referencia)
    assert resultado.estado == "rechazada"
    assert f"{resultado.estado} y la unidad queda {unidad.estado} (venció el {unidad.vence})" == caso["esperado"]


def test_ca7_solo_d10_es_elegible(ejemplos, referencia, banco_real):
    caso = ejemplos["CA7"]
    fechas = {d["donante_id"]: d["ultima_donacion"] for d in caso["donantes"]}
    cargados = {d.donante_id: d for d in banco_real.donantes if d.donante_id in fechas}
    assert {i: d.fecha_ultima_donacion.isoformat() for i, d in cargados.items()} == fechas
    banco_real.procesar_solicitudes()
    convocados = banco_real.convocatoria(referencia)[grupo("O-")]
    assert [d.donante_id for d in convocados if d.donante_id in fechas] == caso["esperado_elegibles"]
