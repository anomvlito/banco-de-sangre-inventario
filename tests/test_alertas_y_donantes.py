from datetime import date, datetime

from banco_sangre.banco import BancoDeSangre
from banco_sangre.carga import leer_umbrales
from banco_sangre.modelos import Componente, Donante, EstadoUnidad, GrupoSanguineo, Umbrales, Unidad
from banco_sangre.parametros import CARPETA_DATOS
from tests.conftest import AHORA

O_NEG = GrupoSanguineo.desde_texto("O-")


def _globulos(unidad_id: str, grupo: str, extraccion: date) -> Unidad:
    return Unidad(unidad_id, GrupoSanguineo.desde_texto(grupo), Componente.GLOBULOS_ROJOS, extraccion)


def _banco_umbrales_reales(unidades, donantes=()):
    return BancoDeSangre(unidades, [], donantes, [], leer_umbrales(CARPETA_DATOS / "umbrales.json"), {})


def test_ca4_vencimientos_y_alerta_plaquetas_1_dia(ejemplos):
    caso = ejemplos["CA4"]
    globulos = _globulos("U-GR", "O+", date.fromisoformat(caso["glóbulos_rojos_extraidos"]))
    plaquetas = Unidad("U-PQ", GrupoSanguineo.desde_texto("O+"), Componente.PLAQUETAS,
                       date.fromisoformat(caso["plaquetas_extraidas"]))
    assert globulos.vence.isoformat() == caso["esperado_vence"]
    assert plaquetas.vence.isoformat() == caso["plaquetas_esperado_vence"]
    alertas = _banco_umbrales_reales([globulos, plaquetas]).alertas(
        datetime.fromisoformat(ejemplos["fecha_referencia"]))
    mensajes = {a.unidad_id: a.mensaje for a in alertas.por_vencer}
    assert mensajes["U-PQ"] == caso["esperado_alerta_plaquetas_en_fecha_referencia"]


def test_r7_alerta_stock_bajo_umbral():
    nueve = [_globulos(f"U-{i}", "O-", date(2026, 12, 10)) for i in range(9)]
    alertas = _banco_umbrales_reales(nueve).alertas(AHORA)
    o_neg = [a for a in alertas.stock_bajo if a.grupo == O_NEG]
    assert [(a.disponibles, a.minimo) for a in o_neg] == [(9, 10)]
    diez = nueve + [_globulos("U-9", "O-", date(2026, 12, 10))]
    assert O_NEG not in {a.grupo for a in _banco_umbrales_reales(diez).alertas(AHORA).stock_bajo}


def test_r7_vencidas_no_cuentan_como_stock():
    unidades = [_globulos(f"U-{i}", "O-", date(2026, 12, 10)) for i in range(10)]
    unidades[0] = _globulos("U-0", "O-", date(2026, 11, 1))
    alertas = _banco_umbrales_reales(unidades).alertas(AHORA)
    assert O_NEG in {a.grupo for a in alertas.stock_bajo}
    assert unidades[0].estado is EstadoUnidad.DESCARTADA


def test_ca7_solo_d10_es_elegible(banco, ejemplos):
    caso = ejemplos["CA7"]
    hoy = date.fromisoformat(ejemplos["fecha_referencia"])
    ids_del_caso = {d["donante_id"] for d in caso["donantes"]}
    elegibles = [d.donante_id for d in banco.donantes_elegibles(hoy, O_NEG) if d.donante_id in ids_del_caso]
    assert elegibles == caso["esperado_elegibles"]


def test_r8_diferido_no_es_elegible():
    hoy = date(2026, 12, 16)
    diferido = Donante("D-1", O_NEG, date(2026, 1, 1), diferido=True)
    apto = Donante("D-2", O_NEG, date(2026, 6, 1), diferido=False)
    banco = BancoDeSangre([], [], [diferido, apto], [], Umbrales({}, {}), {})
    assert [d.donante_id for d in banco.donantes_elegibles(hoy)] == ["D-2"]


def test_r8_orden_por_mas_tiempo_sin_donar():
    hoy = date(2026, 12, 16)
    reciente = Donante("D-1", O_NEG, date(2026, 9, 1), diferido=False)
    antiguo = Donante("D-2", O_NEG, date(2026, 3, 1), diferido=False)
    banco = BancoDeSangre([], [], [reciente, antiguo], [], Umbrales({}, {}), {})
    assert [d.donante_id for d in banco.donantes_elegibles(hoy)] == ["D-2", "D-1"]


def test_convocatoria_solo_para_grupos_bajo_el_minimo():
    donante = Donante("D-1", O_NEG, date(2026, 6, 1), diferido=False)
    banco = _banco_umbrales_reales([_globulos("U-1", "O+", date(2026, 12, 10))], [donante])
    convocatoria = banco.convocatoria(AHORA)
    assert [d.donante_id for d in convocatoria[O_NEG]] == ["D-1"]
