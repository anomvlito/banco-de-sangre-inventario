import shutil

import pytest

from banco_sangre.carga import cargar_banco, leer_unidades
from banco_sangre.excepciones import ErrorDeCarga
from banco_sangre.modelos import Componente, EstadoUnidad, GrupoSanguineo
from banco_sangre.parametros import CARPETA_DATOS


def test_carga_cuenta_todo_el_paquete(banco):
    assert len(banco.unidades) == 200
    assert len(banco.solicitudes) == 40
    assert len(banco.donantes) == 80
    assert len(banco.establecimientos) == 1


def test_solicitudes_repetidas_se_conservan_y_se_detectan(banco):
    assert banco.request_ids_repetidos() == {
        "REQ-0004": 2, "REQ-0012": 2, "REQ-0021": 2, "REQ-0029": 2, "REQ-0034": 2,
    }


def test_tipos_de_una_unidad_cargada(banco):
    unidad = banco.unidad("U-1001")
    assert unidad.grupo == GrupoSanguineo.desde_texto("A+")
    assert unidad.componente is Componente.PLASMA
    assert unidad.estado is EstadoUnidad.DISPONIBLE


def test_umbrales_por_grupo_y_componente(banco):
    umbrales = banco.umbrales
    assert umbrales.stock_minimo_globulos_rojos[GrupoSanguineo.desde_texto("O-")] == 10
    assert umbrales.dias_alerta_vencimiento[Componente.PLAQUETAS] == 1


def test_catalogos_n231_con_bom_y_punto_y_coma(banco):
    establecimiento = banco.establecimientos[0]
    assert banco.catalogos["comuna"].nombre_de(establecimiento.comuna_codigo) == "Santiago"
    assert banco.catalogos["tipo_identificador"].nombre_de(1) == "RUN"


def test_donantes_del_ca7_existen_con_grupo_o_neg(banco):
    grupos = {d.donante_id: str(d.grupo) for d in banco.donantes}
    assert grupos["D-10"] == grupos["D-11"] == "O-"


def test_fila_mala_indica_archivo_y_linea(tmp_path):
    ruta = tmp_path / "unidades.csv"
    ruta.write_text(
        "unidad_id,grupo,componente,fecha_extraccion,estado\n"
        "U-1,O+,globulos_rojos,2026-12-01,disponible\n"
        "U-2,X+,globulos_rojos,2026-12-01,disponible\n",
        encoding="utf-8",
    )
    with pytest.raises(ErrorDeCarga) as error:
        leer_unidades(ruta)
    assert error.value.linea == 3
    assert "unidades.csv, línea 3" in str(error.value)


def test_columna_faltante_se_informa(tmp_path):
    ruta = tmp_path / "unidades.csv"
    ruta.write_text("unidad_id,grupo\nU-1,O+\n", encoding="utf-8")
    with pytest.raises(ErrorDeCarga, match="falta la columna 'componente'"):
        leer_unidades(ruta)


def test_unidad_repetida_se_rechaza(tmp_path):
    carpeta = tmp_path / "datos"
    shutil.copytree(CARPETA_DATOS, carpeta)
    with open(carpeta / "unidades.csv", "a", encoding="utf-8") as archivo:
        archivo.write("U-1001,A+,plasma,2026-10-12,disponible\n")
    with pytest.raises(ErrorDeCarga, match="unidad repetido: U-1001"):
        cargar_banco(carpeta)


def test_archivo_inexistente(tmp_path):
    with pytest.raises(ErrorDeCarga, match="no se encontró"):
        cargar_banco(tmp_path)
