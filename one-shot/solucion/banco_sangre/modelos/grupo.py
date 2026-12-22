from dataclasses import dataclass

from ..excepciones import DatoInvalido

TEXTOS_VALIDOS = ("O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+")
ABO_COMPATIBLES = {"O": {"O"}, "A": {"A", "O"}, "B": {"B", "O"}, "AB": {"AB", "A", "B", "O"}}


@dataclass(frozen=True)
class GrupoSanguineo:
    abo: str
    rh: str

    def __post_init__(self):
        if f"{self.abo}{self.rh}" not in TEXTOS_VALIDOS or self.rh not in ("+", "-"):
            raise DatoInvalido(f"grupo {self.abo}{self.rh} no válido; use {', '.join(TEXTOS_VALIDOS)}")

    @classmethod
    def desde_texto(cls, texto):
        limpio = "".join(str(texto).split()).upper()
        if limpio not in TEXTOS_VALIDOS:
            raise DatoInvalido(f"grupo {texto!r} no válido; use {', '.join(TEXTOS_VALIDOS)}")
        return cls(limpio[:-1], limpio[-1])

    def __str__(self):
        return f"{self.abo}{self.rh}"

    def puede_recibir_de(self, donante):
        rh_compatible = self.rh == "+" or donante.rh == "-"
        return rh_compatible and donante.abo in ABO_COMPATIBLES[self.abo]

    def nivel_preferencia(self, donante):
        if not self.puede_recibir_de(donante):
            raise DatoInvalido(f"un receptor {self} no puede recibir {donante}")
        if donante == self:
            return 0
        return 2 if str(donante) == "O-" else 1


GRUPOS = tuple(GrupoSanguineo.desde_texto(texto) for texto in TEXTOS_VALIDOS)
