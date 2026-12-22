from datetime import date, datetime, timedelta

from banco_sangre.banco import BancoDeSangre
from banco_sangre.carga import cargar_banco
from banco_sangre.modelos import Componente, GrupoSanguineo, Umbrales, Unidad
from tests.conftest import AHORA, banco_con, solicitud

O_NEG = GrupoSanguineo.desde_texto("O-")


def _globulos(unidad_id: str, grupo: str, extraccion: date) -> Unidad:
    return Unidad(unidad_id, GrupoSanguineo.desde_texto(grupo), Componente.GLOBULOS_ROJOS, extraccion)


def test_suma_registro_de_cada_cambio_de_estado():
    unidad = _globulos("U-1", "O+", date(2026, 12, 10))
    banco = banco_con([unidad])
    banco.solicitar(solicitud("REQ-1", "O+"), AHORA)
    banco.transfundir("U-1", AHORA + timedelta(hours=2))
    registro = banco.registro_de_cambios()
    assert [(c.desde, c.hacia, c.motivo) for c in registro] == [
        ("disponible", "reservada", "reserva REQ-1"),
        ("reservada", "transfundida", "transfusión REQ-1"),
    ]
    assert registro[1].fecha_hora == AHORA + timedelta(hours=2)


def test_suma_recomendacion_semanal_cubre_demanda_y_minimo():
    o_pos = GrupoSanguineo.desde_texto("O+")
    unidades = [_globulos(f"U-{i}", "O+", date(2026, 12, 10)) for i in range(5)]
    unidades.append(_globulos("U-X", "O+", date(2026, 11, 8)))
    banco = BancoDeSangre(unidades, [], [], [], Umbrales({o_pos: 10}, {}), {})
    recomendacion = banco.recomendacion_semanal(AHORA, demanda_diaria={o_pos: 2})
    (o_pos_r,) = recomendacion
    assert (o_pos_r.demanda_semanal, o_pos_r.vigentes, o_pos_r.minimo, o_pos_r.pedir) == (14, 5, 10, 19)


def test_demanda_observada_incluye_lo_que_falto():
    o_neg = O_NEG
    banco = banco_con([_globulos("U-1", "O-", date(2026, 12, 10))])
    banco.solicitar(solicitud("REQ-1", "O-", cantidad=3), AHORA)
    assert banco.demanda_diaria_observada() == {o_neg: 3}


def test_demanda_observada_ignora_componentes_fuera_de_alcance():
    banco = banco_con([])
    banco.solicitar(solicitud("REQ-1", "B-", cantidad=30, componente=Componente.PLASMA), AHORA)
    assert banco.demanda_diaria_observada() == {}


def test_suma_recomendacion_no_depende_de_haber_mirado_las_alertas():
    ahora = datetime(2026, 12, 17, 15, 0)
    directa, con_alertas = cargar_banco(), cargar_banco()
    for banco in (directa, con_alertas):
        banco.procesar_solicitudes()
    con_alertas.alertas(ahora)
    assert directa.recomendacion_semanal(ahora) == con_alertas.recomendacion_semanal(ahora)
