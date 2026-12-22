"""M1/M9 en la ventana (offscreen): salida inválida y escritura del volumen.

Salidas y APO simulados; los diálogos se reemplazan por dobles. Nunca se toca
hardware ni el registro.
"""

from pathlib import Path

import pytest

from PySide6.QtWidgets import QApplication

from wzswitch import servicio
from wzswitch.estado import guardar_estado
from wzswitch.modelos import Salida
from wzswitch.ui import dialogos
from wzswitch.ui import ventana as ventana_mod
from wzswitch.ui.ventana import Ventana

_GUID = "{311b1dea-3c4b-478d-98ff-0d9e6ac03184}"
_OTRO = "{11111111-2222-3333-4444-555555555555}"


@pytest.fixture(scope="session")
def app_qt():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture
def ventana(rutas_tmp, monkeypatch, app_qt):
    salidas = [Salida(guid=_OTRO, nombre="Otra salida", es_predeterminada=True, tiene_apo=True)]
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: list(salidas))
    monkeypatch.setattr(
        servicio,
        "obtener_info_apo",
        lambda: {"instalado": True, "install_dir": None, "config_dir": None, "version": "1.4.2"},
    )
    monkeypatch.setattr(ventana_mod.instalacion, "abrir_selector_official", lambda carpeta: True)
    v = Ventana(rutas_tmp)
    yield v
    v.close()


def _config(rutas) -> str:
    return Path(rutas.config_txt).read_text(encoding="utf-8")


def _guardar_salida(rutas, guid):
    estado = servicio.obtener_estado(rutas)
    estado["salida"] = guid
    guardar_estado(rutas, estado)


def test_salida_invalida_aplicar_global(ventana, rutas_tmp, monkeypatch):
    _guardar_salida(rutas_tmp, _GUID)
    monkeypatch.setattr(dialogos, "preguntar_salida_invalida", lambda parent, msg: "global")

    assert ventana._aplicar_con_confirmacion("Juego.txt") is True
    assert _config(rutas_tmp) == "Include: wzswitch\\Juego.txt\n"
    assert servicio.obtener_estado(rutas_tmp)["salida"] is None


def test_salida_invalida_reapuntar_reintenta(ventana, rutas_tmp, monkeypatch):
    _guardar_salida(rutas_tmp, _GUID)
    monkeypatch.setattr(
        dialogos, "preguntar_salida_invalida", lambda parent, msg: "reapuntar"
    )
    # reapuntar_salida aplicaría la salida en Windows; se simula sin tocar audio.
    llamadas = []
    monkeypatch.setattr(
        servicio,
        "_aplicar_salida",
        lambda guid, rutas: llamadas.append(guid)
        or servicio.resultado_ok("ok", {"guid": guid}),
    )

    assert ventana._aplicar_con_confirmacion("Juego.txt") is True
    assert llamadas == [_OTRO]
    assert servicio.obtener_estado(rutas_tmp)["salida"] == _OTRO
    assert _config(rutas_tmp).startswith(f"Device: {_OTRO}\n")


def test_salida_invalida_cancelar_no_escribe(ventana, rutas_tmp, monkeypatch):
    _guardar_salida(rutas_tmp, _GUID)
    monkeypatch.setattr(
        dialogos, "preguntar_salida_invalida", lambda parent, msg: "cancelar"
    )
    assert ventana._aplicar_con_confirmacion("Juego.txt") is False
    assert _config(rutas_tmp) == "# config original\n"


def test_volumen_en_ventana_escribe_preamp(ventana, rutas_tmp):
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    ventana._al_comprometer_volumen(1.5)
    assert _config(rutas_tmp) == "Preamp: +1.5 dB\nInclude: wzswitch\\Juego.txt\n"
    assert servicio.obtener_estado(rutas_tmp)["volumen_extra_db"] == 1.5
