from datetime import date, datetime, timedelta

import pytest

from banco_sangre.carga import cargar_banco
from banco_sangre.excepciones import ReasignacionInvalida, UnidadVencida
from banco_sangre.modelos import Componente, EstadoSolicitud, EstadoUnidad, GrupoSanguineo, Solicitud, Unidad
from tests.conftest import AHORA, banco_con, solicitud

O_NEG = GrupoSanguineo.desde_texto("O-")


def _globulos(unidad_id: str, grupo: str, extraccion: date) -> Unidad:
    return Unidad(unidad_id, GrupoSanguineo.desde_texto(grupo), Componente.GLOBULOS_ROJOS, extraccion)


def _dia_procesado_y_reservas_del_csv_liberadas():
    banco = cargar_banco()
    banco.procesar_solicitudes()
    return banco, banco.alertas(datetime(2026, 12, 17, 0, 0))


def test_r2_reserva_sin_usar_24h_vuelve_a_disponible():
    unidad = _globulos("U-1", "O+", date(2026, 12, 10))
    banco = banco_con([unidad])
    banco.solicitar(solicitud("REQ-1", "O+"), AHORA)
    assert banco.liberar_reservas_expiradas(AHORA + timedelta(hours=23, minutes=59)) == []
    assert unidad.estado is EstadoUnidad.RESERVADA
    assert banco.liberar_reservas_expiradas(AHORA + timedelta(hours=24)) == [unidad]
    assert unidad.estado is EstadoUnidad.DISPONIBLE


def test_r2_reservas_del_csv_cuentan_desde_el_inicio_del_16_12():
    banco = cargar_banco()
    reservadas = [u for u in banco.unidades if u.estado is EstadoUnidad.RESERVADA]
    assert banco.liberar_reservas_expiradas(datetime(2026, 12, 16, 23, 59)) == []
    assert len(banco.liberar_reservas_expiradas(datetime(2026, 12, 17, 0, 0))) == len(reservadas)


def test_r5_transfundir_vencida_se_rechaza_y_se_descarta():
    unidad = _globulos("U-1", "O+", date(2026, 11, 1))
    banco = banco_con([unidad])
    with pytest.raises(UnidadVencida):
        banco.transfundir("U-1", AHORA)
    assert unidad.estado is EstadoUnidad.DESCARTADA


def test_solicitud_de_plaquetas_queda_fuera_de_alcance():
    banco = banco_con([])
    pedido = Solicitud("REQ-P", 999003, "PAC-1", 7, O_NEG, Componente.PLAQUETAS, 1, AHORA)
    resultado = banco.solicitar(pedido, AHORA)
    assert (resultado.estado, resultado.motivo) == (
        EstadoSolicitud.RECHAZADA, "componente fuera de alcance")


def test_r2_excepcion_sugiere_reasignar_con_datos_reales():
    _, alertas = _dia_procesado_y_reservas_del_csv_liberadas()
    sugeridas = {(s.request_id, s.unidad_actual, s.unidad_sugerida) for s in alertas.reasignaciones}
    assert sugeridas == {
        ("REQ-0025", "U-1005", "U-1037"),
        ("REQ-0029", "U-1079", "U-1076"),
        ("REQ-0010", "U-1146", "U-1147"),
        ("REQ-0011", "U-1164", "U-1088"),
    }


def test_r2_excepcion_reasignar_devuelve_o_neg_sin_dejar_al_paciente_sin_bolsa():
    banco, _ = _dia_procesado_y_reservas_del_csv_liberadas()
    ahora = datetime(2026, 12, 17, 0, 5)
    o_neg_antes = banco.stock_disponible(ahora.date())[O_NEG]
    banco.reasignar("U-1005", "U-1037", ahora)
    assert banco.unidad("U-1005").estado is EstadoUnidad.DISPONIBLE
    assert banco.unidad("U-1037").reservada_para == "REQ-0025"
    assert banco.stock_disponible(ahora.date())[O_NEG] == o_neg_antes + 1
    ultimos = [(c.unidad_id, c.hacia) for c in banco.registro_de_cambios()[-2:]]
    assert ultimos == [("U-1037", "reservada"), ("U-1005", "disponible")]
    repetida = next(r for s, r in banco.procesar_solicitudes() if s.request_id == "REQ-0025")
    assert "U-1037" in repetida.unidades and "U-1005" not in repetida.unidades


def test_r2_sin_mejora_de_nivel_la_reserva_no_se_libera():
    a_pos = GrupoSanguineo.desde_texto("A+")
    reservada = _globulos("U-1", "A+", date(2026, 12, 10))
    misma_categoria = _globulos("U-2", "A+", date(2026, 12, 12))
    incompatible = _globulos("U-3", "B+", date(2026, 12, 12))
    banco = banco_con([reservada])
    banco.solicitar(solicitud("REQ-1", str(a_pos)), AHORA)
    banco._unidades.update({"U-2": misma_categoria, "U-3": incompatible})
    for nueva in ("U-2", "U-3"):
        with pytest.raises(ReasignacionInvalida):
            banco.reasignar("U-1", nueva, AHORA)
    assert reservada.estado is EstadoUnidad.RESERVADA
