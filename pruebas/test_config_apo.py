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