"""Pruebas de la bandeja del sistema (M10, ESPECIFICACION 16).

Se corre offscreen con `servicio`/salidas simuladas. La presencia real del
ícono en la bandeja de Windows se verifica a mano.
"""

from pathlib import Path

import pytest

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from wzswitch import servicio
from wzswitch.modelos import Salida
from wzswitch.ui import dialogos
from wzswitch.ui import ventana as ventana_mod
from wzswitch.ui.app import NOMBRE_INSTANCIA, _iniciar_servidor_instancia
from wzswitch.ui.ventana import Ventana


@pytest.fixture(scope="session")
def app_qt():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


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


def _simular_apis(monkeypatch):
    salidas = [
        Salida(
            guid="{guid-de-prueba}",
            nombre="Auriculares de prueba",
            es_predeterminada=True,
            tiene_apo=True,
        )
    ]
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: list(salidas))
    monkeypatch.setattr(
        servicio,
        "obtener_info_apo",
        lambda: {
            "instalado": True,
            "install_dir": None,
            "config_dir": None,
            "version": "1.4.2",
        },
    )


@pytest.fixture
def base(rutas_tmp, monkeypatch, app_qt):
    _simular_apis(monkeypatch)
    servicio.listar_perfiles(rutas_tmp)
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    return rutas_tmp


@pytest.fixture
def ventana_con_bandeja(base, monkeypatch):
    monkeypatch.setattr(ventana_mod, "bandeja_disponible", lambda: True)
    gestor = _GestorFalso()
    v = Ventana(base, demo=False, gestor_atajos=gestor)
    assert v._bandeja is not None
    yield v
    v.salir()


def _acciones_texto(bandeja):
    return [a.text() for a in bandeja.menu.actions() if not a.isSeparator()]


def _accion(bandeja, texto):
    for accion in bandeja.menu.actions():
        if accion.text() == texto:
            return accion
    raise AssertionError(f"No existe la acción {texto!r}")


def test_cerrar_con_bandeja_oculta_y_avisa_una_sola_vez(ventana_con_bandeja, monkeypatch):
    v = ventana_con_bandeja
    avisos = []
    monkeypatch.setattr(
        v._bandeja.icono,
        "showMessage",
        lambda titulo, texto, icono=None, ms=0: avisos.append((titulo, texto)),
    )
    v.show()
    v.close()
    assert not v.isVisible()
    assert v._bandeja.activa
    assert v._bandeja.icono.isVisible()
    assert len(avisos) == 1
    assert "sigue funcionando en la bandeja" in avisos[0][1]
    assert "Doble clic para abrir" in avisos[0][1]

    v.show()
    v.close()
    assert not v.isVisible()
    assert len(avisos) == 1


def test_menu_se_construye_con_los_perfiles_reales(ventana_con_bandeja):
    v = ventana_con_bandeja
    v._bandeja._reconstruir_menu()
    textos = _acciones_texto(v._bandeja)
    perfiles = [p["archivo"] for p in v._perfiles]
    assert "Juego.txt" in perfiles
    for archivo in perfiles:
        nombre = next(
            p["nombre"] for p in v._perfiles if p["archivo"] == archivo
        )
        assert nombre in textos
    assert "EQ encendido" in textos
    assert "Abrir" in textos
    assert "Salir" in textos
    assert _accion(v._bandeja, "Juego").isChecked()
    assert _accion(v._bandeja, "EQ encendido").isChecked()


def test_aplicar_desde_bandeja_pasa_por_servicio_y_sincroniza_estado(
    ventana_con_bandeja, base
):
    v = ventana_con_bandeja
    v.hide()
    v._bandeja._reconstruir_menu()
    _accion(v._bandeja, "Música").trigger()

    estado = servicio.obtener_estado(base)
    assert estado["perfil_activo"] == "Musica.txt"
    assert not v.isVisible()
    assert v._perfil_activo() == "Musica.txt"
    v._bandeja._reconstruir_menu()
    assert _accion(v._bandeja, "Música").isChecked()
    assert not _accion(v._bandeja, "Juego").isChecked()


