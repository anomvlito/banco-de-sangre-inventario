import argparse
from collections import Counter

from . import parametros
from .carga import cargar_banco, leer_fecha, leer_fecha_hora
from .excepciones import DatoInvalido, ErrorBancoDeSangre
from .modelos import GRUPOS, Componente, EstadoUnidad, GrupoSanguineo, Solicitud

EJEMPLOS = 5
REQUEST_ID_POR_DEFECTO = "REQ-M001"
TIPO_HISTORIA_CLINICA = 7
MENU = """
 1 Inventario                   8 Transfundir
 2 Solicitudes                  9 Alertas
 3 Donantes                    10 Reasignar
 4 Establecimientos            11 Convocar donantes
 5 Procesar solicitudes        12 Recomendación semanal
 6 Médico solicita             13 Registro de cambios
 7 Tecnólogo registra donación  d Alternar resumen y detalle
 0 Salir"""


class Cancelado(Exception):
    pass


def main(argumentos=None):
    opciones = _leer_opciones(argumentos)
    try:
        banco = cargar_banco(opciones.datos)
    except ErrorBancoDeSangre as error:
        print(f"No se cargaron los datos. {error}")
        return 1
    print(f"Datos cargados: {len(banco.unidades)} unidades, {len(banco.solicitudes)} solicitudes, "
          f"{len(banco.donantes)} donantes.")
    if not opciones.solo_cargar:
        Menu(banco, opciones.ahora, opciones.detalle).ejecutar()
    return 0


def _leer_opciones(argumentos):
    lector = argparse.ArgumentParser(description="Inventario del banco de sangre")
    lector.add_argument("--ahora", type=_momento, default=parametros.AHORA_POR_DEFECTO,
                        metavar='"AAAA-MM-DD HH:MM"', help="fecha y hora con que se evalúan las reglas")
    lector.add_argument("--datos", default=parametros.CARPETA_DATOS, help="carpeta con los archivos de datos")
    lector.add_argument("--detalle", action="store_true", help="partir mostrando el detalle")
    lector.add_argument("--solo-cargar", action="store_true", help="validar los datos y terminar")
    return lector.parse_args(argumentos)


def _momento(texto):
    try:
        return leer_fecha_hora(texto)
    except DatoInvalido as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def _conteo(valores):
    return ", ".join(f"{valor}: {cantidad}" for valor, cantidad in Counter(map(str, valores)).items()) or "ninguno"


def _elegir_de(opciones, convertir):
    def convertir_respuesta(texto):
        if texto.isdecimal() and 1 <= int(texto) <= len(opciones):
            return opciones[int(texto) - 1]
        return convertir(texto)
    return convertir_respuesta


def _numeradas(opciones):
    return "  ".join(f"{numero} {opcion}" for numero, opcion in enumerate(opciones, start=1))


def _cantidad(texto):
    if not texto.isdecimal() or int(texto) < 1:
        raise DatoInvalido(f"cantidad {texto!r} no válida; use un entero de 1 o más")
    return int(texto)


