from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Establecimiento:
    codigo_deis: int
    nombre: str
    region_codigo: int
    comuna_codigo: int
    servicio_salud_codigo: int


@dataclass(frozen=True)
class Catalogo:
    nombre: str
    valores: Mapping[int, str]

    def __contains__(self, codigo):
        return codigo in self.valores

    def valor(self, codigo):
        return self.valores.get(codigo, "sin descripción")
