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
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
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
        self.setMinimumHeight(52)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(10)

        # Fila compacta (rediseño): tilde, nombre + descripción, categoría.
        self._lbl_tilde = QLabel("✓")
        self._lbl_tilde.setObjectName("tarjetaTilde")
        self._lbl_tilde.hide()
        layout.addWidget(self._lbl_tilde, 0, Qt.AlignVCenter)

        columna = QVBoxLayout()
        columna.setSpacing(1)
        self._lbl_nombre = QLabel(nombre)
        self._lbl_nombre.setObjectName("tarjetaNombre")
        self._lbl_descripcion = QLabel(descripcion)
        self._lbl_descripcion.setObjectName("tarjetaDescripcion")
        self._lbl_descripcion.setWordWrap(False)
        columna.addWidget(self._lbl_nombre)
        columna.addWidget(self._lbl_descripcion)
        layout.addLayout(columna, 1)

        self._lbl_categoria = QLabel(categoria)
        self._lbl_categoria.setObjectName("tarjetaCategoria")
        self._lbl_categoria.setProperty("cat", _categoria_a_tono(categoria))
        layout.addWidget(self._lbl_categoria, 0, Qt.AlignVCenter)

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


# ---------------------------------------------------------------------------
# Volumen extra (M9, ESPECIFICACION 15.2)
# ---------------------------------------------------------------------------

_VOLUMEN_MAX = 6.0
_VOLUMEN_PASO = 0.5
_VOLUMEN_PAUSA_MS = 450  # pausa corta tras teclado/botones antes de escribir
_VOLUMEN_PIXELES_POR_DB = 16.0
_TONOS = {
    "acento": QColor("#ff5a36"),
    "ambar": QColor("#ffb020"),
    "rojo": QColor("#ff5f5f"),
}


def tono_volumen(valor: float) -> str:
    """Tramo de color/aviso: `acento` (0), `ambar` (0,5..3) o `rojo` (>3)."""
    if valor <= 0:
        return "acento"
    if valor <= 3:
        return "ambar"
    return "rojo"


def aviso_volumen(valor: float) -> str:
    """Texto de aviso según el tramo ('' en 0)."""
    tono = tono_volumen(valor)
    if tono == "ambar":
        return "Puede distorsionar en los sonidos más fuertes"
    if tono == "rojo":
        return "Riesgo alto de distorsión. Si cruje, bajalo"
    return ""


class PerillaVolumen(QWidget):
    """Perilla de volumen extra: arrastre vertical, flechas y botones «−»/«+».

    Señales:
    - `valor_cambiado(float)` en cada cambio (solo refresca la UI).
    - `valor_comprometido(float)` al soltar el arrastre o tras una pausa corta
      con teclado/botones: es el momento de escribir `config.txt` (nunca durante
      el arrastre, ESPECIFICACION 15.1).
    """

    valor_cambiado = Signal(float)
    valor_comprometido = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._valor = 0.0
        self._y_inicial = None
        self._valor_inicial = 0.0
        self._arrastrando = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._comprometer)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Volumen extra")
        self.setFixedSize(72, 72)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Arrastrá hacia arriba o usá las flechas para subir el volumen")

    # -- valor -------------------------------------------------------------

    def valor(self) -> float:
        return self._valor

    def set_valor(self, valor: float, comprometer: bool = False) -> None:
        valor = _acotar(valor)
        if valor == self._valor:
            if comprometer:
                self.valor_comprometido.emit(valor)
            return
        self._valor = valor
        self.update()
        self.valor_cambiado.emit(valor)
        if comprometer:
            self.valor_comprometido.emit(valor)

    def subir(self, comprometer: bool = True):
        self.set_valor(self._valor + _VOLUMEN_PASO, comprometer=False)
        self._tras_teclado(comprometer)

    def bajar(self, comprometer: bool = True):
        self.set_valor(self._valor - _VOLUMEN_PASO, comprometer=False)
        self._tras_teclado(comprometer)

    def volver_a_cero(self, comprometer: bool = True):
        self.set_valor(0.0, comprometer=False)
        self._tras_teclado(comprometer)

    def _tras_teclado(self, comprometer: bool) -> None:
        if comprometer:
            self._timer.start(_VOLUMEN_PAUSA_MS)

    def _comprometer(self) -> None:
        self._timer.stop()
        self.valor_comprometido.emit(self._valor)

    # -- interacción -------------------------------------------------------

    def keyPressEvent(self, evento):
        tecla = evento.key()
        if tecla in (Qt.Key_Up, Qt.Key_Right):
            self.subir()
            return
        if tecla in (Qt.Key_Down, Qt.Key_Left):
            self.bajar()
            return
        if tecla == Qt.Key_Home:
            self.volver_a_cero()
            return
        if tecla == Qt.Key_End:
            self.set_valor(_VOLUMEN_MAX, comprometer=False)
            self._tras_teclado(True)
            return
        super().keyPressEvent(evento)

    def mousePressEvent(self, evento):
        if evento.button() == Qt.LeftButton:
            self.setFocus()
            self._arrastrando = True
            self._y_inicial = evento.position().y()
            self._valor_inicial = self._valor
            self._timer.stop()
            return
        super().mousePressEvent(evento)

    def mouseMoveEvent(self, evento):
        if not self._arrastrando or self._y_inicial is None:
            return
        delta = self._y_inicial - evento.position().y()  # arriba = positivo
        self.set_valor(self._valor_inicial + delta / _VOLUMEN_PIXELES_POR_DB)

    def mouseReleaseEvent(self, evento):
        if self._arrastrando and evento.button() == Qt.LeftButton:
            self._arrastrando = False
            self._y_inicial = None
            self._comprometer()  # una sola escritura al soltar
            return
        super().mouseReleaseEvent(evento)

    # -- dibujo ------------------------------------------------------------

    def paintEvent(self, evento):
        tono = _TONOS[tono_volumen(self._valor)]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        margen = 8
        rect = QRectF(margen, margen, self.width() - 2 * margen, self.height() - 2 * margen)
        painter.setPen(QPen(QColor("#3a3a44"), 6))
        painter.drawArc(rect, 225 * 16, -270 * 16)
        fraccion = self._valor / _VOLUMEN_MAX if _VOLUMEN_MAX else 0.0
        painter.setPen(QPen(tono, 6))
        painter.drawArc(rect, 225 * 16, int(-270 * 16 * fraccion))

        painter.setPen(QColor("#f2f2f4"))
        fuente = painter.font()
        fuente.setPointSize(10)
        fuente.setBold(True)
        painter.setFont(fuente)
        painter.drawText(self.rect(), Qt.AlignCenter, f"+{self._valor:.1f}")

        if self.hasFocus():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(tono)
            painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), 30, 30)


