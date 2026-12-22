class ErrorBancoDeSangre(Exception):
    pass


class DatoInvalido(ErrorBancoDeSangre):
    pass


class ErrorDeCarga(ErrorBancoDeSangre):
    def __init__(self, archivo: str, motivo: str, linea: int | None = None) -> None:
        self.archivo = archivo
        self.linea = linea
        self.motivo = motivo
        ubicacion = f"{archivo}, línea {linea}" if linea is not None else archivo
        super().__init__(f"{ubicacion}: {motivo}")


class TransicionInvalida(ErrorBancoDeSangre):
    pass


class SolicitudConflictiva(ErrorBancoDeSangre):
    pass


class UnidadVencida(ErrorBancoDeSangre):
    pass


class ReasignacionInvalida(ErrorBancoDeSangre):
    pass
