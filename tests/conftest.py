import json
from datetime import date, datetime

import pytest

from banco_sangre.banco import BancoDeSangre
from banco_sangre.carga import cargar_banco
from banco_sangre.modelos import Componente, GrupoSanguineo, Solicitud, Umbrales, Unidad
from banco_sangre.parametros import CARPETA_DATOS

AHORA = datetime(2026, 12, 16, 9, 0)

COMPATIBLES = {
    "O-": {"O-"},
    "O+": {"O-", "O+"},
    "A-": {"O-", "A-"},
    "A+": {"O-", "O+", "A-", "A+"},
    "B-": {"O-", "B-"},
    "B+": {"O-", "O+", "B-", "B+"},
    "AB-": {"O-", "A-", "B-", "AB-"},
    "AB+": {"O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"},
}


@pytest.fixture(scope="session")
def banco():
    return cargar_banco()


@pytest.fixture(scope="session")
def ejemplos():
    with open(CARPETA_DATOS / "ejemplos_aceptacion.json", encoding="utf-8") as archivo:
        return json.load(archivo)


def unidad_de_ejemplo(datos: dict) -> Unidad:
    componente = Componente(datos.get("componente", "globulos_rojos"))
    if "fecha_extraccion" in datos:
        extraccion = date.fromisoformat(datos["fecha_extraccion"])
    else:
        extraccion = date.fromisoformat(datos["vence"]) - componente.vida_util
    return Unidad(datos["unidad_id"], GrupoSanguineo.desde_texto(datos["grupo"]),
                  componente, extraccion)


def banco_con(unidades: list[Unidad]) -> BancoDeSangre:
    return BancoDeSangre(unidades, [], [], [], Umbrales({}, {}), {})


def solicitud(request_id: str, receptor: str, cantidad: int = 1, fecha_hora: datetime = AHORA,
              componente: Componente = Componente.GLOBULOS_ROJOS) -> Solicitud:
    return Solicitud(request_id, 999003, "PAC-1", 7, GrupoSanguineo.desde_texto(receptor),
                     componente, cantidad, fecha_hora)
