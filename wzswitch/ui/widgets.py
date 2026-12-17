"""Widgets propios de WZ Switch: tarjeta de perfil, interruptor de EQ y
pastilla de estado (ESPECIFICACION 8.2).

La tarjeta aplica el perfil con un clic en cualquier parte (o Enter/Espacio
con foco) y nunca con doble clic. El interruptor es una pastilla deslizante
dibujada a mano, accesible con teclado.
"""

from PySide6.QtCore import (
    QEasingCurve,
    Property,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QVBoxLayout,
)

# Colores de la paleta (ESPECIFICACION 8.1), usados por SwitchEQ.
_ACENTO = QColor("#ff5a36")
_ACENTO_HOVER = QColor("#ff7048")
_GRIS = QColor("#3a3a44")
_BLANCO = QColor("#f2f2f4")


class TarjetaPerfil(QFrame):
    """Tarjeta clicable de un perfil de EQ.

    Señal `clicked(str)` con el nombre de archivo del perfil. Señal
    `menu_contextual(str, QPoint)` con el archivo y el punto global del clic
    derecho; la ventana decide qué menú mostrar. Propiedad dinámica `activa`
    para el estilo `[activa="true"]` del QSS.
    """

    clicked = Signal(str)
    menu_contextual = Signal(str, QPoint)

    def __init__(self, archivo: str, nombre: str, categoria: str, descripcion: str, parent=None):
        super().__init__(parent)
        self._archivo = archivo
        self.setObjectName("tarjetaPerfil")
        self.setProperty("activa", False)
        self.setProperty("seleccionada", False)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(96)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        fila = QHBoxLayout()
        fila.setSpacing(8)
        self._lbl_nombre = QLabel(nombre)
        self._lbl_nombre.setObjectName("tarjetaNombre")
        self._lbl_tilde = QLabel("✓")
        self._lbl_tilde.setObjectName("tarjetaTilde")
        self._lbl_tilde.hide()
        fila.addWidget(self._lbl_nombre)
        fila.addStretch(1)
        fila.addWidget(self._lbl_tilde)
        layout.addLayout(fila)

        self._lbl_categoria = QLabel(categoria)
        self._lbl_categoria.setObjectName("tarjetaCategoria")
        self._lbl_categoria.setProperty("cat", _categoria_a_tono(categoria))
        layout.addWidget(self._lbl_categoria, 0, Qt.AlignLeft)

        self._lbl_descripcion = QLabel(descripcion)
        self._lbl_descripcion.setObjectName("tarjetaDescripcion")
        self._lbl_descripcion.setWordWrap(True)
        layout.addWidget(self._lbl_descripcion)
        layout.addStretch(1)

    # -- estado ----------------------------------------------------------------

    @property
    def archivo(self) -> str:
        return self._archivo

    def set_activa(self, activa: bool) -> None:
        if self.property("activa") == activa:
            return
        self.setProperty("activa", activa)
        self._lbl_tilde.setVisible(activa)
        self.style().unpolish(self)
        self.style().polish(self)

    def es_activa(self) -> bool:
        return bool(self.property("activa"))

    def set_seleccionada(self, seleccionada: bool) -> None:
        if self.property("seleccionada") == seleccionada:
            return
        self.setProperty("seleccionada", seleccionada)
        self.style().unpolish(self)
        self.style().polish(self)

    # -- interacción -------------------------------------------------------------

    def mouseReleaseEvent(self, evento):
        if evento.button() == Qt.LeftButton and self.rect().contains(evento.position().toPoint()):
            self.clicked.emit(self._archivo)
        super().mouseReleaseEvent(evento)

    def contextMenuEvent(self, evento):
        """Clic derecho: avisa a la ventana con el punto global del cursor."""
        evento.accept()
        self.menu_contextual.emit(self._archivo, evento.globalPos())

    def keyPressEvent(self, evento):
        if evento.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit(self._archivo)
            return
        super().keyPressEvent(evento)


def _categoria_a_tono(categoria: str) -> str:
    """Mapea la categoría visible al tono del QSS (`juego`, `musica`, ...)."""
    c = categoria.lower()
    if c.startswith("juego"):
        return "juego"
    if c.startswith("música") or c.startswith("musica"):
        return "musica"
    if c.startswith("plano"):
        return "plano"
    return "importado"


class SwitchEQ(QAbstractButton):
    """Interruptor de pastilla 'EQ encendido' (46×26, círculo deslizante)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedSize(58, 34)
        self._deslizador = 0.0  # 0.0 apagado, 1.0 encendido
        self._animacion = QPropertyAnimation(self, b"deslizador", self)
        self._animacion.setDuration(140)
        self._animacion.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._al_cambiar)

    def _al_cambiar(self, encendido: bool):
        self._animacion.stop()
        self._animacion.setStartValue(self._deslizador)
        self._animacion.setEndValue(1.0 if encendido else 0.0)
        self._animacion.start()

    def deslizador(self) -> float:
        return self._deslizador

    def setDeslizador(self, valor: float) -> None:
        self._deslizador = float(valor)
        self.update()

    # Propiedad animable para QPropertyAnimation.
    deslizador = Property(float, deslizador, setDeslizador)

    def sizeHint(self):
        from PySide6.QtCore import QSize

        return QSize(58, 34)

    def paintEvent(self, evento):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        alto = self.height()
        ancho_pista = 46
        x = (self.width() - ancho_pista) / 2
        y = (alto - 26) / 2
        fondo = QColor("#3a3a44") if self._deslizador < 0.5 else _ACENTO
        if self.underMouse():
            fondo = QColor("#4a4a55") if self._deslizador < 0.5 else _ACENTO_HOVER
        painter.setPen(Qt.NoPen)
        painter.setBrush(fondo)
        painter.drawRoundedRect(QRectF(x, y, ancho_pista, 26), 13, 13)

        diametro = 20
        recorrido = ancho_pista - diametro - 6
        cx = x + 3 + recorrido * self._deslizador
        cy = y + 3
        painter.setBrush(_BLANCO)
        painter.drawEllipse(QRectF(cx, cy, diametro, diametro))

        if self.hasFocus():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(_ACENTO_HOVER)
            painter.drawRoundedRect(QRectF(x - 3, y - 3, ancho_pista + 6, 32), 15, 15)


class PastillaEstado(QLabel):
    """Pastilla de estado general con tono: `ok`, `aviso`, `error`, `neutro`."""

    def __init__(self, texto: str = "", parent=None):
        super().__init__(texto, parent)
        self.setObjectName("pastilla")
        self.setProperty("tono", "neutro")
        self.setAlignment(Qt.AlignCenter)

    def set_tono(self, tono: str) -> None:
        if self.property("tono") == tono:
            return
        self.setProperty("tono", tono)
        self.style().unpolish(self)
        self.style().polish(self)