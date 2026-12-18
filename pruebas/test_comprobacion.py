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