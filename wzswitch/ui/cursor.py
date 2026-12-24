"""Cursor de manito en todo lo clicable y flecha en deshabilitados.

Regla única (no se repite en cada widget): cualquier widget que acepte
clics (botones, combos, listas, tarjetas, perillas) muestra la mano;
los deshabilitados y los no interactivos muestran flecha. Se aplica a
todas las widgets conocidas (`QApplication.allWidgets()`), incluidas
las de los diálogos.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QScrollBar,
    QSlider,
    QSpinBox,
    QTextEdit,
    QApplication,
)

from .widgets import PerillaVolumen, TarjetaPerfil

_CLASEES_CLICKEABLES = (
    QAbstractButton,
    QComboBox,
    QAbstractItemView,
    QSlider,
    QSpinBox,
    QLineEdit,
    QTextEdit,
    QPlainTextEdit,
    QScrollBar,
    TarjetaPerfil,
    PerillaVolumen,
)


def es_clicable(widget) -> bool:
    """True si `widget` acepta clics (y está habilitado)."""
    if not isinstance(widget, _CLASEES_CLICKEABLES):
        return False
    return widget.isEnabled()


def aplicar_cursor(widget) -> None:
    """Pone la mano si es clicable y habilitado; flecha en caso contrario."""
    widget.setCursor(Qt.PointingHandCursor if es_clicable(widget) else Qt.ArrowCursor)


def configurar_cursors() -> None:
    """Aplica la regla a todas las widgets existentes (incluidos diálogos)."""
    app = QApplication.instance()
    if app is None:
        return
    for widget in list(app.allWidgets()):
        aplicar_cursor(widget)
