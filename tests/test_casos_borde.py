from datetime import date, datetime, timedelta

import pytest

from banco_sangre import banco as modulo_banco
from banco_sangre.banco import BancoDeSangre
from banco_sangre.excepciones import DatoInvalido, TransicionInvalida, UnidadVencida
from banco_sangre.modelos import (
    Componente, Donante, EstadoSolicitud, EstadoUnidad, GrupoSanguineo, Umbrales, Unidad,
)
from tests.conftest import AHORA, COMPATIBLES, banco_con, solicitud

HOY = AHORA.date()


def _unidad(unidad_id, grupo="O+", vence=HOY + timedelta(days=20), componente=Componente.GLOBULOS_ROJOS):
    return Unidad(unidad_id, GrupoSanguineo.desde_texto(grupo), componente, vence - componente.vida_util)


def _banco_con_umbrales(unidades, donantes=(), minimos=None, dias=None):
    minimos = {GrupoSanguineo.desde_texto(g): n for g, n in (minimos or {}).items()}
    return BancoDeSangre(unidades, [], donantes, [], Umbrales(minimos, dias or {}), {})


@pytest.mark.parametrize("receptor", COMPATIBLES)
@pytest.mark.parametrize("donante", COMPATIBLES)
def test_r3_tabla_completa_de_compatibilidad(receptor, donante):
    puede = GrupoSanguineo.desde_texto(receptor).puede_recibir_de(GrupoSanguineo.desde_texto(donante))
    assert puede == (donante in COMPATIBLES[receptor])


def test_r4_receptor_o_neg_trata_su_grupo_como_identico():
    banco = banco_con([_unidad("U-1", "O-", HOY + timedelta(days=9)),
                       _unidad("U-2", "O-", HOY + timedelta(days=3))])
    assert banco.solicitar(solicitud("REQ-1", "O-"), AHORA).unidades == ("U-2",)


def test_r4_grupo_identico_gana_aunque_otra_compatible_venza_antes():
    banco = banco_con([_unidad("U-1", "O+", HOY + timedelta(days=1)),
                       _unidad("U-2", "A+", HOY + timedelta(days=30))])
    assert banco.solicitar(solicitud("REQ-1", "A+"), AHORA).unidades == ("U-2",)


def test_r5_la_que_vence_hoy_no_se_reserva_y_la_de_manana_si():
    hoy, manana = _unidad("U-1", vence=HOY), _unidad("U-2", vence=HOY + timedelta(days=1))
    banco = banco_con([hoy, manana])
    assert banco.solicitar(solicitud("REQ-1", "O+", cantidad=2), AHORA).unidades == ("U-2",)
    assert hoy.estado is EstadoUnidad.DESCARTADA


def test_r5_reservada_que_vence_a_medianoche_no_se_transfunde():
    unidad = _unidad("U-1", vence=HOY + timedelta(days=1))
    banco = banco_con([unidad])
    noche = datetime(2026, 12, 16, 23, 59)
    banco.solicitar(solicitud("REQ-1", "O+"), noche)
    with pytest.raises(UnidadVencida):
        banco.transfundir("U-1", noche + timedelta(minutes=1))
    assert unidad.estado is EstadoUnidad.DESCARTADA


def test_r2_transfundir_justo_antes_y_justo_al_cumplir_24_horas():
    banco = banco_con([_unidad("U-1"), _unidad("U-2")])
    banco.solicitar(solicitud("REQ-1", "O+", cantidad=2), AHORA)
    banco.transfundir("U-1", AHORA + timedelta(hours=23, minutes=59))
    with pytest.raises(TransicionInvalida):
        banco.transfundir("U-2", AHORA + timedelta(hours=24))
    assert banco.unidad("U-2").estado is EstadoUnidad.DISPONIBLE


def test_r2_reserva_expirada_queda_disponible_para_la_siguiente_solicitud():
    banco = banco_con([_unidad("U-1")])
    banco.solicitar(solicitud("REQ-1", "O+"), AHORA)
    siguiente = banco.solicitar(solicitud("REQ-2", "O+"), AHORA + timedelta(hours=24))
    assert siguiente.unidades == ("U-1",)


def test_r6_reenvio_tras_24_horas_no_informa_una_reserva_que_ya_no_existe():
    banco = banco_con([_unidad("U-1")])
    banco.solicitar(solicitud("REQ-1", "O+"), AHORA)
    reenvio = banco.solicitar(solicitud("REQ-1", "O+"), AHORA + timedelta(hours=24))
    assert (reenvio.estado, reenvio.unidades, reenvio.faltan, reenvio.repetida) == (
        EstadoSolicitud.EXPIRADA, (), 1, True)
    assert "U-1" in reenvio.motivo
    assert banco.unidad("U-1").estado is EstadoUnidad.DISPONIBLE


def test_r6_reenvio_no_se_atribuye_la_unidad_que_ahora_tiene_otra_solicitud():
    banco = banco_con([_unidad("U-1")])
    despues = AHORA + timedelta(hours=24)
    banco.solicitar(solicitud("REQ-1", "O+"), AHORA)
    banco.solicitar(solicitud("REQ-2", "O+"), despues)
    assert banco.solicitar(solicitud("REQ-1", "O+"), despues).unidades == ()
    assert banco.unidad("U-1").reservada_para == "REQ-2"


