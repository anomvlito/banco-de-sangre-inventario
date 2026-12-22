import csv
import json
from datetime import datetime
from pathlib import Path

from . import parametros
from .banco import BancoDeSangre
from .excepciones import DatoInvalido, ErrorDeCarga
from .modelos import (
    Catalogo,
    Componente,
    Donante,
    Establecimiento,
    EstadoUnidad,
    GrupoSanguineo,
    Solicitud,
    Umbrales,
    Unidad,
)

CATALOGOS = {
    "tipo_identificador": "tipo_identificador_v1.0.0.csv",
    "region": "region_v1.0.0.csv",
    "comuna": "comuna_v1.0.0.csv",
    "servicio_salud": "servicios_salud_v1.0.0.csv",
}
FORMATO_FECHA = "%Y-%m-%d"
FORMATO_FECHA_HORA = "%Y-%m-%d %H:%M"


def leer_fecha(texto):
    return _leer_momento(texto, FORMATO_FECHA, "AAAA-MM-DD").date()


def leer_fecha_hora(texto):
    return _leer_momento(texto, FORMATO_FECHA_HORA, "AAAA-MM-DD HH:MM")


def cargar_banco(carpeta=parametros.CARPETA_DATOS):
    carpeta = Path(carpeta)
    catalogos = {
        nombre: Catalogo(nombre, dict(_leer_csv(
            carpeta / "codigos_n231" / archivo, ("Código", "Valor"),
            lambda fila: (_entero(fila["Código"], "Código"), fila["Valor"]),
            clave=lambda par: par[0], separador=";")))
        for nombre, archivo in CATALOGOS.items()
    }
    establecimientos = _leer_csv(
        carpeta / "establecimientos.csv",
        ("codigo_deis", "nombre", "region_codigo", "comuna_codigo", "servicio_salud_codigo"),
        lambda fila: _establecimiento(fila, catalogos), clave=lambda e: e.codigo_deis)
    unidades = _leer_csv(
        carpeta / "unidades.csv", ("unidad_id", "grupo", "componente", "fecha_extraccion", "estado"),
        _unidad, clave=lambda u: u.unidad_id)
    donantes = _leer_csv(
        carpeta / "donantes.csv", ("donante_id", "grupo", "fecha_ultima_donacion", "diferido"),
        _donante, clave=lambda d: d.donante_id)
    codigos = {e.codigo_deis for e in establecimientos}
    solicitudes = _leer_solicitudes(carpeta / "solicitudes.jsonl", codigos, catalogos)
    umbrales = _leer_umbrales(carpeta / "umbrales.json")
    return BancoDeSangre(unidades, solicitudes, donantes, establecimientos, umbrales, catalogos)


def _leer_momento(texto, formato, descripcion):
    try:
        momento = datetime.strptime(str(texto), formato)
    except ValueError:
        momento = None
    if momento is None or momento.strftime(formato) != texto:
        raise DatoInvalido(f"fecha {texto!r} no válida; use {descripcion}")
    return momento


def _leer_texto(ruta):
    try:
        return ruta.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise ErrorDeCarga(f"{ruta.name}: no se puede leer ({type(error).__name__})") from error


def _leer_csv(ruta, columnas, convertir, clave, separador=","):
    lector = csv.DictReader(_leer_texto(ruta).splitlines(), delimiter=separador)
    faltantes = [columna for columna in columnas if columna not in (lector.fieldnames or [])]
    if faltantes:
        raise ErrorDeCarga(f"{ruta.name}, línea 1: faltan las columnas {', '.join(faltantes)}")
    objetos, vistos = [], set()
    for fila in lector:
        try:
            if None in fila or any(not (fila[columna] or "").strip() for columna in columnas):
                raise DatoInvalido("la fila tiene campos vacíos, faltantes o sobrantes")
            objeto = convertir(fila)
            if clave(objeto) in vistos:
                raise DatoInvalido(f"identificador repetido {clave(objeto)}")
        except DatoInvalido as error:
            raise ErrorDeCarga(f"{ruta.name}, línea {lector.line_num}: {error}") from error
        vistos.add(clave(objeto))
        objetos.append(objeto)
    return objetos


def _entero(texto, campo):
    try:
        return int(texto)
    except ValueError:
        raise DatoInvalido(f"{campo} {texto!r} no es un número entero") from None


