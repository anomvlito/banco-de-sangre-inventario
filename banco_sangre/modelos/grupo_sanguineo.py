from dataclasses import dataclass

from banco_sangre.excepciones import DatoInvalido

GRUPOS_ABO = ("O", "A", "B", "AB")
FACTORES_RH = ("+", "-")
GRUPOS_VALIDOS = tuple(f"{abo}{rh}" for abo in GRUPOS_ABO for rh in ("-", "+"))


@dataclass(frozen=True)
class GrupoSanguineo:
    abo: str
    rh: str

    def __post_init__(self) -> None:
        if self.abo not in GRUPOS_ABO or self.rh not in FACTORES_RH:
            raise DatoInvalido(f"grupo sanguíneo inválido: {self.abo}{self.rh}")

    @classmethod
    def desde_texto(cls, texto: str) -> "GrupoSanguineo":
        normalizado = "".join(texto.split()).upper()
        if normalizado not in GRUPOS_VALIDOS:
            raise DatoInvalido(
                f"grupo sanguíneo inválido: {texto.strip()!r}; válidos: {', '.join(GRUPOS_VALIDOS)}")
        return cls(abo=normalizado[:-1], rh=normalizado[-1])

    def puede_recibir_de(self, donante: "GrupoSanguineo") -> bool:
        abo_compatible = donante.abo in ("O", self.abo) or self.abo == "AB"
        rh_compatible = self.rh == "+" or donante.rh == "-"
        return abo_compatible and rh_compatible

    def nivel_preferencia(self, donante: "GrupoSanguineo") -> int:
        if donante == self:
            return 0
        if not donante.es_o_negativo:
            return 1
        return 2

    @property
    def es_o_negativo(self) -> bool:
        return self.abo == "O" and self.rh == "-"

    def __str__(self) -> str:
        return f"{self.abo}{self.rh}"
