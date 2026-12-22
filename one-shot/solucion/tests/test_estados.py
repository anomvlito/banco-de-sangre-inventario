from datetime import date, datetime, timedelta

import pytest
from conftest import AHORA, crear_banco, crear_solicitud, crear_unidad

from banco_sangre.excepciones import DatoInvalido, ReasignacionInvalida, TransicionInvalida, UnidadVencida
from banco_sangre.modelos import EstadoUnidad, Unidad

MEDIANOCHE = datetime(2026, 12, 17, 0, 0)


def unidad_en(estado):
    base = crear_unidad("U-1", "O+", "2026-12-30")
    return Unidad("U-1", base.grupo, base.componente, base.fecha_extraccion, EstadoUnidad(estado),
                  AHORA if estado == "reservada" else None)


@pytest.mark.parametrize("estado, operacion", [
    ("disponible", "transfundir"), ("disponible", "liberar"), ("reservada", "reservar"),
    ("transfundida", "reservar"), ("transfundida", "liberar"), ("transfundida", "transfundir"),
    ("transfundida", "descartar"), ("descartada", "reservar"), ("descartada", "liberar"),
    ("descartada", "transfundir"), ("descartada", "descartar"),
])
def test_r2_transiciones_invalidas_se_rechazan(estado, operacion):
    unidad = unidad_en(estado)
    argumentos = {"transfundir": (AHORA,), "liberar": (AHORA, "x"), "descartar": (AHORA, "x"),
                  "reservar": ("REQ-2", AHORA)}[operacion]
    with pytest.raises(TransicionInvalida):
        getattr(unidad, operacion)(*argumentos)
    assert unidad.estado == estado
    assert unidad.historial == ()


@pytest.mark.parametrize("estado, operacion, argumentos, final", [
    ("disponible", "reservar", ("REQ-1", AHORA), "reservada"),
    ("disponible", "descartar", (AHORA, "dada de baja"), "descartada"),
    ("reservada", "liberar", (AHORA, "x"), "disponible"),
    ("reservada", "transfundir", (AHORA,), "transfundida"),
    ("reservada", "descartar", (AHORA, "dada de baja"), "descartada"),
])
def test_r2_transiciones_validas(estado, operacion, argumentos, final):
    unidad = unidad_en(estado)
    getattr(unidad, operacion)(*argumentos)
    assert unidad.estado == final
    assert len(unidad.historial) == 1


def test_r2_el_estado_no_se_puede_asignar():
    with pytest.raises(AttributeError):
        unidad_en("disponible").estado = EstadoUnidad.TRANSFUNDIDA


def test_r2_reserva_inicial_exige_fecha():
    base = crear_unidad("U-1", "O+", "2026-12-30")
    with pytest.raises(DatoInvalido):
        Unidad("U-1", base.grupo, base.componente, base.fecha_extraccion, EstadoUnidad.RESERVADA)


@pytest.mark.parametrize("espera, estado, liberadas", [
    (timedelta(hours=23, minutes=59), "reservada", 0),
    (timedelta(hours=24), "disponible", 1),
])
def test_r2_reserva_sin_usar_24h_vuelve_a_disponible(espera, estado, liberadas):
    unidad = crear_unidad("U-1", "O+", "2026-12-30")
    banco = crear_banco([unidad])
    banco.solicitar(crear_solicitud("REQ-1", "O+"), AHORA)
    assert len(banco.liberar_reservas_expiradas(AHORA + espera)) == liberadas
    assert unidad.estado == estado


@pytest.mark.parametrize("espera, estado", [
    (timedelta(hours=23, minutes=59), "transfundida"), (timedelta(hours=24), "disponible")])
def test_r2_no_se_transfunde_con_reserva_expirada(espera, estado):
    unidad = crear_unidad("U-1", "O+", "2026-12-30")
    banco = crear_banco([unidad])
    banco.solicitar(crear_solicitud("REQ-1", "O+"), AHORA)
    if estado == "disponible":
        with pytest.raises(TransicionInvalida):
            banco.transfundir("U-1", AHORA + espera)
    else:
        banco.transfundir("U-1", AHORA + espera)
    assert unidad.estado == estado


@pytest.mark.parametrize("operacion, argumentos", [("reservar", ("REQ-2",)), ("transfundir", ())])
def test_r5_unidad_vencida_se_descarta_al_usarla(operacion, argumentos):
    unidad = crear_unidad("U-1", "O+", AHORA.date())
    if operacion == "transfundir":
        unidad.reservar("REQ-1", AHORA - timedelta(hours=10))
    with pytest.raises(UnidadVencida):
        getattr(unidad, operacion)(*argumentos, AHORA)
    assert unidad.estado == "descartada"


@pytest.mark.parametrize("vence, estado", [("2026-12-16", "rechazada"), ("2026-12-17", "reservada")])
def test_r5_limite_del_dia_que_vence(vence, estado):
    banco = crear_banco([crear_unidad("U-1", "O+", vence)])
    assert banco.solicitar(crear_solicitud("REQ-1", "O+"), AHORA).estado == estado


