"""Pruebas del chequeo básico de M6 y de la reanudación de reinicio (T6e).

Solo lectura y sin sistema real: `salidas` inyectable y carpetas temporales.
"""

from pathlib import Path

from wzswitch import config_apo, servicio
from wzswitch.estado import cargar_estado, guardar_estado
from wzswitch.modelos import Salida
from wzswitch.perfiles import sembrar_incluidos


def _salida(guid="{g1}", nombre="Auriculares", predeterminada=True, apo=False):
    return Salida(
        guid=guid, nombre=nombre, es_predeterminada=predeterminada, tiene_apo=apo
    )


# --- comprobación básica de M6 ---


def test_comprobacion_basica_sin_apo(rutas_tmp, monkeypatch):
    monkeypatch.setattr(
        servicio, "obtener_info_apo", lambda: {"instalado": False, "version": None}
    )
    info = servicio.comprobacion_basica(rutas_tmp, salidas=[_salida(apo=False)])
    assert info["instalado"] is False
    assert info["activo"] is False
    assert info["salida"] == "Auriculares"
    # config.txt existe y sin Include roto -> válido.
    assert info["config_valido"] is True


def test_comprobacion_basica_con_apo_activo_y_config_roto(rutas_tmp, monkeypatch):
    monkeypatch.setattr(
        servicio, "obtener_info_apo", lambda: {"instalado": True, "version": "1.4.2"}
    )
    Path(rutas_tmp.config_txt).write_text(
        "Include: wzswitch\\NoExiste.txt\n", encoding="utf-8"
    )
    info = servicio.comprobacion_basica(rutas_tmp, salidas=[_salida(apo=True)])
    assert info["instalado"] is True
    assert info["activo"] is True
    assert info["config_valido"] is False


def test_comprobacion_basica_elige_la_salida_guardada(rutas_tmp, monkeypatch):
    estado = cargar_estado(rutas_tmp)
    estado["salida"] = "{g2}"
    guardar_estado(rutas_tmp, estado)
    monkeypatch.setattr(
        servicio, "obtener_info_apo", lambda: {"instalado": True, "version": "1.4.2"}
    )
    salidas = [
        _salida(guid="{g1}", nombre="Panel", apo=False),
        _salida(guid="{g2}", nombre="Monitor", apo=True),
    ]
    info = servicio.comprobacion_basica(rutas_tmp, salidas=salidas)
    assert info["salida"] == "Monitor"
    assert info["activo"] is True


def test_comprobacion_basica_sin_salidas(rutas_tmp, monkeypatch):
    monkeypatch.setattr(
        servicio, "obtener_info_apo", lambda: {"instalado": True, "version": "1.4.2"}
    )
    info = servicio.comprobacion_basica(rutas_tmp, salidas=[])
    assert info["salida"] is None
    assert info["activo"] is False


# --- config_valido (M6 básico) ---


def test_config_valido_detecta_include_faltante(rutas_tmp):
    sembrar_incluidos(rutas_tmp)
    Path(rutas_tmp.config_txt).write_text(
        "# comentario\nInclude: wzswitch\\Juego.txt\n", encoding="utf-8"
    )
    assert config_apo.config_valido(rutas_tmp) is True
    Path(rutas_tmp.config_txt).write_text(
        "Include: wzswitch\\Fantasma.txt\n", encoding="utf-8"
    )
    assert config_apo.config_valido(rutas_tmp) is False


def test_config_valido_sin_archivo(rutas_tmp):
    Path(rutas_tmp.config_txt).unlink()
    assert config_apo.config_valido(rutas_tmp) is False


# --- diagnóstico completo de M6 ---


def _ids(diagnostico):
    return [c["id"] for c in diagnostico["chequeos"]]


def _chequeo(diagnostico, identificador):
    return next(c for c in diagnostico["chequeos"] if c["id"] == identificador)


def _preparar_sano(rutas, salida_apo=True):
    """Deja config.txt, perfil, hash, respaldo y salida coherentes."""
    estado = cargar_estado(rutas)
    estado["salida"] = "{g1}"
    guardar_estado(rutas, estado)

    perfiles = Path(rutas.perfiles_dir)
    perfiles.mkdir(parents=True, exist_ok=True)
    (perfiles / "Juego.txt").write_text(
        "Filter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41\n", encoding="utf-8"
    )
    Path(rutas.config_txt).write_text(
        "Include: wzswitch\\Juego.txt\n", encoding="utf-8"
    )
    estado = cargar_estado(rutas)
    estado["hash_config"] = config_apo.hash_config(rutas)
    guardar_estado(rutas, estado)

    respaldos = Path(rutas.backups_dir)
    respaldos.mkdir(parents=True, exist_ok=True)
    (respaldos / "config_20240101_120000_000.txt").write_text(
        "x", encoding="utf-8"
    )
    return (
        [_salida(guid="{g1}", apo=salida_apo)],
        {
            "instalado": True,
            "install_dir": "C:\\APO",
            "config_dir": str(rutas.config_dir),
            "version": "1.4.2",
        },
    )


