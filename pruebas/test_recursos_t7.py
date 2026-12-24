"""Pruebas de recursos empaquetados (T7): `directorio_recursos`/`ruta_recurso`.

Simulan PyInstaller con monkeypatch de `sys.frozen` y `sys._MEIPASS`; no leen
ni escriben archivos fuera de `tmp_path` (salvo verificar rutas de desarrollo).
"""

import sys
from pathlib import Path

from wzswitch import instalacion, rutas
from wzswitch.ui import app as app_mod


def test_directorio_recursos_en_desarrollo(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    esperado = Path(rutas.__file__).resolve().parent.parent
    assert rutas.directorio_recursos() == esperado
    assert ruta_existente(esperado, "recursos", "wzswitch.ico")
    assert rutas.ruta_recurso("recursos", "wzswitch.ico") == (
        esperado / "recursos" / "wzswitch.ico"
    )
    assert rutas.ruta_recurso("no", "existe", "x.ico") is None


def ruta_existente(base, *partes):
    return (base.joinpath(*partes)).exists()


def test_directorio_recursos_frozen_usa_meipass(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "otro" / "WZSwitch.exe"))
    qss = tmp_path / "wzswitch" / "ui" / "estilos.qss"
    qss.parent.mkdir(parents=True)
    qss.write_text("QWidget {}", encoding="utf-8")
    ico = tmp_path / "recursos" / "wzswitch.ico"
    ico.parent.mkdir(parents=True)
    ico.write_bytes(b"ico")

    assert rutas.directorio_recursos() == tmp_path
    assert rutas.ruta_recurso("wzswitch", "ui", "estilos.qss") == qss
    assert rutas.ruta_recurso("recursos", "wzswitch.ico") == ico
    assert instalacion._directorio_vendor() == tmp_path / "vendor"


def test_directorio_recursos_frozen_sin_meipass_usa_carpeta_del_exe(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "WZSwitch.exe"))

    assert rutas.directorio_recursos() == tmp_path
    assert rutas.ruta_recurso("recursos", "wzswitch.ico") is None


def test_directorio_vendor_en_desarrollo(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    esperado = Path(instalacion.__file__).resolve().parent.parent / "vendor"
    assert instalacion._directorio_vendor() == esperado


def test_aplicar_estilo_usa_recurso_empaquetado(monkeypatch, tmp_path):
    qss = tmp_path / "wzswitch" / "ui" / "estilos.qss"
    qss.parent.mkdir(parents=True)
    qss.write_text("QWidget { color: red; }", encoding="utf-8")
    pedidos = []

    def fake_recurso(*partes):
        pedidos.append(partes)
        return qss

    class _App:
        def __init__(self):
            self.estilo = None
            self.qss = None

        def setStyle(self, estilo):
            self.estilo = estilo

        def setStyleSheet(self, texto):
            self.qss = texto

    monkeypatch.setattr(app_mod, "ruta_recurso", fake_recurso)
    app = _App()
    app_mod._aplicar_estilo(app)

    assert pedidos == [("wzswitch", "ui", "estilos.qss")]
    assert app.estilo == "Fusion"
    assert app.qss == "QWidget { color: red; }"


def test_aplicar_estilo_sin_recurso_no_falla(monkeypatch):
    monkeypatch.setattr(app_mod, "ruta_recurso", lambda *partes: None)

    class _App:
        def __init__(self):
            self.estilo = None
            self.qss = None

        def setStyle(self, estilo):
            self.estilo = estilo

        def setStyleSheet(self, texto):
            self.qss = texto

    app = _App()
    app_mod._aplicar_estilo(app)
    assert app.estilo == "Fusion"
    assert app.qss is None
