import argparse
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from banco_sangre import parametros as p
from banco_sangre.banco import BancoDeSangre
from banco_sangre.carga import cargar_banco
from banco_sangre.excepciones import ErrorBancoDeSangre, ErrorDeCarga
from banco_sangre.excepciones import DatoInvalido
from banco_sangre.modelos import Componente, EstadoSolicitud, EstadoUnidad, GrupoSanguineo, Solicitud
from banco_sangre.modelos.grupo_sanguineo import GRUPOS_VALIDOS
from banco_sangre.modelos.solicitud import validar_paciente_id, validar_request_id

MUESTRA = 5


@dataclass
class Sesion:
    banco: BancoDeSangre
    ahora: datetime
    detalle: bool = False
    solicitudes_manuales: int = 0


def main(argv: list[str] | None = None) -> int:
    argumentos = _leer_argumentos(argv)
    try:
        banco = cargar_banco(argumentos.datos)
    except ErrorDeCarga as error:
        print(f"No se pudieron cargar los datos: {error}", file=sys.stderr)
        return 1

    print(f"Banco de sangre · ahora: {argumentos.ahora:%d-%m-%Y %H:%M}")
    sesion = Sesion(banco, argumentos.ahora, argumentos.detalle)
    mostrar_resumen_carga(sesion)
    if argumentos.solo_cargar:
        return 0
    _bucle_menu(sesion)
    return 0


def _fecha_hora(texto: str) -> datetime:
    return datetime.strptime(texto, p.FORMATO_FECHA_HORA)