def test_diagnostico_todo_en_orden(rutas_tmp):
    salidas, info = _preparar_sano(rutas_tmp)
    diag = servicio.diagnostico(
        rutas_tmp, salidas=salidas, info_apo=info, existe_archivo=lambda ruta: True
    )
    assert diag["ok"] is True
    assert diag["problemas"] == 0
    assert diag["avisos"] == 0
    assert _ids(diag) == ["apo", "salida", "config", "hash", "respaldos", "perfiles"]
    assert all(c["estado"] == "ok" for c in diag["chequeos"])


def test_diagnostico_sin_apo(rutas_tmp):
    salidas, _info = _preparar_sano(rutas_tmp)
    diag = servicio.diagnostico(
        rutas_tmp,
        salidas=salidas,
        info_apo={"instalado": False, "version": None},
        existe_archivo=lambda ruta: False,
    )
    assert diag["ok"] is False
    assert _chequeo(diag, "apo")["estado"] == "error"


def test_diagnostico_salida_guardada_desconectada(rutas_tmp):
    salidas, info = _preparar_sano(rutas_tmp)
    diag = servicio.diagnostico(
        rutas_tmp,
        salidas=[_salida(guid="{otro}", apo=True)],
        info_apo=info,
        existe_archivo=lambda ruta: True,
    )
    assert diag["ok"] is False
    assert "no está conectada" in _chequeo(diag, "salida")["detalle"]


def test_diagnostico_salida_sin_apo(rutas_tmp):
    salidas, info = _preparar_sano(rutas_tmp, salida_apo=False)
    diag = servicio.diagnostico(
        rutas_tmp, salidas=salidas, info_apo=info, existe_archivo=lambda ruta: True
    )
    assert diag["ok"] is False
    assert "no está activo" in _chequeo(diag, "salida")["detalle"]


def test_diagnostico_config_apunta_a_perfil_inexistente(rutas_tmp):
    salidas, info = _preparar_sano(rutas_tmp)
    Path(rutas_tmp.config_txt).write_text(
        "Include: wzswitch\\Fantasma.txt\n", encoding="utf-8"
    )
    diag = servicio.diagnostico(
        rutas_tmp, salidas=salidas, info_apo=info, existe_archivo=lambda ruta: True
    )
    assert diag["ok"] is False
    assert "Fantasma.txt" in _chequeo(diag, "config")["detalle"]


def test_diagnostico_hash_distinto_es_aviso(rutas_tmp):
    salidas, info = _preparar_sano(rutas_tmp)
    Path(rutas_tmp.config_txt).write_text(
        "Include: wzswitch\\Juego.txt\n# editado por Peace\n", encoding="utf-8"
    )
    diag = servicio.diagnostico(
        rutas_tmp, salidas=salidas, info_apo=info, existe_archivo=lambda ruta: True
    )
    assert diag["ok"] is True  # un aviso no es un problema
    assert _chequeo(diag, "hash")["estado"] == "aviso"
    assert "cambió por fuera" in _chequeo(diag, "hash")["detalle"]


def test_diagnostico_sin_respaldos_es_aviso(rutas_tmp):
    salidas, info = _preparar_sano(rutas_tmp)
    for respaldo in Path(rutas_tmp.backups_dir).glob("config_*.txt"):
        respaldo.unlink()
    diag = servicio.diagnostico(
        rutas_tmp, salidas=salidas, info_apo=info, existe_archivo=lambda ruta: True
    )
    assert _chequeo(diag, "respaldos")["estado"] == "aviso"


def test_diagnostico_sin_perfiles_es_error(rutas_tmp):
    salidas, info = _preparar_sano(rutas_tmp)
    for perfil in Path(rutas_tmp.perfiles_dir).glob("*.txt"):
        perfil.unlink()
    diag = servicio.diagnostico(
        rutas_tmp, salidas=salidas, info_apo=info, existe_archivo=lambda ruta: True
    )
    assert _chequeo(diag, "perfiles")["estado"] == "error"
    assert diag["ok"] is False


def test_diagnostico_version_no_soportada_es_aviso(rutas_tmp):
    salidas, info = _preparar_sano(rutas_tmp)
    info = dict(info, version="1.3.0")
    diag = servicio.diagnostico(
        rutas_tmp, salidas=salidas, info_apo=info, existe_archivo=lambda ruta: True
    )
    assert _chequeo(diag, "apo")["estado"] == "aviso"
    assert diag["ok"] is True


# --- reanudación de reinicio pendiente ---


def test_reinicio_no_pendiente(rutas_tmp):
    info = servicio.comprobar_reinicio_pendiente(rutas_tmp, salidas=[])
    assert info == {"pendiente": False}


def test_reinicio_pendiente_sin_apo_activo(rutas_tmp):
    servicio.marcar_reinicio_pendiente(rutas_tmp, True)
    info = servicio.comprobar_reinicio_pendiente(
        rutas_tmp, salidas=[_salida(apo=False)]
    )
    assert info["pendiente"] is True
    assert info["activo"] is False
    assert info["salida"].nombre == "Auriculares"


def test_reinicio_pendiente_con_apo_activo(rutas_tmp):
    estado = cargar_estado(rutas_tmp)
    estado["salida"] = "{g2}"
    guardar_estado(rutas_tmp, estado)
    servicio.marcar_reinicio_pendiente(rutas_tmp, True)
    info = servicio.comprobar_reinicio_pendiente(
        rutas_tmp, salidas=[_salida(guid="{g2}", apo=True)]
    )
    assert info["pendiente"] is True
    assert info["activo"] is True