from datetime import date, datetime

import pytest

from banco_sangre import cli
from banco_sangre.carga import cargar_banco
from banco_sangre.excepciones import DatoInvalido
from banco_sangre.modelos import Componente, EstadoUnidad, GrupoSanguineo

AHORA = datetime(2026, 12, 16, 15, 0)
O_NEG = GrupoSanguineo.desde_texto("O-")


def test_hu1_registrar_donacion_calcula_vencimiento_y_suma_stock():
    banco = cargar_banco()
    antes = banco.stock_disponible(AHORA.date())[O_NEG]
    unidad = banco.registrar_donacion(O_NEG, Componente.GLOBULOS_ROJOS, date(2026, 12, 16), AHORA)
    assert (unidad.unidad_id, unidad.vence, unidad.estado) == (
        "U-1201", date(2027, 1, 27), EstadoUnidad.DISPONIBLE)
    assert banco.stock_disponible(AHORA.date())[O_NEG] == antes + 1
    assert banco.registro_de_cambios()[-1].motivo == "donación registrada"


@pytest.mark.parametrize("extraccion", [date(2026, 12, 17), date(2026, 11, 1)])
def test_hu1_rechaza_extraccion_futura_o_ya_vencida(extraccion):
    banco = cargar_banco()
    with pytest.raises(DatoInvalido):
        banco.registrar_donacion(O_NEG, Componente.GLOBULOS_ROJOS, extraccion, AHORA)


def _ejecutar_menu(monkeypatch, capsys, entradas):
    respuestas = iter(entradas)
    monkeypatch.setattr("builtins.input", lambda _="": next(respuestas))
    assert cli.main([]) == 0
    return capsys.readouterr().out


def test_hu2_medico_solicita_desde_el_menu_y_el_reenvio_no_reserva_dos_veces(monkeypatch, capsys):
    pedido = ["6", "REQ-M1", "PAC-900", "A+", "2"]
    salida = _ejecutar_menu(monkeypatch, capsys, pedido + pedido + ["0"])
    assert salida.count("reservada:") == 2
    assert "[repetida: sin nueva reserva]" in salida


def test_menu_completo_en_resumen_y_detalle_no_falla(monkeypatch, capsys):
    vistas = ["1", "2", "3", "4", "5", "9", "11", "12", "13"]
    salida = _ejecutar_menu(monkeypatch, capsys, vistas + ["d"] + vistas + ["0"])
    assert "Vista: detalle" in salida and "Vista: resumen" in salida


def test_menu_vuelve_a_preguntar_solo_el_campo_mal_ingresado(monkeypatch, capsys):
    entradas = ["6", " PAC-900", "req-m001", "0-", "pac-900", "0-", " o- ", "dos", "1", "0"]
    salida = _ejecutar_menu(monkeypatch, capsys, entradas)
    assert "request_id debe tener la forma REQ-XXXX" in salida
    assert "paciente_id debe ser un seudónimo" in salida
    assert "válidos: O-, O+" in salida
    assert "la cantidad debe ser un número entero" in salida
    assert "REQ-M001   O-       1  reservada:" in salida


def test_enter_vacio_cancela_la_solicitud(monkeypatch, capsys):
    salida = _ejecutar_menu(monkeypatch, capsys, ["6", "", "", "0"])
    assert "Solicitud cancelada." in salida


def test_grupo_y_componente_se_eligen_por_numero(monkeypatch, capsys):
    entradas = ["7", "1", "3", "2026-12-16", "6", "", "PAC-900", "9", "2", "1", "0"]
    salida = _ejecutar_menu(monkeypatch, capsys, entradas)
    assert "[1] O-  [2] O+" in salida
    assert "Registrada U-1201: O- plasma" in salida
    assert "elige un número entre 1 y 8" in salida
    assert "REQ-M001   O+       1  reservada:" in salida
