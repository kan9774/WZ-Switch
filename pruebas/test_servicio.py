"""Pruebas de la capa de servicio (S10). Solo carpetas temporales; sin COM ni registro real."""

from pathlib import Path

import pytest

import wzswitch.servicio as servicio
from wzswitch.modelos import resultado_error, resultado_ok


def _config(rutas) -> str:
    return Path(rutas.config_txt).read_text(encoding="utf-8")


# --- lectura ---


def test_obtener_estado_devuelve_defectos(rutas_tmp):
    estado = servicio.obtener_estado(rutas_tmp)
    assert estado["version"] == 1
    assert estado["perfil_activo"] is None
    assert estado["eq_encendido"] is False
    assert estado["salida"] is None


def test_listar_perfiles_incluye_incluidos(rutas_tmp):
    perfiles = servicio.listar_perfiles(rutas_tmp)
    nombres = [p["archivo"] for p in perfiles]
    assert "Juego.txt" in nombres
    assert "Plano.txt" in nombres


def test_listar_perfiles_marca_activo_y_ultimo(rutas_tmp):
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    perfiles = servicio.listar_perfiles(rutas_tmp)

    juego = next(p for p in perfiles if p["archivo"] == "Juego.txt")
    musica = next(p for p in perfiles if p["archivo"] == "Musica.txt")
    assert juego["activo"] is True
    assert juego["es_ultimo"] is True
    assert musica["activo"] is False
    assert musica["es_ultimo"] is False


# --- aplicar / deshacer ---


def test_aplicar_perfil_escribe_config(rutas_tmp):
    resultado = servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    assert resultado.ok
    assert _config(rutas_tmp) == "Include: wzswitch\\Juego.txt\n"
    assert servicio.obtener_estado(rutas_tmp)["eq_encendido"] is True


def test_deshacer_delegado(rutas_tmp):
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    resultado = servicio.deshacer(rutas_tmp)
    assert resultado.ok
    assert resultado.datos["deshizo"] is True


# --- encender / apagar / alternar ---


def test_encender_eq_usa_ultimo_perfil(rutas_tmp):
    resultado = servicio.encender_eq(rutas_tmp)
    assert resultado.ok
    assert _config(rutas_tmp) == "Include: wzswitch\\Juego.txt\n"
    assert servicio.obtener_estado(rutas_tmp)["eq_encendido"] is True


def test_encender_eq_sin_ultimo_valido_cae_a_juego(rutas_tmp):
    estado = servicio.obtener_estado(rutas_tmp)
    estado["ultimo_perfil"] = "Plano.txt"
    from wzswitch.estado import guardar_estado

    guardar_estado(rutas_tmp, estado)

    resultado = servicio.encender_eq(rutas_tmp)
    assert resultado.ok
    assert _config(rutas_tmp) == "Include: wzswitch\\Juego.txt\n"


def test_encender_eq_sin_perfiles_con_filtros_es_error(rutas_tmp, monkeypatch):
    # sin siembra y sin perfiles en disco: no hay nada que activar
    monkeypatch.setattr(servicio, "_asegurar_incluidos", lambda r: None)
    resultado = servicio.encender_eq(rutas_tmp)
    assert not resultado.ok
    assert "perfil con filtros" in resultado.mensaje.lower()


def test_apagar_eq_ya_apagado_no_escribe(rutas_tmp):
    antes = _config(rutas_tmp)
    resultado = servicio.apagar_eq(rutas_tmp)
    assert resultado.ok
    assert resultado.datos["encendido"] is False
    assert "apagado" in resultado.mensaje.lower()
    assert _config(rutas_tmp) == antes  # no se tocó config.txt


def test_apagar_eq_encendido_aplica_plano(rutas_tmp):
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    resultado = servicio.apagar_eq(rutas_tmp)
    assert resultado.ok
    assert "Plano.txt" in _config(rutas_tmp)
    assert servicio.obtener_estado(rutas_tmp)["eq_encendido"] is False


def test_alternar_eq_activa_y_desactiva(rutas_tmp):
    primero = servicio.alternar_eq(rutas_tmp)  # apagado -> encendido
    assert primero.ok
    assert servicio.obtener_estado(rutas_tmp)["eq_encendido"] is True

    segundo = servicio.alternar_eq(rutas_tmp)  # encendido -> apagado
    assert segundo.ok
    assert servicio.obtener_estado(rutas_tmp)["eq_encendido"] is False


# --- siguiente_perfil ---


def test_siguiente_perfil_cicla(rutas_tmp):
    servicio.listar_perfiles(rutas_tmp)  # siembra incluidos
    # ESPECIFICACION 5.4: solo entre perfiles con filtros (excluye Plano).
    nombres = [
        p["archivo"]
        for p in servicio.listar_perfiles(rutas_tmp)
        if p["archivo"] != "Plano.txt"
    ]

    # estado inicial: ultimo_perfil = Juego.txt (índice 0) -> siguiente = índice 1
    r1 = servicio.siguiente_perfil(rutas_tmp)
    assert r1.ok
    assert servicio.obtener_estado(rutas_tmp)["perfil_activo"] == nombres[1]

    r2 = servicio.siguiente_perfil(rutas_tmp)
    assert r2.ok
    assert servicio.obtener_estado(rutas_tmp)["perfil_activo"] == nombres[2]


