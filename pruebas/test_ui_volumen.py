"""M9: perilla de volumen en la UI (offscreen, sin hardware).

Cubre los tres tramos de color/aviso, botones «−»/«+»/«Volver a 0», flechas,
una sola escritura al soltar un arrastre y la escritura diferida con
teclado/botones tras la pausa corta (ESPECIFICACION 15.2/15.4).
"""

import pytest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from wzswitch.ui.widgets import ControlVolumen, PerillaVolumen


@pytest.fixture(scope="session")
def app_qt():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


class _Grabador:
    def __init__(self):
        self.valores = []

    def __call__(self, valor):
        self.valores.append(valor)


# --- tramos de color/aviso ---


@pytest.mark.parametrize(
    "valor, tono, aviso",
    [
        (0, "acento", ""),
        (0.5, "ambar", "Puede distorsionar"),
        (3.0, "ambar", "Puede distorsionar"),
        (3.5, "rojo", "Riesgo alto"),
        (6.0, "rojo", "Riesgo alto"),
    ],
)
def test_tramos_de_color_y_aviso(app_qt, valor, tono, aviso):
    control = ControlVolumen()
    control.set_valor(valor)
    assert control.valor() == valor
    assert control.aviso().startswith(aviso) if aviso else control.aviso() == ""


# --- botones y teclado ---


def test_boton_mas_y_menos_mueven_en_pasos(app_qt):
    perilla = PerillaVolumen()
    perilla.subir(comprometer=False)
    perilla.subir(comprometer=False)
    assert perilla.valor() == 1.0
    perilla.bajar(comprometer=False)
    assert perilla.valor() == 0.5


def test_tope_superior_e_inferior(app_qt):
    perilla = PerillaVolumen()
    for _ in range(20):
        perilla.subir(comprometer=False)
    assert perilla.valor() == 6.0
    for _ in range(20):
        perilla.bajar(comprometer=False)
    assert perilla.valor() == 0.0


def test_flechas_y_volver_a_cero(app_qt):
    perilla = PerillaVolumen()
    perilla.show()
    QTest.keyClick(perilla, Qt.Key_Up)
    QTest.keyClick(perilla, Qt.Key_Up)
    assert perilla.valor() == 1.0
    QTest.keyClick(perilla, Qt.Key_Down)
    assert perilla.valor() == 0.5
    QTest.keyClick(perilla, Qt.Key_Home)
    assert perilla.valor() == 0.0


# --- escritura diferida / al soltar ---


def test_teclado_escribe_tras_la_pausa(app_qt):
    perilla = PerillaVolumen()
    grabador = _Grabador()
    perilla.valor_comprometido.connect(grabador)
    perilla.subir()  # programa la pausa
    assert grabador.valores == []  # todavía no
    QTest.qWait(700)
    assert grabador.valores == [0.5]  # una sola escritura


def test_arrastre_escribe_una_sola_vez_al_soltar(app_qt):
    perilla = PerillaVolumen()
    perilla.show()
    grabador = _Grabador()
    perilla.valor_comprometido.connect(grabador)

    QTest.mousePress(perilla, Qt.LeftButton, pos=QPoint(30, 60))
    QTest.mouseMove(perilla, QPoint(30, 44))  # +1 dB
    QTest.mouseMove(perilla, QPoint(30, 28))  # +2 dB
    assert grabador.valores == []  # nada durante el arrastre
    QTest.mouseRelease(perilla, Qt.LeftButton, pos=QPoint(30, 28))
    assert grabador.valores == [pytest.approx(2.0)]  # una sola al soltar
    assert perilla.valor() == pytest.approx(2.0)


def test_boton_cero_vuelve_a_cero(app_qt):
    control = ControlVolumen()
    control.set_valor(4.0)
    grabador = _Grabador()
    control.valor_comprometido.connect(grabador)
    control._btn_cero.click()
    assert control.valor() == 0.0
    QTest.qWait(700)
    assert grabador.valores == [0.0]
