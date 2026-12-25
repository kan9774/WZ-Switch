"""Pruebas de `config_apo` (S5 aplicar, S6 deshacer). Usan solo carpetas temporales."""

from pathlib import Path

import pytest

from wzswitch import config_apo
from wzswitch.estado import cargar_estado
from wzswitch.perfiles import sembrar_incluidos


@pytest.fixture
def rutas(rutas_tmp):
    sembrar_incluidos(rutas_tmp)
    return rutas_tmp


def _leer_config(rutas) -> str:
    return Path(rutas.config_txt).read_text(encoding="utf-8")


def _fechados(rutas) -> list:
    carpeta = Path(rutas.backups_dir)
    if not carpeta.is_dir():
        return []
    return sorted(
        p
        for p in carpeta.iterdir()
        if p.is_file()
        and p.name.startswith("config_")
        and p.name != "config_original.txt"
        and p.suffix == ".txt"
    )


# --- aplicar (S5) ---


def test_aplicar_escribe_include_y_actualiza_estado(rutas):
    estado = cargar_estado(rutas)
    resultado = config_apo.aplicar_perfil_a_config(rutas, estado, "Juego.txt")

    assert resultado.ok
    assert resultado.codigo == "ok"
    assert _leer_config(rutas) == "Include: wzswitch\\Juego.txt\n"

    nuevo = cargar_estado(rutas)
    assert nuevo["perfil_activo"] == "Juego.txt"
    assert nuevo["eq_encendido"] is True
    assert nuevo["ultimo_perfil"] == "Juego.txt"
    assert nuevo["hash_config"]


def test_aplicar_plano_deja_eq_apagado_y_no_cambia_ultimo(rutas):
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Juego.txt")
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Plano.txt")

    nuevo = cargar_estado(rutas)
    assert nuevo["perfil_activo"] == "Plano.txt"
    assert nuevo["eq_encendido"] is False
    assert nuevo["ultimo_perfil"] == "Juego.txt"


@pytest.mark.parametrize("nombre", ["../malo.txt", "sub/malo.txt", "sub\\malo.txt", "", ".txt"])
def test_aplicar_nombre_invalido(rutas, nombre):
    resultado = config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), nombre)
    assert not resultado.ok
    assert resultado.codigo == "validacion"


def test_aplicar_perfil_inexistente(rutas):
    resultado = config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "NoExiste.txt")
    assert not resultado.ok
    assert resultado.codigo == "validacion"


def test_aplicar_sin_config_txt_devuelve_error(rutas):
    Path(rutas.config_txt).unlink()
    resultado = config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Juego.txt")
    assert not resultado.ok
    assert resultado.codigo == "error"
    assert "config.txt" in resultado.mensaje


def test_aplicar_crea_respaldo_fechado_y_original(rutas):
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Juego.txt")

    assert (Path(rutas.backups_dir) / "config_original.txt").read_bytes() == b"# config original\n"
    fechados = _fechados(rutas)
    assert len(fechados) == 1
    assert fechados[0].read_bytes() == b"# config original\n"


def test_aplicar_mismo_perfil_dos_veces_es_no_op(rutas):
    # Primera aplicación: escribe y crea un respaldo fechado.
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Juego.txt")
    assert len(_fechados(rutas)) == 1

    # Segunda aplicación del mismo perfil: no reescribe ni crea respaldo (ESPEC. 5.1).
    estado = cargar_estado(rutas)
    resultado = config_apo.aplicar_perfil_a_config(rutas, estado, "Juego.txt")
    assert resultado.ok
    assert resultado.codigo == "ok"
    assert resultado.datos["cambio"] is False
    assert len(_fechados(rutas)) == 1  # sigue habiendo un solo respaldo fechado

    nuevo = cargar_estado(rutas)
    assert nuevo["perfil_activo"] == "Juego.txt"
    assert nuevo["eq_encendido"] is True


def test_aviso_externo_sin_forzar(rutas):
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Juego.txt")
    Path(rutas.config_txt).write_bytes(b"# modificado por fuera\n")

    resultado = config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Musica.txt")
    assert resultado.codigo == "requiere_confirmacion"
    assert resultado.datos["motivo"] == "config_modificado"
    # no se escribió nada
    assert Path(rutas.config_txt).read_bytes() == b"# modificado por fuera\n"


