from datetime import date

import pytest

from banco_sangre.excepciones import DatoInvalido
from banco_sangre.modelos import Catalogo, Componente, GrupoSanguineo, Unidad


def test_grupo_desde_texto_separa_abo_y_rh():
    grupo = GrupoSanguineo.desde_texto(" ab+ ")
    assert (grupo.abo, grupo.rh, str(grupo)) == ("AB", "+", "AB+")


@pytest.mark.parametrize("texto", ["C+", "A", "O*", "", "ABO-"])
def test_grupo_invalido_se_rechaza(texto):
    with pytest.raises(DatoInvalido):
        GrupoSanguineo.desde_texto(texto)


def test_grupos_iguales_son_la_misma_clave():
    conteo = {GrupoSanguineo.desde_texto("O-"): 1}
    assert conteo[GrupoSanguineo("O", "-")] == 1


@pytest.mark.parametrize("componente, extraccion, vence", [
    (Componente.GLOBULOS_ROJOS, date(2026, 11, 5), date(2026, 12, 17)),
    (Componente.PLAQUETAS, date(2026, 12, 12), date(2026, 12, 17)),
    (Componente.PLASMA, date(2026, 1, 1), date(2027, 1, 1)),
])
def test_r1_vencimiento_desde_la_extraccion(componente, extraccion, vence):
    unidad = Unidad("U-1", GrupoSanguineo.desde_texto("O+"), componente, extraccion)
    assert unidad.vence == vence


def test_estado_de_unidad_no_se_asigna_directamente():
    unidad = Unidad("U-1", GrupoSanguineo.desde_texto("O+"), Componente.PLASMA, date(2026, 12, 1))
    with pytest.raises(AttributeError):
        unidad.estado = "transfundida"


def test_catalogo_codigo_desconocido():
    catalogo = Catalogo("region", {13: "Metropolitana"})
    assert catalogo.nombre_de(13) == "Metropolitana"
    with pytest.raises(DatoInvalido):
        catalogo.nombre_de(99)


@pytest.mark.parametrize("texto, esperado", [(" o - ", "O-"), ("ab+", "AB+"), ("A +", "A+")])
def test_grupo_se_normaliza_espacios_y_mayusculas(texto, esperado):
    assert str(GrupoSanguineo.desde_texto(texto)) == esperado


def test_grupo_con_cero_en_vez_de_o_se_rechaza_con_los_validos():
    with pytest.raises(DatoInvalido, match="válidos: O-, O\\+"):
        GrupoSanguineo.desde_texto("0-")


@pytest.mark.parametrize("request_id, paciente_id", [("PAC-900", "PAC-900"), ("REQ-1", "Juan Pérez"),
                                                    ("REQ-1", "12.345.678-9")])
def test_solicitud_rechaza_ids_mal_formados_o_con_datos_personales(request_id, paciente_id):
    from datetime import datetime
    from banco_sangre.modelos import Solicitud
    with pytest.raises(DatoInvalido):
        Solicitud(request_id, 999003, paciente_id, 7, GrupoSanguineo.desde_texto("O+"),
                  Componente.GLOBULOS_ROJOS, 1, datetime(2026, 12, 16, 9, 0))