def test_aplicar_desde_bandeja_con_confirmacion_muestra_ventana(
    ventana_con_bandeja, base, monkeypatch
):
    v = ventana_con_bandeja
    v.hide()
    Path(base.config_txt).write_text("# modificado por otro programa\n", encoding="utf-8")
    llamadas = []
    monkeypatch.setattr(
        dialogos,
        "confirmar_modificacion_externa",
        lambda parent, mensaje: llamadas.append(mensaje) or True,
    )
    v._bandeja._reconstruir_menu()
    _accion(v._bandeja, "Música").trigger()

    assert llamadas, "la confirmación debe pasar por la ventana principal"
    assert v.isVisible()
    assert v._perfil_activo() == "Musica.txt"


def test_interruptor_eq_desde_bandeja(ventana_con_bandeja, base):
    v = ventana_con_bandeja
    v.hide()
    v._bandeja._reconstruir_menu()
    _accion(v._bandeja, "EQ encendido").setChecked(False)
    estado = servicio.obtener_estado(base)
    assert not estado["eq_encendido"]
    assert not v._switch.isChecked()
    v._bandeja._reconstruir_menu()
    assert not _accion(v._bandeja, "EQ encendido").isChecked()
    assert not v.isVisible()

    _accion(v._bandeja, "EQ encendido").setChecked(True)
    estado = servicio.obtener_estado(base)
    assert estado["eq_encendido"]
    assert v._switch.isChecked()


def test_salir_libera_atajos_y_quita_bandeja(ventana_con_bandeja):
    v = ventana_con_bandeja
    v.show()
    v._bandeja._reconstruir_menu()
    _accion(v._bandeja, "Salir").trigger()

    assert v._gestor_atajos.detenido >= 1
    assert not v._bandeja.activa
    assert not v._bandeja.icono.isVisible()
    assert not v.isVisible()


def test_sin_bandeja_cerrar_cierra_la_app(base, monkeypatch):
    monkeypatch.setattr(ventana_mod, "bandeja_disponible", lambda: False)
    gestor = _GestorFalso()
    v = Ventana(base, demo=False, gestor_atajos=gestor)
    assert v._bandeja is None
    v.show()
    v.close()
    assert v._gestor_atajos.detenido == 1
    assert not v.isVisible()


def test_demo_no_crea_bandeja(base, monkeypatch):
    monkeypatch.setattr(ventana_mod, "bandeja_disponible", lambda: True)
    gestor = _GestorFalso()
    v = Ventana(base, demo=True, gestor_atajos=gestor)
    assert v._bandeja is None
    v.show()
    v.close()
    assert gestor.detenido == 1
    assert not v.isVisible()


def test_segunda_instancia_muestra_ventana_oculta_en_bandeja(
    ventana_con_bandeja, monkeypatch, app_qt
):
    v = ventana_con_bandeja
    v.show()
    v.close()
    assert not v.isVisible()
    nombre = NOMBRE_INSTANCIA + "-prueba-bandeja"
    import wzswitch.ui.app as app_mod

    monkeypatch.setattr(app_mod, "NOMBRE_INSTANCIA", nombre)
    servidor = _iniciar_servidor_instancia(v)
    assert servidor is not None
    try:
        from PySide6.QtNetwork import QLocalSocket

        socket = QLocalSocket()
        socket.connectToServer(nombre)
        assert socket.waitForConnected(500)
        socket.write(b"traer")
        socket.flush()
        socket.waitForBytesWritten(500)
        for _ in range(20):
            app_qt.processEvents()
        socket.abort()
        assert v.isVisible()
    finally:
        servidor.close()
        from PySide6.QtNetwork import QLocalServer

        QLocalServer.removeServer(nombre)


def test_doble_clic_abre_ventana(ventana_con_bandeja):
    v = ventana_con_bandeja
    v.show()
    v.close()
    assert not v.isVisible()
    v._bandeja.icono.activated.emit(
        QSystemTrayIcon.ActivationReason.DoubleClick
    )
    assert v.isVisible()