def test_aviso_externo_con_forzar_procede(rutas):
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Juego.txt")
    Path(rutas.config_txt).write_bytes(b"# modificado por fuera\n")

    resultado = config_apo.aplicar_perfil_a_config(
        rutas, cargar_estado(rutas), "Musica.txt", forzar=True
    )
    assert resultado.ok
    assert _leer_config(rutas) == "Include: wzswitch\\Musica.txt\n"


def test_poda_respaldos_a_maximo(rutas):
    carpeta = Path(rutas.backups_dir)
    carpeta.mkdir(parents=True, exist_ok=True)
    for i in range(60):
        (carpeta / f"config_20200101_{i:06d}_000.txt").write_bytes(b"viejo\n")

    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Juego.txt")
    assert len(_fechados(rutas)) == config_apo.MAX_RESPALDOS


# --- deshacer (S6) ---


def test_deshacer_sin_respaldos(rutas):
    resultado = config_apo.deshacer(rutas, cargar_estado(rutas))
    assert resultado.ok
    assert resultado.codigo == "ok"
    assert resultado.datos["deshizo"] is False
    assert "deshacer" in resultado.mensaje.lower()


def test_deshacer_restaura_mueve_a_usados_y_reconstruye_estado(rutas):
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Juego.txt")

    resultado = config_apo.deshacer(rutas, cargar_estado(rutas))
    assert resultado.ok
    assert resultado.datos["deshizo"] is True
    assert _leer_config(rutas) == "# config original\n"

    # el respaldo se movió a usados
    assert list(Path(rutas.usados_dir).glob("config_*.txt"))
    # config_original.txt no se consume
    assert (Path(rutas.backups_dir) / "config_original.txt").exists()

    nuevo = cargar_estado(rutas)
    assert nuevo["perfil_activo"] is None
    assert nuevo["eq_encendido"] is False


def test_deshacer_restaura_un_perfil_anterior(rutas):
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Juego.txt")
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Musica.txt")

    # el respaldo más reciente es el previo a aplicar Musica (o sea, con Juego)
    resultado = config_apo.deshacer(rutas, cargar_estado(rutas))
    assert resultado.ok
    assert _leer_config(rutas) == "Include: wzswitch\\Juego.txt\n"

    nuevo = cargar_estado(rutas)
    assert nuevo["perfil_activo"] == "Juego.txt"
    assert nuevo["eq_encendido"] is True


def test_deshacer_saltea_include_huerfano(rutas):
    # Aplicar Juego y luego Musica deja dos respaldos; el más reciente apunta a
    # Juego.txt (el perfil previo a Musica).
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Juego.txt")
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Musica.txt")

    # Borrar Juego.txt: el respaldo "Include Juego" queda huérfano (ESPEC. 5.3).
    (Path(rutas.perfiles_dir) / "Juego.txt").unlink()

    resultado = config_apo.deshacer(rutas, cargar_estado(rutas))
    assert resultado.ok
    assert resultado.datos["deshizo"] is True
    assert resultado.datos["omitidos"] == 1
    # Saltó el respaldo huérfano y restauró el anterior (el config original).
    assert _leer_config(rutas) == "# config original\n"

    nuevo = cargar_estado(rutas)
    assert nuevo["perfil_activo"] is None
    assert nuevo["eq_encendido"] is False
    # El huérfano y el restaurado quedaron en `usados`; no hay respaldos fechados.
    assert _fechados(rutas) == []
    assert len(list(Path(rutas.usados_dir).glob("config_*.txt"))) == 2


def test_deshacer_aviso_externo_sin_forzar(rutas):
    config_apo.aplicar_perfil_a_config(rutas, cargar_estado(rutas), "Juego.txt")
    Path(rutas.config_txt).write_bytes(b"# otro programa cambio esto\n")

    resultado = config_apo.deshacer(rutas, cargar_estado(rutas))
    assert resultado.codigo == "requiere_confirmacion"
    assert resultado.datos["motivo"] == "config_modificado"


def test_deshacer_sin_respaldos_ignora_aviso_externo(rutas):
    # Sin respaldos no hay nada que restaurar: no pide confirmación externa.
    estado = cargar_estado(rutas)
    estado["hash_config"] = "hash-de-otra-cosa"
    Path(rutas.config_txt).write_bytes(b"# modificado por fuera\n")

    resultado = config_apo.deshacer(rutas, estado)
    assert resultado.ok
    assert resultado.datos["deshizo"] is False
    assert resultado.mensaje == "No hay cambios para deshacer."
    assert Path(rutas.config_txt).read_bytes() == b"# modificado por fuera\n"


