"""Prueba de humo de la UI (offscreen, Paso 2).

Verifica estructura de la ventana, clic en tarjetas, switch de EQ, refresco y
botones del Paso 3 deshabilitados. No prueba `RegisterHotKey` ni COM real:
`gestor_atajos=None` y salidas/APO simulados con `monkeypatch`.
"""

from pathlib import Path

import pytest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from wzswitch import servicio
from wzswitch.modelos import Salida
from wzswitch.ui import ventana as ventana_mod
from wzswitch.ui.ventana import Ventana
from wzswitch.ui.widgets import TarjetaPerfil

NOMBRES_INCLUIDOS = {
    "Juego",
    "Música",
    "Música · Más graves",
    "Música · Voz y acústico",
    "Música · Electrónica",
    "Plano",
}


@pytest.fixture(scope="session")
def app_qt():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture
def ventana(rutas_tmp, monkeypatch, app_qt):
    """Ventana sobre la config temporal, con salidas y APO simulados."""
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

    servicio.listar_perfiles(rutas_tmp)  # siembra los incluidos
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")

    ventana = Ventana(rutas_tmp, demo=False, gestor_atajos=None)
    yield ventana
    ventana.close()


def _tarjeta(tarjetas, archivo):
    for tarjeta in tarjetas:
        if tarjeta.archivo == archivo:
            return tarjeta
    raise AssertionError(f"No existe la tarjeta {archivo}")


def _contenido_config(rutas_tmp):
    return (Path(rutas_tmp.config_dir) / "config.txt").read_text(encoding="utf-8")


def test_estructura(ventana):
    assert ventana.windowTitle() == "WZ Switch"
    tarjetas = ventana.findChildren(TarjetaPerfil)
    assert len(tarjetas) == 6
    nombres = {tarjeta._lbl_nombre.text() for tarjeta in tarjetas}
    assert nombres == NOMBRES_INCLUIDOS
    activas = [tarjeta for tarjeta in tarjetas if tarjeta.property("activa")]
    assert len(activas) == 1
    assert activas[0].archivo == "Juego.txt"


def test_clic_tarjeta_aplica_perfil(ventana, rutas_tmp):
    tarjetas = ventana.findChildren(TarjetaPerfil)
    QTest.mouseClick(_tarjeta(tarjetas, "Musica.txt"), Qt.LeftButton)
    assert _contenido_config(rutas_tmp) == "Include: wzswitch\\Musica.txt\n"
    activas = [t for t in ventana.findChildren(TarjetaPerfil) if t.property("activa")]
    assert len(activas) == 1
    assert activas[0].archivo == "Musica.txt"


def test_switch_eq(ventana, rutas_tmp):
    servicio.aplicar_perfil(rutas_tmp, "Musica.txt")
    ventana.refrescar()
    ventana._switch.setChecked(False)
    assert _contenido_config(rutas_tmp) == "Include: wzswitch\\Plano.txt\n"
    ventana._switch.setChecked(True)
    assert _contenido_config(rutas_tmp) == "Include: wzswitch\\Musica.txt\n"


def test_refrescar_no_rompe(ventana):
    ventana.refrescar()
    ventana.refrescar()
    assert ventana.windowTitle() == "WZ Switch"
    assert len(ventana.findChildren(TarjetaPerfil)) == 6


def test_tamano_ventana_respeta_la_pantalla():
    # Arranque más grande que 900x640, pero nunca más que el monitor.
    assert ventana_mod._tamano_ventana(None) == (1040, 760)
    assert ventana_mod._tamano_ventana((1920, 1080)) == (1040, 760)
    ancho, alto = ventana_mod._tamano_ventana((1024, 600))
    assert 640 <= ancho <= 1024
    assert 480 <= alto <= 600
    # Un monitor muy chico conserva el mínimo usable.
    assert ventana_mod._tamano_ventana((320, 240)) == (640, 480)


def test_filtros_por_categoria(ventana):
    # Rediseño: pestañas Todos / Juego / Música / Importados.
    assert set(ventana._tarjetas) == {
        "Juego.txt",
        "Musica.txt",
        "Musica - Mas graves.txt",
        "Musica - Voz y acustico.txt",
        "Musica - Electronica.txt",
        "Plano.txt",
    }
    ventana._botones_filtro["Juego"].click()
    assert set(ventana._tarjetas) == {"Juego.txt"}
    ventana._botones_filtro["Música"].click()
    assert len(ventana._tarjetas) == 4
    assert all(
        archivo.startswith("Musica") for archivo in ventana._tarjetas
    )
    ventana._botones_filtro["Importados"].click()
    assert ventana._tarjetas == {}
    ventana._botones_filtro["Todos"].click()
    assert len(ventana._tarjetas) == 6


def test_filtro_importados_muestra_los_importados(ventana, rutas_tmp, datos_dir):
    servicio.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", preamp="mantener"
    )
    ventana.refrescar()
    ventana._botones_filtro["Importados"].click()
    assert set(ventana._tarjetas) == {"autoeq_valido.txt"}
    ventana._botones_filtro["Música"].click()
    assert "autoeq_valido.txt" not in ventana._tarjetas


def test_estados_botones_paso3(ventana):
    # En el fixture Juego está activo (es incluido, así que no se puede
    # eliminar) y al aplicar se creó un respaldo, así que Deshacer sí puede usarse.
    estados = {
        nombre: ventana.findChild(QPushButton, nombre).isEnabled()
        for nombre in ("btnImportar", "btnEditar", "btnEliminar", "btnDeshacer")
    }
    assert estados == {
        "btnImportar": True,
        "btnEditar": True,
        "btnEliminar": False,
        "btnDeshacer": True,
    }