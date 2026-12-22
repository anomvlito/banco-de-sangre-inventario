from banco_sangre.excepciones import DatoInvalido


class Catalogo:
    def __init__(self, nombre: str, valores: dict[int, str]) -> None:
        self.nombre = nombre
        self._valores = dict(valores)

    def nombre_de(self, codigo: int) -> str:
        try:
            return self._valores[codigo]
        except KeyError:
            raise DatoInvalido(f"código {codigo} no existe en el catálogo {self.nombre}") from None

    def __contains__(self, codigo: object) -> bool:
        return codigo in self._valores

    def __len__(self) -> int:
        return len(self._valores)
