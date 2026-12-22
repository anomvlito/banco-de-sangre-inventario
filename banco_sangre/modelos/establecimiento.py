from dataclasses import dataclass


@dataclass(frozen=True)
class Establecimiento:
    codigo_deis: int
    nombre: str
    region_codigo: int
    comuna_codigo: int
    servicio_salud_codigo: int
