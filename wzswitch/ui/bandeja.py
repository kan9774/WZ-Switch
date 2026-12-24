"""Bandeja del sistema de WZ Switch (ESPECIFICACION 16, M10).

El ícono vive en la bandeja mientras la ventana está oculta. El menú de clic
derecho muestra los perfiles reales, el interruptor de EQ, «Abrir» y «Salir»;
las acciones delegan en la ventana, que reutiliza `servicio.py` y el flujo
normal de confirmaciones. No se escribe ninguna clave de autoarranque.
"""

import sys
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

TITULO = "WZ Switch"
AVISO_BANDEJA = (
    "WZ Switch sigue funcionando en la bandeja. "
    "Doble clic para abrir; clic derecho para el menú."
)


def bandeja_disponible() -> bool:
    """True si el entorno ofrece una bandeja del sistema utilizable."""
    return bool(QSystemTrayIcon.isSystemTrayAvailable())


def icono_bandeja() -> QIcon:
    """Ícono propio de la app (el de la ventana o el recurso empaquetado)."""
    app = QApplication.instance()
    if app is not None and not app.windowIcon().isNull():
        return app.windowIcon()
    candidatos = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidatos.append(Path(meipass) / "recursos" / "wzswitch.ico")
    candidatos.append(Path(__file__).resolve().parents[2] / "recursos" / "wzswitch.ico")
    for ruta in candidatos:
        if ruta.exists():
            icono = QIcon(str(ruta))
            if not icono.isNull():
                return icono
    return QIcon()


class Bandeja(QObject):
    """Ícono + menú contextual; delega siempre en la ventana principal."""

    def __init__(self, ventana, icono=None, parent=None):
        super().__init__(parent if parent is not None else ventana)
        self._ventana = ventana
        self._estado = {}
        self._perfiles = []
        self._avisado = False
        self._activa = False
        self._icono = QSystemTrayIcon(icono if icono is not None else icono_bandeja())
        self._icono.setToolTip(TITULO)
        self._menu = QMenu()
        self._menu.aboutToShow.connect(self._reconstruir_menu)
        self._icono.setContextMenu(self._menu)
        self._icono.activated.connect(self._al_activar)
        self._reconstruir_menu()

    @property
    def activa(self) -> bool:
        return self._activa

    @property
    def icono(self):
        return self._icono

    @property
    def menu(self):
        return self._menu

    def iniciar(self):
        self._icono.show()
        self._activa = True

    def detener(self):
        """Quita el ícono de la bandeja (al salir del todo)."""
        self._icono.hide()
        self._icono.setContextMenu(None)
        self._activa = False

    def actualizar(self, estado, perfiles):
        """Guarda el último estado para refrescar el menú al abrirse."""
        self._estado = dict(estado or {})
        self._perfiles = list(perfiles or [])

    def avisar_primera_vez(self):
        """Muestra el aviso de «sigue en la bandeja» solo una vez por sesión."""
        if self._avisado:
            return
        self._avisado = True
        self._icono.showMessage(
            TITULO,
            AVISO_BANDEJA,
            QSystemTrayIcon.MessageIcon.Information,
            5000,
        )

    def _al_activar(self, motivo):
        if motivo == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._ventana.mostrar_ventana()

    def _reconstruir_menu(self):
        """Arma el menú con los perfiles reales y el estado actual."""
        self._menu.clear()
        activo = self._estado.get("perfil_activo")
        eq_encendido = bool(self._estado.get("eq_encendido"))
        for perfil in self._perfiles:
            archivo = perfil.get("archivo", "")
            if not archivo:
                continue
            nombre = perfil.get("nombre") or Path(archivo).stem
            accion = QAction(nombre, self._menu)
            accion.setCheckable(True)
            accion.setChecked(archivo == activo)
            accion.triggered.connect(
                lambda _=False, a=archivo: self._ventana.aplicar_desde_bandeja(a)
            )
            self._menu.addAction(accion)
        if self._perfiles:
            self._menu.addSeparator()
        accion_eq = QAction("EQ encendido", self._menu)
        accion_eq.setCheckable(True)
        accion_eq.setChecked(eq_encendido)
        accion_eq.toggled.connect(
            lambda encendido: self._ventana.cambiar_eq_desde_bandeja(bool(encendido))
        )
        self._menu.addAction(accion_eq)
        self._menu.addSeparator()
        accion_abrir = self._menu.addAction("Abrir")
        accion_abrir.triggered.connect(lambda _=False: self._ventana.mostrar_ventana())
        accion_salir = self._menu.addAction("Salir")
        accion_salir.triggered.connect(lambda _=False: self._ventana.salir())