def test_r5_el_banco_no_transfunde_una_reservada_que_vencio():
    unidad = crear_unidad("U-1", "O+", "2026-12-17")
    banco = crear_banco([unidad])
    banco.solicitar(crear_solicitud("REQ-1", "O+"), AHORA)
    with pytest.raises(UnidadVencida):
        banco.transfundir("U-1", MEDIANOCHE)
    assert unidad.estado == "descartada"


def test_r2_excepcion_sugiere_reasignar_con_datos_reales(banco_real):
    banco_real.procesar_solicitudes()
    sugerencias = banco_real.alertas(MEDIANOCHE).reasignaciones
    assert sugerencias
    solicitudes = {s.request_id: s for s in banco_real.solicitudes}
    for sugerencia in sugerencias:
        receptor = solicitudes[sugerencia.request_id].receptor
        actual = banco_real.unidad(sugerencia.unidad_actual)
        nueva = banco_real.unidad(sugerencia.unidad_sugerida)
        assert receptor.nivel_preferencia(nueva.grupo) < receptor.nivel_preferencia(actual.grupo)
        banco_real.reasignar(actual.unidad_id, nueva.unidad_id, MEDIANOCHE)
        assert (actual.estado, actual.reservada_para) == ("disponible", None)
        assert (nueva.estado, nueva.reservada_para) == ("reservada", sugerencia.request_id)
        reenvio = banco_real.solicitar(solicitudes[sugerencia.request_id], MEDIANOCHE)
        assert reenvio.estado == "reservada"
        assert nueva.unidad_id in reenvio.unidades
    assert banco_real.alertas(MEDIANOCHE).reasignaciones == ()


@pytest.mark.parametrize("grupo_nueva, vence", [("O+", "2026-12-18"), ("O-", "2026-12-18"), ("B+", "2026-12-30")])
def test_r2_sin_mejora_de_nivel_la_reserva_no_se_libera(grupo_nueva, vence):
    actual, nueva = crear_unidad("U-1", "O+", "2026-12-30"), crear_unidad("U-2", "O-", "2027-01-05")
    banco = crear_banco([actual, nueva])
    banco.solicitar(crear_solicitud("REQ-1", "A+"), AHORA)
    donada = banco.registrar_donacion(crear_unidad("X", grupo_nueva, vence).grupo, actual.componente,
                                      date.fromisoformat(vence) - timedelta(days=42), AHORA)
    assert banco.alertas(AHORA).reasignaciones == ()
    for candidata in (nueva, donada):
        with pytest.raises(ReasignacionInvalida):
            banco.reasignar("U-1", candidata.unidad_id, AHORA)
    assert (actual.estado, actual.reservada_para) == ("reservada", "REQ-1")


def test_r2_reasignar_reserva_primero_y_libera_despues():
    actual = crear_unidad("U-1", "O-", "2026-12-30")
    banco = crear_banco([actual])
    banco.solicitar(crear_solicitud("REQ-1", "A+"), AHORA)
    mejor = banco.registrar_donacion(crear_unidad("X", "A+", "2026-12-30").grupo, actual.componente,
                                     AHORA.date(), AHORA)
    banco.reasignar("U-1", mejor.unidad_id, AHORA)
    assert [(c.unidad_id, c.hacia) for c in banco.registro_de_cambios()[-2:]] == [
        (mejor.unidad_id, "reservada"), ("U-1", "disponible")]


def test_r2_reasignar_no_revive_una_reserva_expirada():
    banco = crear_banco([crear_unidad("U-1", "O-", "2026-12-30")])
    banco.solicitar(crear_solicitud("REQ-1", "A+"), AHORA)
    luego = AHORA + timedelta(hours=24)
    mejor = banco.registrar_donacion(crear_unidad("X", "A+", "2026-12-30").grupo,
                                     banco.unidad("U-1").componente, luego.date(), luego)
    with pytest.raises(ReasignacionInvalida):
        banco.reasignar("U-1", mejor.unidad_id, luego)
    assert mejor.estado == "disponible"


def test_suma_registro_de_cada_cambio_de_estado(banco_real):
    banco_real.procesar_solicitudes()
    banco_real.liberar_reservas_expiradas(MEDIANOCHE)
    reservada = next(u for u in banco_real.unidades if u.reservada_para)
    banco_real.transfundir(reservada.unidad_id, MEDIANOCHE)
    cambios = banco_real.registro_de_cambios()
    assert cambios == sorted(cambios, key=lambda c: (c.fecha_hora, c.secuencia))
    assert len({c.secuencia for c in cambios}) == len(cambios)
    assert {c.hacia for c in cambios} == set(EstadoUnidad)
    assert all(c.motivo for c in cambios)
    for unidad in banco_real.unidades:
        propios = [c for c in cambios if c.unidad_id == unidad.unidad_id]
        assert tuple(propios) == unidad.historial
        assert all(a.hacia == b.desde for a, b in zip(propios, propios[1:]))
        if propios:
            assert propios[-1].hacia == unidad.estado
