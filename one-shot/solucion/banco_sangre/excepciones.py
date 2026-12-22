class ErrorBancoDeSangre(Exception):
    pass


class DatoInvalido(ErrorBancoDeSangre):
    pass


class ErrorDeCarga(ErrorBancoDeSangre):
    pass


class TransicionInvalida(ErrorBancoDeSangre):
    pass


class SolicitudConflictiva(ErrorBancoDeSangre):
    pass


class UnidadVencida(ErrorBancoDeSangre):
    pass


class ReasignacionInvalida(ErrorBancoDeSangre):
    pass
