"""Ajustes de la ventana (cursor único, botón de engranaje, diálogo
ampliable y opción «Al cerrar la ventana») + regla de cursor en UI.

Se corre offscreen; no toca el registro ni `config.txt` de APO.
"""

from pathlib import Path

import pytest

from PySide6.QtCore import Qt
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QPushButton

from wzswitch import servicio
from wzswitch.ui import dialogos
from wzswitch.ui import ventana as ventana_mod
from wzswitch.ui.cursor import aplicar_cursor, es_clicable
from wzswitch.ui.dialogos import DialogoAjustes
from wzswitch.ui.ventana import Ventana


class _GestorFalso(QObject):
    activarEq = Signal()
    alternarEq = Signal()
    siguientePerfil = Signal()

    def __init__(self):
        super().__init__()
        self.detenido = 0

    def iniciar(self, ventana=None):
        return []

    def detener(self):
        self.detenido += 1


@pytest.fixture(scope="session")
def app_qt():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _simular_apis(monkeypatch):
    salidas = []
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: salidas)
    monkeypatch.setattr(
        servicio,
        "obtener_info_apo",
        lambda: {"instalado": True, "install_dir": None, "config_dir": None, "version": "1.4.2"},
    )
    monkeypatch.setattr(ventana_mod, "bandeja_disponible", lambda: False)


@pytest.fixture
def base(rutas_tmp, monkeypatch, app_qt):
    _simular_apis(monkeypatch)
    servicio.listar_perfiles(rutas_tmp)
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    return rutas_tmp


@pytest.fixture
def ventana(base, monkeypatch, app_qt):
    v = Ventana(base)
    yield v
    v.salir()


# -- regla de cursor (única implementación) -------------------------------------


def test_regla_cursor_en_widgets(app_qt):
    boton = QPushButton("x")
    aplicar_cursor(boton)
    assert boton.cursor().shape() == Qt.PointingHandCursor
    etiqueta = QLabel("x")
    aplicar_cursor(etiqueta)
    assert etiqueta.cursor().shape() == Qt.ArrowCursor
    deshabilitado = QPushButton("x")
    deshabilitado.setEnabled(False)
    aplicar_cursor(deshabilitado)
    assert deshabilitado.cursor().shape() == Qt.ArrowCursor
    assert es_clicable(boton) is True
    assert es_clicable(deshabilitado) is False


def test_regla_cursor_en_la_ventana(ventana):
    v = ventana
    # Botones habilitados son clickeables (mano).
    assert v._btn_verificar.cursor().shape() == Qt.PointingHandCursor
    # Botones deshabilitados muestran flecha.
    assert v._btn_deshacer.cursor().shape() == Qt.ArrowCursor
    # Etiquetas no clickeables: flecha.
    assert v._linea_estado.cursor().shape() == Qt.ArrowCursor


def test_regla_cursor_en_dialogo():
    desde_dialogo = DialogoAjustes(None)
    botones = list(desde_dialogo.findChildren(QPushButton))
    assert botones, "El diálogo de ajustes debe tener botones"
    for boton in botones:
        assert boton.cursor().shape() == Qt.PointingHandCursor
    desde_dialogo.deleteLater()


# -- diálogo de ajustes (ampliable, opción al cerrar la ventana) ---------------


def test_dialogo_ajustes_opcion_por_defecto_y_ampliable():
    dialogo = DialogoAjustes(None)
    assert dialogo.valor() == "bandeja"
    dialogo._combo.setCurrentIndex(1)
    assert dialogo.valor() == "salir"
    assert dialogo.windowFlags() & Qt.WindowMaximizeButtonHint
    dialogo.deleteLater()


def test_boton_de_engaraje_y_persistencia(ventana, base, monkeypatch):
    assert hasattr(ventana, "_btn_ajustes")

    class _Stub:
        def __init__(self, parent, al_cerrar):
            pass

        def exec(self):
            return QDialog.Accepted

        def valor(self):
            return "salir"

    monkeypatch.setattr(dialogos, "DialogoAjustes", _Stub)
    config_antes = Path(base.config_txt).read_text(encoding="utf-8")
    ventana._abrir_ajustes()
    estado = servicio.obtener_estado(base)
    assert estado["al_cerrar"] == "salir"
    # La config de APO (config.txt) no cambia.
    assert Path(base.config_txt).read_text(encoding="utf-8") == config_antes


def test_opcion_por_defecto_persiste_bandeja(ventana, base, monkeypatch):
    class _Stub:
        def __init__(self, parent, al_cerrar):
            pass

        def exec(self):
            return QDialog.Accepted

        def valor(self):
            return "bandeja"

    monkeypatch.setattr(dialogos, "DialogoAjustes", _Stub)
    ventana._abrir_ajustes()
    estado = servicio.obtener_estado(base)
    assert estado["al_cerrar"] == "bandeja"


def test_close_event_con_al_cerrar_salir_cierra_todo(base, monkeypatch):
    from wzswitch.estado import guardar_estado

    estado = servicio.obtener_estado(base)
    estado["al_cerrar"] = "salir"
    guardar_estado(base, estado)

    gestor = _GestorFalso()
    v = Ventana(base, gestor_atajos=gestor)
    assert v._al_cerrar_opcion() == "salir"
    v.close()
    assert v._saliendo is True
    assert gestor.detenido > 0
    v.salir()