def test_deshacer_todos_huerfanos_no_consume_ni_valida_aviso_externo(rutas):
    # Un respaldo huérfano se mueve a usados; si no queda ninguno restaurable,
    # devuelve «No hay cambios para deshacer.», sin tocar config.txt.
    _poner_respaldo(rutas, _RESPALDO, "Include: wzswitch\\Borrado.txt\n")
    estado = cargar_estado(rutas)
    estado["hash_config"] = "hash-de-otra-cosa"
    Path(rutas.config_txt).write_bytes(b"# modificado por fuera\n")

    resultado = config_apo.deshacer(rutas, estado)
    assert resultado.ok
    assert resultado.datos["deshizo"] is False
    assert resultado.mensaje == "No hay cambios para deshacer."
    assert _fechados(rutas) == []
    assert (Path(rutas.usados_dir) / _RESPALDO).exists()
    assert Path(rutas.config_txt).read_bytes() == b"# modificado por fuera\n"


# --- validación de perfiles antes de aplicar (ESPECIFICACION 3.4/5.1) ---


def _escribir_perfil(rutas, nombre, texto):
    ruta = Path(rutas.perfiles_dir) / nombre
    ruta.write_text(texto, encoding="utf-8")
    return ruta


def test_aplicar_rechaza_perfil_con_todos_los_filtros_off(rutas):
    _escribir_perfil(
        rutas,
        "apagado.txt",
        "Filter 1: OFF PK Fc 1000 Hz Gain 3 dB Q 1.41\n",
    )
    resultado = config_apo.aplicar_perfil_a_config(
        rutas, cargar_estado(rutas), "apagado.txt"
    )
    assert not resultado.ok
    assert resultado.codigo == "validacion"
    assert "filtro activo" in resultado.mensaje.lower()
    assert _leer_config(rutas) == "# config original\n"


def test_aplicar_rechaza_perfil_sin_filtros(rutas):
    _escribir_perfil(rutas, "vacio.txt", "# solo comentario\n")
    resultado = config_apo.aplicar_perfil_a_config(
        rutas, cargar_estado(rutas), "vacio.txt"
    )
    assert not resultado.ok
    assert resultado.codigo == "validacion"
    assert "filtro activo" in resultado.mensaje.lower()


def test_aplicar_rechaza_directiva_desconocida(rutas):
    _escribir_perfil(
        rutas,
        "raro.txt",
        "Filter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41\nAlgoRaro: 1\n",
    )
    resultado = config_apo.aplicar_perfil_a_config(
        rutas, cargar_estado(rutas), "raro.txt"
    )
    assert not resultado.ok
    assert resultado.codigo == "validacion"
    assert "líneas que no son" in resultado.mensaje


def test_aplicar_rechaza_canal_distinto_de_all(rutas):
    _escribir_perfil(
        rutas,
        "canal.txt",
        "Channel: L\nFilter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41\n",
    )
    resultado = config_apo.aplicar_perfil_a_config(
        rutas, cargar_estado(rutas), "canal.txt"
    )
    assert not resultado.ok
    assert resultado.codigo == "validacion"
    assert "Channel: all" in resultado.mensaje


def test_aplicar_rechaza_preamp_con_coma(rutas):
    _escribir_perfil(
        rutas,
        "coma.txt",
        "Preamp: -3,5 dB\nFilter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41\n",
    )
    resultado = config_apo.aplicar_perfil_a_config(
        rutas, cargar_estado(rutas), "coma.txt"
    )
    assert not resultado.ok
    assert resultado.codigo == "validacion"
    assert "coma" in resultado.mensaje.lower()


def test_aplicar_rechaza_incluido_alterado_sin_filtros(rutas):
    # Ya no hay atajo por nombre: el incluido se valida igual que cualquier otro.
    _escribir_perfil(rutas, "Juego.txt", "# sin filtros\n")
    resultado = config_apo.aplicar_perfil_a_config(
        rutas, cargar_estado(rutas), "Juego.txt"
    )
    assert not resultado.ok
    assert resultado.codigo == "validacion"
    assert "filtro activo" in resultado.mensaje.lower()


def test_aplicar_permite_plano_sin_filtros(rutas):
    resultado = config_apo.aplicar_perfil_a_config(
        rutas, cargar_estado(rutas), "Plano.txt"
    )
    assert resultado.ok
    assert _leer_config(rutas) == "Include: wzswitch\\Plano.txt\n"


