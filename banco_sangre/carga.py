import csv
import json
from collections.abc import Callable, Iterator
from datetime import date, datetime
from pathlib import Path
from typing import TypeVar

from banco_sangre import parametros as p
from banco_sangre.banco import BancoDeSangre
from banco_sangre.excepciones import DatoInvalido, ErrorDeCarga
from banco_sangre.modelos import (
    Catalogo, Componente, Donante, Establecimiento, EstadoUnidad, GrupoSanguineo,
    Solicitud, Umbrales, Unidad,
)

T = TypeVar("T")


def cargar_banco(carpeta: Path = p.CARPETA_DATOS) -> BancoDeSangre:
    carpeta_catalogos = carpeta / p.CARPETA_CATALOGOS
    catalogos = {
        nombre: leer_catalogo(carpeta_catalogos / archivo, nombre)
        for nombre, archivo in p.ARCHIVOS_CATALOGOS.items()
    }
    try:
        return BancoDeSangre(
            unidades=leer_unidades(carpeta / p.ARCHIVO_UNIDADES),
            solicitudes=leer_solicitudes(carpeta / p.ARCHIVO_SOLICITUDES),
            donantes=leer_donantes(carpeta / p.ARCHIVO_DONANTES),
            establecimientos=leer_establecimientos(carpeta / p.ARCHIVO_ESTABLECIMIENTOS),
            umbrales=leer_umbrales(carpeta / p.ARCHIVO_UMBRALES),
            catalogos=catalogos,
        )
    except DatoInvalido as error:
        raise ErrorDeCarga(carpeta.name, str(error)) from error


def leer_unidades(ruta: Path) -> list[Unidad]:
    return _convertir_filas(ruta, _filas_csv(ruta), lambda f: Unidad(
        unidad_id=f["unidad_id"],
        grupo=GrupoSanguineo.desde_texto(f["grupo"]),
        componente=Componente(f["componente"]),
        fecha_extraccion=date.fromisoformat(f["fecha_extraccion"]),
        estado=EstadoUnidad(f["estado"]),
        reservada_desde=(p.INICIO_RESERVAS_SIN_FECHA
                         if f["estado"] == EstadoUnidad.RESERVADA else None),
    ))


def leer_solicitudes(ruta: Path) -> list[Solicitud]:
    return _convertir_filas(ruta, _filas_jsonl(ruta), lambda f: Solicitud(
        request_id=f["request_id"],
        establecimiento_deis=int(f["establecimiento_deis"]),
        paciente_id=f["paciente_id"],
        tipo_identificador=int(f["tipo_identificador"]),
        receptor=GrupoSanguineo.desde_texto(f["receptor_grupo"]),
        componente=Componente(f["componente"]),
        cantidad=int(f["cantidad"]),
        fecha_hora=datetime.strptime(f["fecha_hora"], p.FORMATO_FECHA_HORA),
    ))


def leer_donantes(ruta: Path) -> list[Donante]:
    return _convertir_filas(ruta, _filas_csv(ruta), lambda f: Donante(
        donante_id=f["donante_id"],
        grupo=GrupoSanguineo.desde_texto(f["grupo"]),
        fecha_ultima_donacion=date.fromisoformat(f["fecha_ultima_donacion"]),
        diferido=_si_no(f["diferido"]),
    ))


def leer_establecimientos(ruta: Path) -> list[Establecimiento]:
    return _convertir_filas(ruta, _filas_csv(ruta), lambda f: Establecimiento(
        codigo_deis=int(f["codigo_deis"]),
        nombre=f["nombre"],
        region_codigo=int(f["region_codigo"]),
        comuna_codigo=int(f["comuna_codigo"]),
        servicio_salud_codigo=int(f["servicio_salud_codigo"]),
    ))


def leer_umbrales(ruta: Path) -> Umbrales:
    datos = _leer_json(ruta)
    try:
        return Umbrales(
            stock_minimo_globulos_rojos={
                GrupoSanguineo.desde_texto(grupo): int(minimo)
                for grupo, minimo in datos["umbral_stock_disponible_por_grupo"].items()
            },
            dias_alerta_vencimiento={
                Componente(componente): int(dias)
                for componente, dias in datos["alerta_vencimiento_dias"].items()
            },
        )
    except (KeyError, ValueError, DatoInvalido) as error:
        raise ErrorDeCarga(ruta.name, _motivo(error)) from error


def leer_catalogo(ruta: Path, nombre: str) -> Catalogo:
    filas = _filas_csv(ruta, separador=";", codificacion="utf-8-sig")
    pares = _convertir_filas(ruta, filas, lambda f: (int(f["Código"]), f["Valor"]))
    return Catalogo(nombre, dict(pares))


def _filas_csv(
    ruta: Path, separador: str = ",", codificacion: str = "utf-8"
) -> Iterator[tuple[int, dict[str, str]]]:
    try:
        with open(ruta, encoding=codificacion, newline="") as archivo:
            lector = csv.DictReader(archivo, delimiter=separador)
            for fila in lector:
                yield lector.line_num, fila
    except FileNotFoundError:
        raise ErrorDeCarga(ruta.name, "no se encontró el archivo") from None


def _filas_jsonl(ruta: Path) -> Iterator[tuple[int, dict]]:
    try:
        with open(ruta, encoding="utf-8") as archivo:
            for numero, linea in enumerate(archivo, start=1):
                if not linea.strip():
                    continue
                try:
                    yield numero, json.loads(linea)
                except json.JSONDecodeError as error:
                    raise ErrorDeCarga(ruta.name, f"JSON inválido ({error.msg})", numero) from error
    except FileNotFoundError:
        raise ErrorDeCarga(ruta.name, "no se encontró el archivo") from None


def _leer_json(ruta: Path) -> dict:
    try:
        with open(ruta, encoding="utf-8") as archivo:
            return json.load(archivo)
    except FileNotFoundError:
        raise ErrorDeCarga(ruta.name, "no se encontró el archivo") from None
    except json.JSONDecodeError as error:
        raise ErrorDeCarga(ruta.name, f"JSON inválido ({error.msg})", error.lineno) from error


def _convertir_filas(
    ruta: Path, filas: Iterator[tuple[int, dict]], convertir: Callable[[dict], T]
) -> list[T]:
    objetos = []
    for numero, fila in filas:
        try:
            objetos.append(convertir(fila))
        except (KeyError, ValueError, DatoInvalido) as error:
            raise ErrorDeCarga(ruta.name, _motivo(error), numero) from error
    return objetos


def _si_no(texto: str) -> bool:
    valor = texto.strip().lower()
    if valor not in ("si", "no"):
        raise DatoInvalido(f"se esperaba 'si' o 'no', llegó {texto!r}")
    return valor == "si"


def _motivo(error: Exception) -> str:
    if isinstance(error, KeyError):
        return f"falta la columna {error.args[0]!r}"
    return str(error)
