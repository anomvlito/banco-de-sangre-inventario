from enum import StrEnum

from ..excepciones import DatoInvalido


class Componente(StrEnum):
    GLOBULOS_ROJOS = "globulos_rojos"
    PLAQUETAS = "plaquetas"
    PLASMA = "plasma"

    @classmethod
    def desde_texto(cls, texto):
        try:
            return cls(str(texto).strip().lower())
        except ValueError:
            raise DatoInvalido(f"componente {texto!r} no válido; use {', '.join(cls)}") from None