def test_r6_reenvio_informa_solo_lo_que_sigue_vigente():
    banco = _banco_con_umbrales([_unidad("U-1", vence=HOY + timedelta(days=1)), _unidad("U-2")])
    banco.solicitar(solicitud("REQ-1", "O+", cantidad=2), AHORA)
    manana = datetime(2026, 12, 17, 8, 0)
    banco.alertas(manana)
    reenvio = banco.solicitar(solicitud("REQ-1", "O+", cantidad=2), manana)
    assert (reenvio.estado, reenvio.unidades, reenvio.faltan) == (EstadoSolicitud.PARCIAL, ("U-2",), 1)


def test_r6_reenvio_no_informa_una_unidad_que_ya_vencio():
    banco = banco_con([_unidad("U-1", vence=HOY + timedelta(days=1))])
    banco.solicitar(solicitud("REQ-1", "O+"), AHORA)
    reenvio = banco.solicitar(solicitud("REQ-1", "O+"), datetime(2026, 12, 17, 0, 0))
    assert (reenvio.estado, reenvio.unidades, reenvio.faltan) == (EstadoSolicitud.EXPIRADA, (), 1)


def test_r6_reenvio_despues_de_transfundir_conserva_la_unidad():
    banco = banco_con([_unidad("U-1")])
    banco.solicitar(solicitud("REQ-1", "O+"), AHORA)
    banco.transfundir("U-1", AHORA + timedelta(hours=1))
    reenvio = banco.solicitar(solicitud("REQ-1", "O+"), AHORA + timedelta(days=3))
    assert (reenvio.estado, reenvio.unidades) == (EstadoSolicitud.RESERVADA, ("U-1",))


def test_r6_reenvio_de_una_rechazada_sigue_rechazada_aunque_llegue_stock():
    banco = banco_con([])
    banco.solicitar(solicitud("REQ-1", "O+"), AHORA)
    banco.registrar_donacion(GrupoSanguineo.desde_texto("O+"), Componente.GLOBULOS_ROJOS, HOY, AHORA)
    assert banco.solicitar(solicitud("REQ-1", "O+"), AHORA).estado is EstadoSolicitud.RECHAZADA
    assert banco.solicitar(solicitud("REQ-2", "O+"), AHORA).estado is EstadoSolicitud.RESERVADA


@pytest.mark.parametrize("cantidad, estado, faltan", [
    (3, EstadoSolicitud.RESERVADA, 0), (4, EstadoSolicitud.PARCIAL, 1)])
def test_cantidad_justa_y_una_mas_que_el_stock(cantidad, estado, faltan):
    banco = banco_con([_unidad(f"U-{i}") for i in range(3)])
    resultado = banco.solicitar(solicitud("REQ-1", "O+", cantidad=cantidad), AHORA)
    assert (resultado.estado, len(resultado.unidades), resultado.faltan) == (estado, 3, faltan)


def test_sin_reserva_parcial_se_rechaza_entera_y_no_toca_el_inventario(monkeypatch):
    monkeypatch.setattr(modulo_banco, "RESERVA_PARCIAL", False)
    banco = banco_con([_unidad("U-1")])
    assert banco.solicitar(solicitud("REQ-1", "O+", cantidad=2), AHORA).estado is EstadoSolicitud.RECHAZADA
    assert banco.unidad("U-1").estado is EstadoUnidad.DISPONIBLE


@pytest.mark.parametrize("cantidad", [0, -1])
def test_cantidad_no_positiva_se_rechaza(cantidad):
    with pytest.raises(DatoInvalido):
        solicitud("REQ-1", "O+", cantidad=cantidad)


@pytest.mark.parametrize("componente, dias, alerta", [
    (Componente.GLOBULOS_ROJOS, 3, True), (Componente.GLOBULOS_ROJOS, 4, False),
    (Componente.PLAQUETAS, 1, True), (Componente.PLAQUETAS, 2, False)])
def test_r7_limite_exacto_de_dias_de_alerta(componente, dias, alerta):
    limites = {Componente.GLOBULOS_ROJOS: 3, Componente.PLAQUETAS: 1}
    unidad = _unidad("U-1", vence=HOY + timedelta(days=dias), componente=componente)
    assert bool(_banco_con_umbrales([unidad], dias=limites).alertas(AHORA).por_vencer) == alerta


def test_r7_plaquetas_y_reservadas_no_suman_al_stock_de_globulos_rojos():
    plaquetas = _unidad("U-1", vence=HOY + timedelta(days=4), componente=Componente.PLAQUETAS)
    banco = _banco_con_umbrales([plaquetas, _unidad("U-2")], minimos={"O+": 1})
    assert banco.alertas(AHORA).stock_bajo == ()
    banco.solicitar(solicitud("REQ-1", "O+"), AHORA)
    assert [a.disponibles for a in banco.alertas(AHORA).stock_bajo] == [0]


@pytest.mark.parametrize("dias, elegible", [(89, False), (90, True)])
def test_r8_limite_exacto_de_90_dias(dias, elegible):
    donante = Donante("D-1", GrupoSanguineo.desde_texto("O-"), HOY - timedelta(days=dias), diferido=False)
    assert donante.elegible_en(HOY) == elegible


def test_banco_vacio_responde_sin_fallar():
    banco = _banco_con_umbrales([], minimos={"O-": 10})
    assert banco.solicitar(solicitud("REQ-1", "O-"), AHORA).estado is EstadoSolicitud.RECHAZADA
    assert [a.disponibles for a in banco.alertas(AHORA).stock_bajo] == [0]
    assert banco.convocatoria(AHORA) == {GrupoSanguineo.desde_texto("O-"): []}
    assert banco.registro_de_cambios() == []


def test_unidad_inexistente_se_rechaza():
    with pytest.raises(DatoInvalido):
        banco_con([]).transfundir("U-404", AHORA)