def _leer_argumentos(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inventario del banco de sangre (problema 2).")
    parser.add_argument("--datos", type=Path, default=p.CARPETA_DATOS,
                        help="carpeta del paquete de datos (por defecto: datos/)")
    parser.add_argument("--ahora", type=_fecha_hora, default=p.AHORA_REFERENCIA,
                        help='fecha y hora "AAAA-MM-DD HH:MM" (por defecto: "2026-12-16 15:00")')
    parser.add_argument("--detalle", action="store_true",
                        help="partir mostrando el detalle completo en vez del resumen")
    parser.add_argument("--solo-cargar", action="store_true",
                        help="cargar, mostrar el resumen y salir, sin menú")
    return parser.parse_args(argv)


class Cancelado(Exception):
    pass


def _pedir(etiqueta: str, convertir: Callable[[str], object], defecto: str | None = None):
    while True:
        texto = " ".join(input(etiqueta).split())
        if not texto:
            if defecto is None:
                raise Cancelado
            texto = defecto
        try:
            return convertir(texto)
        except (ErrorBancoDeSangre, ValueError) as error:
            ayuda = f"usar {defecto}" if defecto is not None else "cancelar"
            print(f"  {error}. Intenta de nuevo, o deja vacío para {ayuda}.")


def _elegir(etiqueta: str, valores: list[str], convertir: Callable[[str], object]):
    print(f"{etiqueta}:  " + "  ".join(f"[{i}] {v}" for i, v in enumerate(valores, 1)))

    def por_numero_o_texto(texto: str):
        if texto.isdigit():
            indice = int(texto)
            if not 1 <= indice <= len(valores):
                raise DatoInvalido(f"elige un número entre 1 y {len(valores)}")
            return convertir(valores[indice - 1])
        return convertir(texto)

    return _pedir("  número o texto: ", por_numero_o_texto)


def _cantidad(texto: str) -> int:
    if not texto.isdigit() or int(texto) < 1:
        raise DatoInvalido(f"la cantidad debe ser un número entero mayor que 0, llegó {texto!r}")
    return int(texto)


def _componente(texto: str) -> Componente:
    valor = texto.lower().replace(" ", "_")
    if valor not in {c.value for c in Componente}:
        validos = ", ".join(c.value for c in Componente)
        raise DatoInvalido(f"componente inválido {texto!r}; válidos: {validos}")
    return Componente(valor)


def _fecha(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise DatoInvalido(f"fecha inválida {texto!r}; usa AAAA-MM-DD") from None


def _unidad_existente(sesion: Sesion) -> Callable[[str], str]:
    return lambda texto: sesion.banco.unidad(texto.upper()).unidad_id


def _muestra(textos: list[str], sesion: Sesion) -> str:
    if sesion.detalle or len(textos) <= MUESTRA:
        return ", ".join(textos)
    return ", ".join(textos[:MUESTRA]) + f" y {len(textos) - MUESTRA} más"


def _conteo(contador: Counter) -> str:
    return ", ".join(f"{clave} {n}" for clave, n in sorted(contador.items(), key=lambda x: str(x[0])))


def mostrar_resumen_carga(sesion: Sesion) -> None:
    banco = sesion.banco
    repetidos = banco.request_ids_repetidos()
    print(f"  Unidades: {len(banco.unidades)}")
    print(f"  Solicitudes recibidas: {len(banco.solicitudes)} "
          f"({len(repetidos)} request_id repetidos)")
    print(f"  Donantes: {len(banco.donantes)}")
    print(f"  Establecimientos: {len(banco.establecimientos)}")
    catalogos = ", ".join(f"{n} ({len(c)})" for n, c in banco.catalogos.items())
    print(f"  Catálogos N231: {catalogos}")


def mostrar_inventario(sesion: Sesion) -> None:
    banco = sesion.banco
    conteo = banco.conteo_por_componente_y_estado()
    print(f"\n{'Componente':<16}" + "".join(f"{e:>14}" for e in EstadoUnidad))
    for componente in Componente:
        print(f"{componente:<16}" + "".join(f"{conteo[(componente, e)]:>14}" for e in EstadoUnidad))
    print("\nGlóbulos rojos disponibles y no vencidos por grupo (mínimo entre paréntesis):")
    stock = banco.stock_disponible(sesion.ahora.date())
    for grupo, minimo in banco.umbrales.stock_minimo_globulos_rojos.items():
        print(f"  {str(grupo):<4} {stock[grupo]:>3}  ({minimo})")


def mostrar_solicitudes(sesion: Sesion) -> None:
    banco = sesion.banco
    repetidos = banco.request_ids_repetidos()
    if not sesion.detalle:
        unicas = {s.request_id: s for s in banco.solicitudes}.values()
        print(f"\nSolicitudes: {len(banco.solicitudes)} líneas, {len(unicas)} distintas, "
              f"{sum(s.cantidad for s in unicas)} unidades pedidas")
        print(f"Por grupo del receptor: {_conteo(Counter(str(s.receptor) for s in unicas))}")
        print(f"Repetidas: {', '.join(repetidos)}")
        return
    print(f"\n{'request_id':<10} {'fecha y hora':<17} {'paciente':<8} {'grupo':<5} {'cant.':>5}")
    for s in banco.solicitudes:
        marca = "  (repetida)" if s.request_id in repetidos else ""
        print(f"{s.request_id:<10} {s.fecha_hora:%Y-%m-%d %H:%M} {s.paciente_id:<8} "
              f"{str(s.receptor):<5} {s.cantidad:>5}{marca}")


def mostrar_donantes(sesion: Sesion) -> None:
    hoy = sesion.ahora.date()
    donantes = sesion.banco.donantes
    if not sesion.detalle:
        elegibles = [d for d in donantes if d.elegible_en(hoy)]
        print(f"\nDonantes: {len(donantes)}, elegibles hoy: {len(elegibles)}, "
              f"diferidos: {sum(d.diferido for d in donantes)}")
        print(f"Elegibles por grupo: {_conteo(Counter(str(d.grupo) for d in elegibles))}")
        return
    print(f"\n{'donante':<7} {'grupo':<5} {'última donación':<15} {'diferido':<8} elegible")
    for d in donantes:
        print(f"{d.donante_id:<7} {str(d.grupo):<5} {d.fecha_ultima_donacion.isoformat():<15} "
              f"{'sí' if d.diferido else 'no':<8} {'sí' if d.elegible_en(hoy) else 'no'}")


def mostrar_establecimientos(sesion: Sesion) -> None:
    cat = sesion.banco.catalogos
    for e in sesion.banco.establecimientos:
        print(f"\n{e.nombre} (DEIS {e.codigo_deis})")
        print(f"  Región: {cat['region'].nombre_de(e.region_codigo)}")
        print(f"  Comuna: {cat['comuna'].nombre_de(e.comuna_codigo)}")
        print(f"  Servicio de salud: {cat['servicio_salud'].nombre_de(e.servicio_salud_codigo)}")


def _linea_resultado(solicitud: Solicitud, resultado) -> str:
    detalle = ", ".join(resultado.unidades) or resultado.motivo
    if resultado.estado == EstadoSolicitud.PARCIAL:
        detalle += f" (faltan {resultado.faltan})"
    marca = "  [repetida: sin nueva reserva]" if resultado.repetida else ""
    return (f"{solicitud.fecha_hora:%H:%M} {solicitud.request_id:<10} {str(solicitud.receptor):<5} "
            f"{solicitud.cantidad:>4}  {resultado.estado}: {detalle}{marca}")


def mostrar_procesamiento(sesion: Sesion) -> None:
    procesadas = sesion.banco.procesar_solicitudes()
    if sesion.detalle:
        print(f"\n{'hora':<5} {'request_id':<10} {'grupo':<5} {'pide':>4}  resultado")
        for solicitud, resultado in procesadas:
            print(_linea_resultado(solicitud, resultado))
        return
    nuevas = [(s, r) for s, r in procesadas if not r.repetida]
    print(f"\nProcesadas: {len(procesadas)} líneas")
    print(f"  Resultado: {_conteo(Counter(str(r.estado) for _, r in nuevas))}")
    print(f"  Repetidas sin nueva reserva: {sum(r.repetida for _, r in procesadas)}")
    print(f"  Unidades reservadas: {sum(len(r.unidades) for _, r in nuevas)}")
    problemas = [(s, r) for s, r in nuevas if r.estado != EstadoSolicitud.RESERVADA]
    if problemas:
        print("  No cubiertas por completo:")
        for solicitud, resultado in problemas:
            print("    " + _linea_resultado(solicitud, resultado))


def solicitar_globulos(sesion: Sesion) -> None:
    sugerido = f"REQ-M{sesion.solicitudes_manuales + 1:03d}"
    try:
        request_id = _pedir(f"request_id (Enter = {sugerido}): ",
                            lambda t: validar_request_id(t.upper()), defecto=sugerido)
        paciente = _pedir("paciente, seudónimo (ej. PAC-900): ", lambda t: validar_paciente_id(t.upper()))
        receptor = _elegir("grupo del receptor", list(GRUPOS_VALIDOS), GrupoSanguineo.desde_texto)
        cantidad = _pedir("cantidad de unidades: ", _cantidad)
    except Cancelado:
        print("Solicitud cancelada.")
        return
    if request_id == sugerido:
        sesion.solicitudes_manuales += 1
    solicitud = Solicitud(request_id, sesion.banco.establecimientos[0].codigo_deis, paciente, 7,
                          receptor, Componente.GLOBULOS_ROJOS, cantidad, sesion.ahora)
    try:
        resultado = sesion.banco.solicitar(solicitud, sesion.ahora)
    except ErrorBancoDeSangre as error:
        print(f"No se pudo solicitar: {error}")
        return
    print(_linea_resultado(solicitud, resultado))


def registrar_donacion(sesion: Sesion) -> None:
    try:
        grupo = _elegir("grupo", list(GRUPOS_VALIDOS), GrupoSanguineo.desde_texto)
        componente = _elegir("componente", [c.value for c in Componente], _componente)
        extraccion = _pedir("fecha de extracción AAAA-MM-DD: ", _fecha)
    except Cancelado:
        print("Registro cancelado.")
        return
    try:
        unidad = sesion.banco.registrar_donacion(grupo, componente, extraccion, sesion.ahora)
    except ErrorBancoDeSangre as error:
        print(f"No se pudo registrar: {error}")
        return
    print(f"Registrada {unidad.unidad_id}: {unidad.grupo} {unidad.componente}, "
          f"vence el {unidad.vence.isoformat()}, {unidad.estado}")


def transfundir_unidad(sesion: Sesion) -> None:
    try:
        unidad_id = _pedir("unidad_id a transfundir (ej. U-1102): ", _unidad_existente(sesion))
    except Cancelado:
        print("Transfusión cancelada.")
        return
    try:
        sesion.banco.transfundir(unidad_id, sesion.ahora)
        print(f"{unidad_id} transfundida.")
    except ErrorBancoDeSangre as error:
        print(f"No se pudo transfundir: {error}")


def reasignar_reserva(sesion: Sesion) -> None:
    try:
        actual = _pedir("unidad reservada actual (ej. U-1005): ", _unidad_existente(sesion))
        nueva = _pedir("unidad nueva (ej. U-1037): ", _unidad_existente(sesion))
    except Cancelado:
        print("Reasignación cancelada.")
        return
    try:
        sesion.banco.reasignar(actual, nueva, sesion.ahora)
        print(f"Reserva de {actual} pasó a {nueva}; {actual} vuelve a disponible.")
    except ErrorBancoDeSangre as error:
        print(f"No se pudo reasignar: {error}")


def mostrar_alertas(sesion: Sesion) -> None:
    alertas = sesion.banco.alertas(sesion.ahora)
    print(f"\nUnidades por vencer: {len(alertas.por_vencer)} "
          f"({_conteo(Counter(a.componente for a in alertas.por_vencer))})")
    for a in alertas.por_vencer if sesion.detalle else alertas.por_vencer[:MUESTRA]:
        print(f"  {a.unidad_id:<7} {a.componente:<15} {str(a.grupo):<4} {a.vence.isoformat()}  {a.mensaje}")
    print(f"\nGrupos con stock bajo: {len(alertas.stock_bajo)}")
    for a in alertas.stock_bajo:
        print(f"  {str(a.grupo):<4} {a.mensaje}")
    print(f"\nReasignaciones sugeridas: {len(alertas.reasignaciones)}")
    for s in alertas.reasignaciones if sesion.detalle else alertas.reasignaciones[:MUESTRA]:
        print(f"  {s.mensaje}")


def mostrar_convocatoria(sesion: Sesion) -> None:
    print("\nDonantes elegibles por grupo con stock bajo, en orden de convocatoria:")
    for grupo, donantes in sesion.banco.convocatoria(sesion.ahora).items():
        lista = _muestra([d.donante_id for d in donantes], sesion) or "sin donantes elegibles"
        print(f"  {str(grupo):<4} ({len(donantes)}): {lista}")


def mostrar_recomendacion(sesion: Sesion) -> None:
    sesion.banco.procesar_solicitudes()
    print(f"\n{'grupo':<5} {'demanda 7 días':>14} {'vigentes':>8} {'mínimo':>6} {'pedir':>6}")
    for r in sesion.banco.recomendacion_semanal(sesion.ahora):
        print(f"{str(r.grupo):<5} {r.demanda_semanal:>14} {r.vigentes:>8} {r.minimo:>6} {r.pedir:>6}")


def mostrar_registro(sesion: Sesion) -> None:
    cambios = sesion.banco.registro_de_cambios()
    print(f"\nCambios de estado: {len(cambios)}")
    if not sesion.detalle:
        print(f"  Por tipo: {_conteo(Counter(f'{c.desde}->{c.hacia}' for c in cambios))}")
        print(f"  Últimos {min(MUESTRA, len(cambios))}:")
    for c in cambios if sesion.detalle else cambios[-MUESTRA:]:
        print(f"  {c.fecha_hora:%Y-%m-%d %H:%M} {c.unidad_id:<7} {c.desde} -> {c.hacia}  ({c.motivo})")


OPCIONES: dict[str, tuple[str, Callable[[Sesion], None]]] = {
    "1": ("Ver inventario", mostrar_inventario),
    "2": ("Ver solicitudes recibidas", mostrar_solicitudes),
    "3": ("Ver donantes", mostrar_donantes),
    "4": ("Ver establecimientos", mostrar_establecimientos),
    "5": ("Procesar solicitudes del día", mostrar_procesamiento),
    "6": ("Médico: solicitar glóbulos rojos", solicitar_globulos),
    "7": ("Tecnólogo: registrar donación", registrar_donacion),
    "8": ("Tecnólogo: transfundir una unidad", transfundir_unidad),
    "9": ("Tecnólogo: ver alertas", mostrar_alertas),
    "10": ("Tecnólogo: reasignar una reserva a una unidad de mejor nivel R4", reasignar_reserva),
    "11": ("Coordinadora: convocar donantes para grupos con stock bajo", mostrar_convocatoria),
    "12": ("Recomendación de pedido semanal", mostrar_recomendacion),
    "13": ("Ver registro de cambios de estado", mostrar_registro),
}


def _bucle_menu(sesion: Sesion) -> None:
    while True:
        vista = "detalle" if sesion.detalle else "resumen"
        print(f"\nVista: {vista}  ·  ahora: {sesion.ahora:%d-%m-%Y %H:%M}")
        print("\n".join(f"[{k}] {texto}" for k, (texto, _) in OPCIONES.items()))
        print("[d] Alternar resumen / detalle")
        print("[0] Salir")
        try:
            eleccion = input("Opción: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if eleccion == "0":
            return
        if eleccion == "d":
            sesion.detalle = not sesion.detalle
            continue
        if eleccion not in OPCIONES:
            print("Opción no válida.")
            continue
        try:
            OPCIONES[eleccion][1](sesion)
        except (EOFError, KeyboardInterrupt):
            print()
