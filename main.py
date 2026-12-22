import sys


def ejecutar() -> int:
    sys.dont_write_bytecode = True
    from banco_sangre.cli import main
    return main()


if __name__ == "__main__":
    raise SystemExit(ejecutar())