# --- M2: escritura robusta de config.txt ---


def test_escribir_atomico_reintenta_si_replace_falla(tmp_path, monkeypatch):
    """Un `os.replace` bloqueado una vez no pierde la escritura (M2)."""
    import os

    ruta = tmp_path / "config.txt"
    ruta.write_text("original\n", encoding="utf-8")
    reales = os.replace
    intentos = {"n": 0}

    def replace_con_fallo(origen, destino, *a, **k):
        intentos["n"] += 1
        if intentos["n"] == 1:
            raise PermissionError("audiosrv tiene el archivo abierto")
        return reales(origen, destino, *a, **k)

    monkeypatch.setattr(os, "replace", replace_con_fallo)
    config_apo._escribir_atomico(ruta, "nuevo\n", espera=0)
    assert intentos["n"] == 2
    assert ruta.read_text(encoding="utf-8") == "nuevo\n"
    assert not (tmp_path / "config.txt.tmp").exists()


def test_escribir_atomico_fallback_en_su_lugar(tmp_path, monkeypatch):
    """Si `os.replace` siempre falla, se escribe en el lugar sin truncar a medias."""
    import os

    ruta = tmp_path / "config.txt"
    ruta.write_text("contenido anterior bastante mas largo\n", encoding="utf-8")

    def replace_bloqueado(*a, **k):
        raise PermissionError("bloqueado")

    monkeypatch.setattr(os, "replace", replace_bloqueado)
    config_apo._escribir_atomico(ruta, "corto\n", reintentos=2, espera=0)
    assert ruta.read_text(encoding="utf-8") == "corto\n"
    assert not (tmp_path / "config.txt.tmp").exists()


def test_fallo_total_deja_config_y_estado_intactos(rutas, monkeypatch):
    """M2: un fallo a mitad de escritura deja el config.txt anterior intacto."""
    import builtins
    import os

    original_open = builtins.open

    def open_con_fallo(ruta, modo="r", *a, **k):
        if modo == "r+b":
            raise PermissionError("bloqueado por audiosrv")
        return original_open(ruta, modo, *a, **k)

    monkeypatch.setattr(builtins, "open", open_con_fallo)

    def replace_bloqueado(*a, **k):
        raise PermissionError("bloqueado por audiosrv")

    monkeypatch.setattr(os, "replace", replace_bloqueado)
    resultado = config_apo.aplicar_perfil_a_config(
        rutas, cargar_estado(rutas), "Juego.txt"
    )
    assert not resultado.ok
    # El config.txt anterior queda intacto (nunca truncado) y el estado no cambia.
    assert _leer_config(rutas) == "# config original\n"
    estado = cargar_estado(rutas)
    assert estado["perfil_activo"] is None
    assert estado["hash_config"] is None

# --- M1/M9: líneas Device: y Preamp: (ESPECIFICACION 5.1) ---

_GUID = "{311b1dea-3c4b-478d-98ff-0d9e6ac03184}"


def _estado_con(rutas, **cambios):
    estado = cargar_estado(rutas)
    estado.update(cambios)
    return estado


def test_con_salida_escribe_linea_device(rutas):
    estado = _estado_con(rutas, salida=_GUID)
    resultado = config_apo.aplicar_perfil_a_config(rutas, estado, "Juego.txt")
    assert resultado.ok
    assert _leer_config(rutas) == (
        f"Device: {_GUID}\nInclude: wzswitch\\Juego.txt\n"
    )


def test_salida_sin_llaves_se_normaliza_con_llaves(rutas):
    estado = _estado_con(rutas, salida=_GUID.strip("{}"))
    config_apo.aplicar_perfil_a_config(rutas, estado, "Juego.txt")
    assert _leer_config(rutas) == (
        f"Device: {_GUID}\nInclude: wzswitch\\Juego.txt\n"
    )


def test_salida_como_objeto_con_guid(rutas):
    estado = _estado_con(rutas, salida={"guid": _GUID, "nombre": "Auriculares"})
    config_apo.aplicar_perfil_a_config(rutas, estado, "Juego.txt")
    assert _leer_config(rutas) == (
        f"Device: {_GUID}\nInclude: wzswitch\\Juego.txt\n"
    )


def test_guid_invalido_no_escribe_linea_device(rutas):
    estado = _estado_con(rutas, salida="no-es-un-guid")
    config_apo.aplicar_perfil_a_config(rutas, estado, "Juego.txt")
    assert _leer_config(rutas) == "Include: wzswitch\\Juego.txt\n"