class Menu:
    def __init__(self, banco, ahora, detalle=False):
        self.banco = banco
        self.ahora = ahora
        self.detalle = detalle
        self.acciones = {
            "1": self.inventario, "2": self.solicitudes, "3": self.donantes, "4": self.establecimientos,
            "5": self.procesar, "6": self.solicitar, "7": self.donar, "8": self.transfundir,
            "9": self.alertas, "10": self.reasignar, "11": self.convocar, "12": self.recomendar,
            "13": self.registro, "d": self.alternar,
        }

    def ejecutar(self):
        while True:
            print(f"\nBanco de sangre, {self.ahora:%Y-%m-%d %H:%M}, vista {'detalle' if self.detalle else 'resumen'}")
            print(MENU)
            try:
                opcion = input("Opción: ").strip().lower()
                if opcion == "0":
                    return
                if opcion not in self.acciones:
                    print("Opción no válida. Use un número del 0 al 13 o la letra d.")
                    continue
                print()
                self.acciones[opcion]()
            except Cancelado:
                print("Operación cancelada.")
            except ErrorBancoDeSangre as error:
                print(f"Rechazado: {error}")
            except (EOFError, KeyboardInterrupt):
                print()
                return

    def alternar(self):
        self.detalle = not self.detalle
        print(f"Vista en {'detalle' if self.detalle else 'resumen'}.")

    def inventario(self):
        hoy = self.ahora.date()
        unidades = self.banco.unidades
        vencidas = [u for u in unidades if u.en_inventario and u.vencida_en(hoy)]
        print(f"Unidades: {len(unidades)}")
        print(f"Por estado: {_conteo(u.estado for u in unidades)}")
        print(f"Por componente: {_conteo(u.componente for u in unidades)}")
        print(f"Vencidas sin descartar todavía: {len(vencidas)}")
        stock = self.banco.stock_disponible(hoy)
        print("Glóbulos rojos disponibles: " + ", ".join(f"{g}: {n}" for g, n in stock.items()))
        self._listar([self._linea_unidad(u) for u in unidades])

    def solicitudes(self):
        solicitudes = self.banco.solicitudes
        ids = Counter(s.request_id for s in solicitudes)
        print(f"Solicitudes: {len(solicitudes)}, de ellas {len(solicitudes) - len(ids)} son reenvíos")
        print(f"Por receptor: {_conteo(s.receptor for s in solicitudes)}")
        self._listar([
            f"{s.request_id}  {s.fecha_hora:%Y-%m-%d %H:%M}  {s.paciente_id}  receptor {s.receptor}  "
            f"{s.componente}  cantidad {s.cantidad}" for s in solicitudes])

    def donantes(self):
        donantes = self.banco.donantes
        elegibles = self.banco.donantes_elegibles(self.ahora.date())
        print(f"Donantes: {len(donantes)}, elegibles {len(elegibles)}, diferidos {sum(d.diferido for d in donantes)}")
        print(f"Elegibles por grupo: {_conteo(d.grupo for d in elegibles)}")
        self._listar([
            f"{self._linea_donante(d)}  {'elegible' if d.elegible_en(self.ahora.date()) else 'no elegible'}"
            for d in donantes])

    def establecimientos(self):
        catalogos = self.banco.catalogos
        establecimientos = self.banco.establecimientos
        print(f"Establecimientos: {len(establecimientos)}")
        self._listar([
            f"{e.codigo_deis}  {e.nombre}  {catalogos['region'].valor(e.region_codigo)}, "
            f"{catalogos['comuna'].valor(e.comuna_codigo)}, "
            f"{catalogos['servicio_salud'].valor(e.servicio_salud_codigo)}" for e in establecimientos])

    def procesar(self):
        procesadas = self.banco.procesar_solicitudes()
        nuevas = [r for _, r in procesadas if not r.repetida]
        print(f"Procesadas: {len(procesadas)}, nuevas {len(nuevas)}, reenvíos {len(procesadas) - len(nuevas)}")
        print(f"Resultado de las nuevas: {_conteo(r.estado for r in nuevas)}")
        print(f"Unidades reservadas para las nuevas: {sum(len(r.unidades) for r in nuevas)}")
        for resultado in nuevas:
            if resultado.faltan:
                print(f"Problema: {self._linea_resultado(resultado)}")
        self._listar([self._linea_resultado(r) for _, r in procesadas])

    def solicitar(self):
        request_id = self._pedir_request_id()
        paciente = self._preguntar("Paciente (PAC-número): ", self._validador("paciente_id"))
        grupo = self._pedir_grupo("Grupo del receptor")
        cantidad = self._preguntar("Cantidad de unidades: ", _cantidad)
        solicitud = self._armar_solicitud(
            request_id=request_id, paciente_id=paciente, receptor=grupo, cantidad=cantidad)
        print(self._linea_resultado(self.banco.solicitar(solicitud, self.ahora)))

    def donar(self):
        grupo = self._pedir_grupo("Grupo del donante")
        componentes = tuple(Componente)
        print(_numeradas(componentes))
        componente = self._preguntar("Componente: ", _elegir_de(componentes, Componente.desde_texto))
        while True:
            fecha = self._preguntar("Fecha de extracción (AAAA-MM-DD): ", leer_fecha)
            try:
                unidad = self.banco.registrar_donacion(grupo, componente, fecha, self.ahora)
                break
            except DatoInvalido as error:
                print(f"Dato no válido: {error}")
        print(f"Donación registrada: {self._linea_unidad(unidad)}")

    def transfundir(self):
        self.banco.liberar_reservas_expiradas(self.ahora)
        reservadas = [u for u in self.banco.unidades if u.estado == EstadoUnidad.RESERVADA]
        print(f"Unidades reservadas: {len(reservadas)}")
        self._listar([self._linea_unidad(u) for u in reservadas])
        unidad = self._preguntar("Unidad a transfundir: ", self._buscar_unidad)
        self.banco.transfundir(unidad.unidad_id, self.ahora)
        print(self._linea_unidad(unidad))

    def alertas(self):
        alertas = self.banco.alertas(self.ahora)
        print(f"Disponibles por vencer: {len(alertas.por_vencer)}")
        self._listar([f"{a.unidad_id}  {a.grupo}  {a.componente}  {a.mensaje}" for a in alertas.por_vencer])
        print(f"Grupos bajo su mínimo: {len(alertas.stock_bajo)}")
        for alerta in alertas.stock_bajo:
            print(f"  {alerta.grupo}: {alerta.disponibles} disponibles, mínimo {alerta.minimo}")
        print(f"Reasignaciones sugeridas: {len(alertas.reasignaciones)}")
        self._listar([self._linea_sugerencia(s) for s in alertas.reasignaciones])

    def reasignar(self):
        sugerencias = self.banco.alertas(self.ahora).reasignaciones
        if not sugerencias:
            print("No hay reasignaciones sugeridas.")
            return
        for numero, sugerencia in enumerate(sugerencias, start=1):
            print(f"  {numero}  {self._linea_sugerencia(sugerencia)}")
        elegida = self._preguntar("Número de la sugerencia que confirma: ",
                                  _elegir_de(sugerencias, self._rechazar_opcion))
        self.banco.reasignar(elegida.unidad_actual, elegida.unidad_sugerida, self.ahora)
        print(self._linea_unidad(self.banco.unidad(elegida.unidad_sugerida)))
        print(self._linea_unidad(self.banco.unidad(elegida.unidad_actual)))

    def convocar(self):
        convocatoria = self.banco.convocatoria(self.ahora)
        print(f"Grupos en alerta: {len(convocatoria)}")
        for grupo, donantes in convocatoria.items():
            print(f"{grupo}: {len(donantes)} donantes elegibles")
            self._listar([self._linea_donante(d) for d in donantes])

    def recomendar(self):
        recomendaciones = self.banco.recomendacion_semanal(self.ahora)
        print(f"Unidades de glóbulos rojos por pedir esta semana: {sum(r.pedir for r in recomendaciones)}")
        if not any(r.demanda_semanal for r in recomendaciones):
            print("Sin solicitudes procesadas: la demanda cuenta como 0. Use antes la opción 5.")
        for r in recomendaciones:
            formula = f"  (mínimo {r.minimo} + demanda {r.demanda_semanal} - vigentes {r.vigentes})"
            print(f"  {r.grupo}: pedir {r.pedir}{formula if self.detalle else ''}")
        print("La demanda se proyecta desde las solicitudes atendidas. No es un pronóstico.")

    def registro(self):
        cambios = self.banco.registro_de_cambios()
        print(f"Cambios de estado: {len(cambios)}")
        print(f"Por tipo: {_conteo(f'{c.desde} a {c.hacia}' for c in cambios)}")
        self._listar([f"{c.fecha_hora:%Y-%m-%d %H:%M}  {c.unidad_id}  {c.desde} a {c.hacia}  {c.motivo}"
                      for c in cambios])

    def _listar(self, lineas):
        visibles = lineas if self.detalle else lineas[:EJEMPLOS]
        for linea in visibles:
            print(f"  {linea}")
        if len(visibles) < len(lineas):
            print(f"  y {len(lineas) - len(visibles)} más (d muestra el detalle)")

    def _linea_unidad(self, unidad):
        reserva = f"  para {unidad.reservada_para}" if unidad.reservada_para else ""
        return (f"{unidad.unidad_id}  {unidad.grupo}  {unidad.componente}  vence {unidad.vence}  "
                f"{unidad.estado}{reserva}")

    def _linea_donante(self, donante):
        return f"{donante.donante_id}  {donante.grupo}  última donación {donante.fecha_ultima_donacion}"

    def _linea_resultado(self, resultado):
        partes = [resultado.request_id, str(resultado.estado), ", ".join(resultado.unidades) or "sin unidades"]
        if resultado.faltan:
            partes.append(f"faltan {resultado.faltan}")
        if resultado.motivo:
            partes.append(resultado.motivo)
        if resultado.repetida:
            partes.append("reenvío")
        return "  ".join(partes)

    def _linea_sugerencia(self, sugerencia):
        actual = self.banco.unidad(sugerencia.unidad_actual)
        nueva = self.banco.unidad(sugerencia.unidad_sugerida)
        return (f"{sugerencia.request_id}: cambiar {actual.unidad_id} ({actual.grupo}) "
                f"por {nueva.unidad_id} ({nueva.grupo})")

    def _preguntar(self, texto, convertir):
        while True:
            respuesta = input(texto).strip()
            if not respuesta:
                raise Cancelado
            try:
                return convertir(respuesta)
            except DatoInvalido as error:
                print(f"Dato no válido: {error}")

    def _pedir_request_id(self):
        validar = self._validador("request_id")
        while True:
            respuesta = input(f"request_id (vacío usa {REQUEST_ID_POR_DEFECTO}): ").strip()
            try:
                return validar(respuesta or REQUEST_ID_POR_DEFECTO)
            except DatoInvalido as error:
                print(f"Dato no válido: {error}")

    def _pedir_grupo(self, texto):
        print(_numeradas(GRUPOS))
        return self._preguntar(f"{texto}: ", _elegir_de(GRUPOS, GrupoSanguineo.desde_texto))

    def _validador(self, campo):
        def validar(texto):
            return getattr(self._armar_solicitud(**{campo: texto.upper()}), campo)
        return validar

    def _armar_solicitud(self, **campos):
        establecimientos = self.banco.establecimientos
        if not establecimientos:
            raise DatoInvalido("no hay un establecimiento cargado que pueda solicitar")
        base = {
            "request_id": REQUEST_ID_POR_DEFECTO, "establecimiento_deis": establecimientos[0].codigo_deis,
            "paciente_id": "PAC-0", "tipo_identificador": TIPO_HISTORIA_CLINICA, "receptor": GRUPOS[0],
            "componente": Componente.GLOBULOS_ROJOS, "cantidad": 1, "fecha_hora": self.ahora,
        }
        return Solicitud(**(base | campos))

    def _buscar_unidad(self, texto):
        return self.banco.unidad(texto.upper())

    def _rechazar_opcion(self, texto):
        raise DatoInvalido(f"{texto!r} no es una de las sugerencias numeradas")