def _exigir_codigo(catalogos, nombre, codigo):
    if codigo not in catalogos[nombre]:
        raise DatoInvalido(f"el código {codigo!r} no existe en el catálogo {nombre}")


def _establecimiento(fila, catalogos):
    establecimiento = Establecimiento(
        _entero(fila["codigo_deis"], "codigo_deis"), fila["nombre"],
        _entero(fila["region_codigo"], "region_codigo"),
        _entero(fila["comuna_codigo"], "comuna_codigo"),
        _entero(fila["servicio_salud_codigo"], "servicio_salud_codigo"))
    _exigir_codigo(catalogos, "region", establecimiento.region_codigo)
    _exigir_codigo(catalogos, "comuna", establecimiento.comuna_codigo)
    _exigir_codigo(catalogos, "servicio_salud", establecimiento.servicio_salud_codigo)
    return establecimiento


def _unidad(fila):
    try:
        estado = EstadoUnidad(fila["estado"])
    except ValueError:
        raise DatoInvalido(f"estado {fila['estado']!r} no válido; use {', '.join(EstadoUnidad)}") from None
    desde = parametros.INICIO_RESERVAS_SIN_FECHA if estado == EstadoUnidad.RESERVADA else None
    return Unidad(fila["unidad_id"], GrupoSanguineo.desde_texto(fila["grupo"]),
                  Componente.desde_texto(fila["componente"]), leer_fecha(fila["fecha_extraccion"]),
                  estado, desde)


def _donante(fila):
    if fila["diferido"] not in ("si", "no"):
        raise DatoInvalido(f"diferido {fila['diferido']!r} no válido; use si o no")
    return Donante(fila["donante_id"], GrupoSanguineo.desde_texto(fila["grupo"]),
                   leer_fecha(fila["fecha_ultima_donacion"]), fila["diferido"] == "si")


def _leer_solicitudes(ruta, establecimientos, catalogos):
    solicitudes = []
    for numero, linea in enumerate(_leer_texto(ruta).split("\n"), start=1):
        if not linea.strip():
            continue
        try:
            solicitud = _solicitud(json.loads(linea))
            _exigir_codigo(catalogos, "tipo_identificador", solicitud.tipo_identificador)
            if solicitud.establecimiento_deis not in establecimientos:
                raise DatoInvalido(f"establecimiento {solicitud.establecimiento_deis!r} desconocido")
        except KeyError as error:
            raise ErrorDeCarga(f"{ruta.name}, línea {numero}: falta el campo {error}") from error
        except (json.JSONDecodeError, TypeError) as error:
            raise ErrorDeCarga(f"{ruta.name}, línea {numero}: no es un objeto JSON válido") from error
        except DatoInvalido as error:
            raise ErrorDeCarga(f"{ruta.name}, línea {numero}: {error}") from error
        solicitudes.append(solicitud)
    return solicitudes


def _solicitud(campos):
    return Solicitud(
        campos["request_id"], campos["establecimiento_deis"], campos["paciente_id"],
        campos["tipo_identificador"], GrupoSanguineo.desde_texto(campos["receptor_grupo"]),
        Componente.desde_texto(campos["componente"]), campos["cantidad"],
        leer_fecha_hora(campos["fecha_hora"]))


def _leer_umbrales(ruta):
    try:
        campos = json.loads(_leer_texto(ruta))
        minimos = {GrupoSanguineo.desde_texto(grupo): _no_negativo(valor)
                   for grupo, valor in campos["umbral_stock_disponible_por_grupo"].items()}
        dias = {Componente.desde_texto(componente): _no_negativo(valor)
                for componente, valor in campos["alerta_vencimiento_dias"].items()}
    except json.JSONDecodeError as error:
        raise ErrorDeCarga(f"{ruta.name}, línea {error.lineno}: no es un JSON válido") from error
    except (KeyError, TypeError, AttributeError) as error:
        raise ErrorDeCarga(f"{ruta.name}: falta un campo o tiene otro formato ({error})") from error
    except DatoInvalido as error:
        raise ErrorDeCarga(f"{ruta.name}: {error}") from error
    return Umbrales(minimos, dias)


def _no_negativo(valor):
    if type(valor) is not int or valor < 0:
        raise DatoInvalido(f"umbral {valor!r} no válido; use un entero de 0 o más")
    return valor