def test_con_volumen_escribe_preamp_antes_del_include(rutas):
    estado = _estado_con(rutas, volumen_extra_db=3.5)
    config_apo.aplicar_perfil_a_config(rutas, estado, "Juego.txt")
    assert _leer_config(rutas) == (
        "Preamp: +3.5 dB\nInclude: wzswitch\\Juego.txt\n"
    )


def test_volumen_entero_se_escribe_con_un_decimal(rutas):
    estado = _estado_con(rutas, volumen_extra_db=3)
    config_apo.aplicar_perfil_a_config(rutas, estado, "Juego.txt")
    assert _leer_config(rutas) == (
        "Preamp: +3.0 dB\nInclude: wzswitch\\Juego.txt\n"
    )


def test_volumen_cero_no_escribe_preamp(rutas):
    estado = _estado_con(rutas, volumen_extra_db=0)
    config_apo.aplicar_perfil_a_config(rutas, estado, "Juego.txt")
    assert _leer_config(rutas) == "Include: wzswitch\\Juego.txt\n"


def test_orden_completo_device_preamp_include(rutas):
    estado = _estado_con(rutas, salida=_GUID, volumen_extra_db=0.5)
    config_apo.aplicar_perfil_a_config(rutas, estado, "Musica.txt")
    assert _leer_config(rutas) == (
        f"Device: {_GUID}\nPreamp: +0.5 dB\nInclude: wzswitch\\Musica.txt\n"
    )


def test_cambio_de_volumen_reescribe_y_respalda(rutas):
    config_apo.aplicar_perfil_a_config(
        rutas, _estado_con(rutas, volumen_extra_db=0), "Juego.txt"
    )
    assert len(_fechados(rutas)) == 1

    resultado = config_apo.aplicar_perfil_a_config(
        rutas, _estado_con(rutas, volumen_extra_db=2.5), "Juego.txt"
    )
    assert resultado.ok
    assert resultado.datos["cambio"] is True
    assert len(_fechados(rutas)) == 2
    assert _leer_config(rutas) == (
        "Preamp: +2.5 dB\nInclude: wzswitch\\Juego.txt\n"
    )


def test_cambio_de_salida_reescribe_aunque_el_perfil_igal(rutas):
    config_apo.aplicar_perfil_a_config(rutas, _estado_con(rutas, salida=None), "Juego.txt")
    resultado = config_apo.aplicar_perfil_a_config(
        rutas, _estado_con(rutas, salida=_GUID), "Juego.txt"
    )
    assert resultado.ok
    assert resultado.datos["cambio"] is True
    assert _leer_config(rutas).startswith(f"Device: {_GUID}\n")


def test_no_op_mismo_perfil_misma_salida_mismo_volumen(rutas):
    primera = _estado_con(rutas, salida=_GUID, volumen_extra_db=1.5)
    config_apo.aplicar_perfil_a_config(rutas, primera, "Juego.txt")
    resultado = config_apo.aplicar_perfil_a_config(
        rutas, _estado_con(rutas, salida=_GUID, volumen_extra_db=1.5), "Juego.txt"
    )
    assert resultado.ok
    assert resultado.datos["cambio"] is False
    assert len(_fechados(rutas)) == 1  # no se crea respaldo extra


def test_plano_con_volumen_mantiene_preamp(rutas):
    estado = _estado_con(rutas, volumen_extra_db=1.0)
    config_apo.aplicar_perfil_a_config(rutas, estado, "Plano.txt")
    assert _leer_config(rutas) == (
        "Preamp: +1.0 dB\nInclude: wzswitch\\Plano.txt\n"
    )
    nuevo = cargar_estado(rutas)
    assert nuevo["eq_encendido"] is False


# --- M9: deshacer reconoce Preamp: (ESPECIFICACION 5.3) ---


def _poner_respaldo(rutas, nombre, texto):
    carpeta = Path(rutas.backups_dir)
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / nombre).write_text(texto, encoding="utf-8")


_RESPALDO = "config_20260101_120000_000.txt"