def _acotar(valor: float) -> float:
    """Ajusta `valor` al rango 0..6 en pasos de 0,5."""
    try:
        valor = float(valor)
    except (TypeError, ValueError):
        return 0.0
    if valor != valor:  # NaN
        return 0.0
    pasos = round(valor / _VOLUMEN_PASO)
    return max(0.0, min(_VOLUMEN_MAX, pasos * _VOLUMEN_PASO))


class ControlVolumen(QWidget):
    """Perilla + «−»/«+» + «Volver a 0» + aviso según el valor (M9).

    Reenvía `valor_comprometido` para que la ventana escriba una sola vez.
    """

    valor_comprometido = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._construir()
        self._actualizar(0.0)

    def _construir(self):
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(6)
        fila = QHBoxLayout()
        fila.setSpacing(8)

        self._btn_menos = QPushButton("−")
        self._btn_menos.setObjectName("btnVolumenMenos")
        self._btn_menos.setFixedWidth(34)
        self._btn_menos.setToolTip("Bajar 0,5 dB")
        self._perilla = PerillaVolumen()
        self._btn_mas = QPushButton("+")
        self._btn_mas.setObjectName("btnVolumenMas")
        self._btn_mas.setFixedWidth(34)
        self._btn_mas.setToolTip("Subir 0,5 dB")
        self._btn_cero = QPushButton("Volver a 0")
        self._btn_cero.setObjectName("btnVolumenCero")

        self._lbl_valor = QLabel("+0.0 dB")
        self._lbl_valor.setObjectName("valorVolumen")

        fila.addWidget(self._btn_menos)
        fila.addWidget(self._perilla)
        fila.addWidget(self._btn_mas)
        columna = QVBoxLayout()
        columna.setSpacing(2)
        columna.addWidget(self._lbl_valor)
        self._lbl_aviso = QLabel("")
        self._lbl_aviso.setObjectName("avisoVolumen")
        self._lbl_aviso.setWordWrap(True)
        columna.addWidget(self._lbl_aviso)
        columna.addWidget(self._btn_cero, 0, Qt.AlignLeft)
        fila.addLayout(columna, 1)
        raiz.addLayout(fila)

        self._btn_menos.clicked.connect(lambda _=False: self._perilla.bajar())
        self._btn_mas.clicked.connect(lambda _=False: self._perilla.subir())
        self._btn_cero.clicked.connect(lambda _=False: self._perilla.volver_a_cero())
        self._perilla.valor_cambiado.connect(self._actualizar)
        self._perilla.valor_comprometido.connect(self.valor_comprometido)

    def _actualizar(self, valor: float):
        self._lbl_valor.setText(f"+{valor:.1f} dB")
        aviso = aviso_volumen(valor)
        self._lbl_aviso.setText(aviso)
        tono = tono_volumen(valor)
        for widget in (self._lbl_valor, self._lbl_aviso):
            widget.setProperty("tono", tono)
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        self._perilla.setProperty("tono", tono)

    # -- API para la ventana y las pruebas --------------------------------

    def perilla(self) -> PerillaVolumen:
        return self._perilla

    def valor(self) -> float:
        return self._perilla.valor()

    def set_valor(self, valor: float):
        self._perilla.set_valor(valor)

    def aviso(self) -> str:
        return self._lbl_aviso.text()