def test_siguiente_perfil_da_vuelta_al_inicio(rutas_tmp):
    servicio.listar_perfiles(rutas_tmp)
    nombres = [
        p["archivo"]
        for p in servicio.listar_perfiles(rutas_tmp)
        if p["archivo"] != "Plano.txt"
    ]
    ultimo = nombres[-1]

    from wzswitch.estado import guardar_estado

    estado = servicio.obtener_estado(rutas_tmp)
    estado["perfil_activo"] = ultimo
    guardar_estado(rutas_tmp, estado)

    resultado = servicio.siguiente_perfil(rutas_tmp)
    assert resultado.ok
    assert servicio.obtener_estado(rutas_tmp)["perfil_activo"] == nombres[0]


def test_siguiente_perfil_desde_plano_va_al_primero_con_filtros(rutas_tmp):
    servicio.listar_perfiles(rutas_tmp)  # siembra incluidos
    servicio.aplicar_perfil(rutas_tmp, "Plano.txt")
    assert servicio.obtener_estado(rutas_tmp)["perfil_activo"] == "Plano.txt"

    resultado = servicio.siguiente_perfil(rutas_tmp)
    assert resultado.ok
    assert servicio.obtener_estado(rutas_tmp)["perfil_activo"] == "Juego.txt"


def test_siguiente_perfil_excluye_perfiles_sin_filtros_activos(rutas_tmp):
    servicio.listar_perfiles(rutas_tmp)
    # Un importado válido y otro con todos los filtros OFF/no válidos.
    from wzswitch.catalogo import sincronizar_catalogo

    carpeta = Path(rutas_tmp.perfiles_dir)
    (carpeta / "zz_valido.txt").write_text(
        "Filter 1: ON PK Fc 1000 Hz Gain 1 dB Q 1.41\n", encoding="utf-8"
    )
    (carpeta / "aa_apagado.txt").write_text(
        "Filter 1: OFF PK Fc 1000 Hz Gain 1 dB Q 1.41\n", encoding="utf-8"
    )
    sincronizar_catalogo(rutas_tmp)
    servicio.aplicar_perfil(rutas_tmp, "zz_valido.txt")

    resultado = servicio.siguiente_perfil(rutas_tmp)
    assert resultado.ok
    # Saltea Plano y aa_apagado y vuelve al primer perfil incluido con filtros.
    assert servicio.obtener_estado(rutas_tmp)["perfil_activo"] == "Juego.txt"


def test_siguiente_perfil_sin_perfiles_con_filtros_es_error(rutas_tmp, monkeypatch):
    monkeypatch.setattr(servicio, "_asegurar_incluidos", lambda r: None)
    resultado = servicio.siguiente_perfil(rutas_tmp)
    assert not resultado.ok
    assert "con filtros" in resultado.mensaje.lower()


# --- importar (con aplicar) ---


def test_importar_con_aplicar(rutas_tmp, datos_dir):
    resultado = servicio.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", preamp="mantener", aplicar=True
    )
    assert resultado.ok
    assert resultado.datos["importado"] is True
    assert resultado.datos["aplicado"] is True
    assert "autoeq_valido.txt" in _config(rutas_tmp)


def test_importar_aplicar_con_config_modificado_por_fuera(rutas_tmp, datos_dir):
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    Path(rutas_tmp.config_txt).write_bytes(b"# cambio externo\n")

    resultado = servicio.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", preamp="mantener", aplicar=True
    )
    assert resultado.codigo == "requiere_confirmacion"
    assert resultado.datos["importado"] is True
    assert resultado.datos["motivo"] == "config_modificado"
    # el perfil sí quedó importado en disco
    assert (Path(rutas_tmp.perfiles_dir) / "autoeq_valido.txt").exists()


# --- elegir_salida (COM simulado) ---


def test_elegir_salida_exito_guarda_estado(rutas_tmp, monkeypatch):
    monkeypatch.setattr(
        servicio, "_aplicar_salida", lambda guid, rutas: resultado_ok("ok", {"guid": guid})
    )
    resultado = servicio.elegir_salida(rutas_tmp, "{AAA}")
    assert resultado.ok
    assert servicio.obtener_estado(rutas_tmp)["salida"] == "{AAA}"


def test_elegir_salida_falla_no_toca_estado(rutas_tmp, monkeypatch):
    monkeypatch.setattr(
        servicio, "_aplicar_salida", lambda guid, rutas: resultado_error("fallo")
    )
    resultado = servicio.elegir_salida(rutas_tmp, "{AAA}")
    assert not resultado.ok
    assert servicio.obtener_estado(rutas_tmp)["salida"] is None