def test_deshacer_restaura_perilla_desde_preamp_en_rango(rutas):
    _poner_respaldo(
        rutas, _RESPALDO, "Preamp: +3.5 dB\nInclude: wzswitch\\Juego.txt\n"
    )
    estado = cargar_estado(rutas)
    estado["volumen_extra_db"] = 0  # la perilla actual no se conserva a la fuerza

    resultado = config_apo.deshacer(rutas, estado)
    assert resultado.ok
    assert resultado.datos["deshizo"] is True
    assert _leer_config(rutas) == "Preamp: +3.5 dB\nInclude: wzswitch\\Juego.txt\n"

    nuevo = cargar_estado(rutas)
    assert nuevo["volumen_extra_db"] == 3.5
    assert nuevo["perfil_activo"] == "Juego.txt"
    assert nuevo["eq_encendido"] is True


def test_deshacer_sin_preamp_en_respaldos_deja_perilla_en_cero(rutas):
    _poner_respaldo(rutas, _RESPALDO, "Include: wzswitch\\Juego.txt\n")
    estado = cargar_estado(rutas)
    estado["volumen_extra_db"] = 2.5

    resultado = config_apo.deshacer(rutas, estado)
    assert resultado.ok
    nuevo = cargar_estado(rutas)
    assert nuevo["volumen_extra_db"] == 0
    assert nuevo["perfil_activo"] == "Juego.txt"


def test_deshacer_preamp_externo_fuera_de_rango(rutas):
    _poner_respaldo(
        rutas, _RESPALDO, "Preamp: +7 dB\nInclude: wzswitch\\Juego.txt\n"
    )
    resultado = config_apo.deshacer(rutas, cargar_estado(rutas))
    assert resultado.ok
    # el archivo se restaura tal cual…
    assert _leer_config(rutas) == "Preamp: +7 dB\nInclude: wzswitch\\Juego.txt\n"
    # …pero el estado queda como configuración ajena y la perilla en 0.
    assert resultado.datos.get("externo") is True
    assert "Configuración anterior restaurada" in resultado.mensaje

    nuevo = cargar_estado(rutas)
    assert nuevo["volumen_extra_db"] == 0
    assert nuevo["perfil_activo"] is None
    assert nuevo["eq_encendido"] is False


@pytest.mark.parametrize("preamp", ["Preamp: +3.2 dB", "Preamp: -3 dB", "Preamp: 3,5 dB", "Preamp: +0.0 dB"])
def test_deshacer_preamp_fuera_de_pasos_o_rango_es_externo(rutas, preamp):
    _poner_respaldo(
        rutas, _RESPALDO, f"{preamp}\nInclude: wzswitch\\Juego.txt\n"
    )
    resultado = config_apo.deshacer(rutas, cargar_estado(rutas))
    assert resultado.ok
    assert resultado.datos.get("externo") is True
    nuevo = cargar_estado(rutas)
    assert nuevo["volumen_extra_db"] == 0
    assert nuevo["perfil_activo"] is None
    assert nuevo["eq_encendido"] is False


def test_deshacer_varios_preamp_es_externo(rutas):
    _poner_respaldo(
        rutas, _RESPALDO, "Preamp: +1.0 dB\nPreamp: +2.0 dB\nInclude: wzswitch\\Juego.txt\n"
    )
    resultado = config_apo.deshacer(rutas, cargar_estado(rutas))
    assert resultado.ok
    assert resultado.datos.get("externo") is True


def test_deshacer_respaldo_con_device_y_preamp(rutas):
    _poner_respaldo(
        rutas,
        _RESPALDO,
        f"Device: {_GUID}\nPreamp: +1.5 dB\nInclude: wzswitch\\Juego.txt\n",
    )
    resultado = config_apo.deshacer(rutas, cargar_estado(rutas))
    assert resultado.ok
    assert _leer_config(rutas) == (
        f"Device: {_GUID}\nPreamp: +1.5 dB\nInclude: wzswitch\\Juego.txt\n"
    )
    nuevo = cargar_estado(rutas)
    assert nuevo["volumen_extra_db"] == 1.5
    assert nuevo["perfil_activo"] == "Juego.txt"


def test_deshacer_preamp_plano_mantiene_inferencia(rutas):
    _poner_respaldo(
        rutas, _RESPALDO, "Preamp: +2.0 dB\nInclude: wzswitch\\Plano.txt\n"
    )
    resultado = config_apo.deshacer(rutas, cargar_estado(rutas))
    assert resultado.ok
    nuevo = cargar_estado(rutas)
    assert nuevo["volumen_extra_db"] == 2.0
    assert nuevo["perfil_activo"] == "Plano.txt"
    assert nuevo["eq_encendido"] is False
