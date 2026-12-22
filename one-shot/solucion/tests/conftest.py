import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from banco_sangre.banco import BancoDeSangre
from banco_sangre.carga import cargar_banco
from banco_sangre.modelos import Componente, GrupoSanguineo, Solicitud, Umbrales, Unidad

DATOS = Path(__file__).resolve().parent.parent / "datos"
AHORA = datetime(2026, 12, 16, 9, 0)
VIDA_UTIL = {"globulos_rojos": 42, "plaquetas": 5, "plasma": 365}


def grupo(texto):
    return GrupoSanguineo.desde_texto(texto)


def crear_unidad(unidad_id, texto_grupo, vence, componente="globulos_rojos"):
    vence = date.fromisoformat(vence) if isinstance(vence, str) else vence
    extraccion = vence - timedelta(days=VIDA_UTIL[componente])
    return Unidad(unidad_id, grupo(texto_grupo), Componente(componente), extraccion)


def crear_solicitud(request_id, receptor, cantidad=1, componente="globulos_rojos", fecha_hora=AHORA, paciente="PAC-1"):
    return Solicitud(request_id, 999003, paciente, 7, grupo(receptor), Componente(componente), cantidad, fecha_hora)


def crear_banco(unidades=(), solicitudes=(), donantes=(), minimos=None, dias=None):
    umbrales = Umbrales({grupo(g): n for g, n in (minimos or {}).items()},
                        {Componente(c): n for c, n in (dias or {}).items()})
    return BancoDeSangre(unidades, solicitudes, donantes, [], umbrales, {})


@pytest.fixture
def ejemplos():
    return json.loads((DATOS / "ejemplos_aceptacion.json").read_text(encoding="utf-8"))


@pytest.fixture
def referencia(ejemplos):
    return datetime.fromisoformat(ejemplos["fecha_referencia"]).replace(hour=9)


@pytest.fixture
def banco_real():
    return cargar_banco()
