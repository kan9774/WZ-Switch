"""Pruebas offscreen del asistente de primer uso (T6, ESPECIFICACION 8.3/7.3).

No se ejecuta nada real: `servicio.configurar_equipo`, el selector, el
reinicio y las salidas van monkeyparcheados. El `QThread` real del progreso
se usa con un fake rápido y un bucle de eventos acotado (`_esperar`).
"""

import time

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton

from wzswitch import instalacion, servicio
from wzswitch.estado import cargar_estado
from wzswitch.modelos import Salida, resultado_error, resultado_ok
from wzswitch.ui.asistente import (
    AsistenteConfiguracion,
    _PAG_LISTO,
    _PAG_PROGRESO,
    _PAG_RESUMEN,
)


@pytest.fixture(scope="session")
def app_qt():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _salida(guid="{guid-audio}", nombre="Auriculares", predeterminada=True, apo=False):
    return Salida(
        guid=guid,
        nombre=nombre,
        es_predeterminada=predeterminada,
        tiene_apo=apo,
    )


def _esperar(condicion, app, timeout=5.0):
    """Da vueltas al bucle de eventos hasta que `condicion()` se cumple."""
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        app.processEvents()
        if condicion():
            return True
        time.sleep(0.005)
    return condicion()


def _configura_ok(monkeypatch, install_dir=None):
    """`configurar_equipo` fake que termina bien al primer intento."""
    monkeypatch.setattr(
        servicio,
        "configurar_equipo",
        lambda rutas, **k: resultado_ok(
            "Equipo configurado. Marcá tu salida en el selector de Equalizer APO.",
            {"requiere_selector": True, "install_dir": install_dir, "version": "1.4.2"},
        ),
    )


# -- modo demo --------------------------------------------------------------------


def test_demo_no_ejecuta_configuracion(rutas_tmp, monkeypatch, app_qt):
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: [])

    def no_debe(*args, **kwargs):
        raise AssertionError("la demo no debe configurar de verdad")

    monkeypatch.setattr(servicio, "configurar_equipo", no_debe)
    avisos = []
    monkeypatch.setattr(
        "wzswitch.ui.asistente.QMessageBox.information",
        lambda *args, **kwargs: avisos.append(args),
    )
    asistente = AsistenteConfiguracion(rutas_tmp, demo=True)
    try:
        asistente._paginas.setCurrentIndex(_PAG_RESUMEN)
        asistente._al_configurar()
        assert avisos, "la demo debe avisar que no ejecuta la configuración"
        assert asistente._paginas.currentIndex() == _PAG_RESUMEN
    finally:
        asistente.close()


# -- configuración real (paso 4 de 8.3) ----------------------------------------------


def test_configurar_ok_abre_selector_y_muestra_marcaje(rutas_tmp, monkeypatch, app_qt, tmp_path):
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: [_salida()])
    install = tmp_path / "Equalizer APO"
    install.mkdir()
    _configura_ok(monkeypatch, install_dir=str(install))
    abiertos = []
    monkeypatch.setattr(
        instalacion,
        "abrir_selector_official",
        lambda carpeta: abiertos.append(carpeta) or True,
    )
    asistente = AsistenteConfiguracion(rutas_tmp)
    try:
        asistente._al_configurar()
        assert _esperar(lambda: asistente._paginas.currentIndex() == _PAG_LISTO, app_qt)
        assert abiertos == [str(install)]
        assert "Auriculares" in asistente._lbl_listo_detalle.text()
        assert asistente.findChild(QPushButton, "btnVerificar") is not None
        assert asistente.findChild(QPushButton, "btnReabrirSelector") is not None
    finally:
        asistente.close()


def test_configurar_error_muestra_reintentar(rutas_tmp, monkeypatch, app_qt):
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: [_salida()])
    llamados = []

    def fake(rutas, **k):
        llamados.append(1)
        if len(llamados) == 1:
            return resultado_error("No se hizo ningún cambio. Podés intentarlo de nuevo.")
        return resultado_ok(
            "Equipo configurado.", {"requiere_selector": True, "install_dir": None}
        )

    monkeypatch.setattr(servicio, "configurar_equipo", fake)
    monkeypatch.setattr(instalacion, "abrir_selector_official", lambda carpeta: False)
    asistente = AsistenteConfiguracion(rutas_tmp)
    try:
        asistente._al_configurar()
        assert _esperar(
            lambda: len(llamados) == 1
            and asistente.findChild(QPushButton, "btnReintentar") is not None,
            app_qt,
        )
        assert "No se hizo ningún cambio" in asistente._lbl_progreso_detalle.text()
        reintentar = asistente.findChild(QPushButton, "btnReintentar")
        assert reintentar is not None
        reintentar.click()
        assert _esperar(lambda: asistente._paginas.currentIndex() == _PAG_LISTO, app_qt)
        assert len(llamados) == 2
    finally:
        asistente.close()


# -- verificación en solo lectura (7.3) ------------------------------------------------


def test_verificacion_sin_apo_avisa_y_no_ofrece_reinicio(rutas_tmp, monkeypatch, app_qt):
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: [_salida(apo=False)])
    _configura_ok(monkeypatch)
    monkeypatch.setattr(instalacion, "abrir_selector_official", lambda carpeta: True)
    asistente = AsistenteConfiguracion(rutas_tmp)
    try:
        asistente._al_configurar()
        assert _esperar(lambda: asistente._paginas.currentIndex() == _PAG_LISTO, app_qt)
        asistente.findChild(QPushButton, "btnVerificar").click()
        assert "Todavía no se ve el EQ activo" in asistente._lbl_listo_detalle.text()
        assert asistente.findChild(QPushButton, "btnReiniciarAhora") is None
        assert asistente.findChild(QPushButton, "btnReiniciarMasTarde") is None
    finally:
        asistente.close()


def test_verificacion_con_apo_ofrece_reinicio(rutas_tmp, monkeypatch, app_qt):
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: [_salida(apo=True)])
    _configura_ok(monkeypatch)
    monkeypatch.setattr(instalacion, "abrir_selector_official", lambda carpeta: True)
    asistente = AsistenteConfiguracion(rutas_tmp)
    try:
        asistente._al_configurar()
        assert _esperar(lambda: asistente._paginas.currentIndex() == _PAG_LISTO, app_qt)
        asistente.findChild(QPushButton, "btnVerificar").click()
        assert "quedó activo" in asistente._lbl_listo.text()
        assert asistente.findChild(QPushButton, "btnReiniciarAhora") is not None
        assert asistente.findChild(QPushButton, "btnReiniciarMasTarde") is not None
    finally:
        asistente.close()


# -- reinicio: «Reiniciar ahora» / «Más tarde» (7.3) -----------------------------------


def test_reiniciar_ahora_escribe_runonce_y_reinicia(rutas_tmp, monkeypatch, app_qt):
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: [_salida(apo=True)])
    _configura_ok(monkeypatch)
    monkeypatch.setattr(instalacion, "abrir_selector_official", lambda carpeta: True)
    programados, reinicios = [], []
    monkeypatch.setattr(
        instalacion, "programar_reinicio", lambda: programados.append(1) or True
    )
    monkeypatch.setattr(
        instalacion, "reiniciar_sistema", lambda: reinicios.append(1) or True
    )
    asistente = AsistenteConfiguracion(rutas_tmp)
    try:
        asistente._al_configurar()
        assert _esperar(lambda: asistente._paginas.currentIndex() == _PAG_LISTO, app_qt)
        asistente.findChild(QPushButton, "btnVerificar").click()
        asistente.findChild(QPushButton, "btnReiniciarAhora").click()
        assert programados, "«Reiniciar ahora» debe escribir el RunOnce primero"
        assert reinicios, "«Reiniciar ahora» debe reiniciar Windows"
        assert asistente._lbl_listo.text() == "¡Listo! Ya podés escuchar la diferencia"
        assert not asistente._widget_final.isHidden()
    finally:
        asistente.close()


def test_mas_tarde_marca_reinicio_pendiente(rutas_tmp, monkeypatch, app_qt):
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: [_salida(apo=True)])
    _configura_ok(monkeypatch)
    monkeypatch.setattr(instalacion, "abrir_selector_official", lambda carpeta: True)
    asistente = AsistenteConfiguracion(rutas_tmp)
    try:
        asistente._al_configurar()
        assert _esperar(lambda: asistente._paginas.currentIndex() == _PAG_LISTO, app_qt)
        asistente.findChild(QPushButton, "btnVerificar").click()
        asistente.findChild(QPushButton, "btnReiniciarMasTarde").click()
        assert cargar_estado(rutas_tmp)["reinicio_pendiente"] is True
        assert not asistente._widget_final.isHidden()
    finally:
        asistente.close()


def test_estado_reinicio_pendiente_persiste(rutas_tmp):
    assert cargar_estado(rutas_tmp)["reinicio_pendiente"] is False
    assert servicio.marcar_reinicio_pendiente(rutas_tmp, True) is True
    assert cargar_estado(rutas_tmp)["reinicio_pendiente"] is True
    assert servicio.marcar_reinicio_pendiente(rutas_tmp, False) is False
    assert cargar_estado(rutas_tmp)["reinicio_pendiente"] is False


# -- estado final: interruptor y «Terminar» (8.3 paso 5) --------------------------------


def test_terminar_emite_y_acepta(rutas_tmp, monkeypatch, app_qt):
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: [_salida()])
    completados = []
    asistente = AsistenteConfiguracion(rutas_tmp)
    try:
        asistente.configuracion_completada.connect(lambda: completados.append(True))
        asistente._mostrar_listo_final()
        asistente.findChild(QPushButton, "btnTerminar").click()
        assert completados == [True]
        assert asistente.result() == QDialog.Accepted
    finally:
        asistente.close()


def test_switch_final_revoca_si_la_fachada_falla(rutas_tmp, monkeypatch, app_qt):
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: [_salida()])
    monkeypatch.setattr(
        servicio, "encender_eq", lambda rutas, **k: resultado_error("sin APO activo")
    )
    asistente = AsistenteConfiguracion(rutas_tmp)
    try:
        asistente._mostrar_listo_final()
        asistente._switch_final.setChecked(True)
        assert asistente._switch_final.isChecked() is False
    finally:
        asistente.close()


# -- ventana: botón «Marcar la salida en el selector» -----------------------------------


def test_ventana_marcar_selector_abre_con_cwd(rutas_tmp, monkeypatch, app_qt, tmp_path):
    from wzswitch.ui.ventana import Ventana

    install = tmp_path / "Equalizer APO"
    install.mkdir()
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: [_salida(apo=False)])
    monkeypatch.setattr(
        servicio,
        "obtener_info_apo",
        lambda: {
            "instalado": True,
            "install_dir": str(install),
            "config_dir": None,
            "version": "1.4.2",
        },
    )
    llamadas = []
    monkeypatch.setattr(
        instalacion,
        "abrir_selector_official",
        lambda carpeta: llamadas.append(carpeta) or True,
    )
    v = Ventana(rutas_tmp, demo=False, gestor_atajos=None)
    try:
        btn = v.findChild(QPushButton, "btnSelector")
        assert btn is not None
        assert btn.text() == "Marcar la salida en el selector"
        assert not hasattr(v, "_al_solicitar_configuracion")
        btn.click()
        assert llamadas == [str(install)]
    finally:
        v.close()


# -- arranque: reanudación de reinicio y asistente (7.3/8.3) ----------------


def _patch_consultas_arranque(monkeypatch, salidas):
    """Parchea las consultas que hacen `refrescar` y el arranque (nada real)."""
    monkeypatch.setattr(servicio, "listar_salidas", lambda rutas: salidas)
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


def test_arranque_reinicio_pendiente_activo_limpia_estado(rutas_tmp, monkeypatch, app_qt):
    from wzswitch.ui.ventana import Ventana

    _patch_consultas_arranque(monkeypatch, [_salida(apo=True)])
    servicio.marcar_reinicio_pendiente(rutas_tmp, True)
    v = Ventana(rutas_tmp, demo=False, gestor_atajos=None)
    try:
        mensajes = []
        monkeypatch.setattr(
            v,
            "mostrar_estado",
            lambda texto, tipo="info": mensajes.append((texto, tipo)),
        )
        v.comprobar_arranque()
        assert cargar_estado(rutas_tmp)["reinicio_pendiente"] is False
        assert mensajes and "quedó activo" in mensajes[0][0]
    finally:
        v.close()


def test_arranque_reinicio_pendiente_inactivo_pregunta(rutas_tmp, monkeypatch, app_qt):
    from PySide6.QtWidgets import QMessageBox

    from wzswitch.ui.ventana import Ventana

    _patch_consultas_arranque(monkeypatch, [_salida(apo=False)])
    servicio.marcar_reinicio_pendiente(rutas_tmp, True)
    preguntas = []
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *a, **k: preguntas.append(a) or QMessageBox.No),
    )
    v = Ventana(rutas_tmp, demo=False, gestor_atajos=None)
    try:
        v.comprobar_arranque()
        assert preguntas  # guía al usuario cuando falta reiniciar
        # «Más tarde» -> queda pendiente para la próxima apertura.
        assert cargar_estado(rutas_tmp)["reinicio_pendiente"] is True
    finally:
        v.close()


def test_arranque_reiniciar_ahora_programa_runonce_y_reinicia(rutas_tmp, monkeypatch, app_qt):
    from PySide6.QtWidgets import QMessageBox

    from wzswitch.ui.ventana import Ventana

    _patch_consultas_arranque(monkeypatch, [_salida(apo=False)])
    servicio.marcar_reinicio_pendiente(rutas_tmp, True)
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes)
    )
    programados = []
    reinicios = []
    monkeypatch.setattr(
        instalacion, "programar_reinicio", lambda: programados.append(True)
    )
    monkeypatch.setattr(
        instalacion, "reiniciar_sistema", lambda: reinicios.append(True) or True
    )
    v = Ventana(rutas_tmp, demo=False, gestor_atajos=None)
    try:
        v.comprobar_arranque()
        assert programados == [True]
        assert reinicios == [True]
    finally:
        v.close()


def test_arranque_abre_asistente_si_falta_primer_uso(rutas_tmp, monkeypatch, app_qt):
    from wzswitch.ui import ventana as mod_ventana
    from wzswitch.ui.ventana import Ventana

    _patch_consultas_arranque(monkeypatch, [_salida(apo=True)])
    # `primer_uso_completo` es False por defecto -> debe abrir el asistente (8.3).
    construidos = []

    class _SenalFalsa:
        def connect(self, fn):
            pass

    class _AsistenteFalso:
        configuracion_completada = _SenalFalsa()

        def __init__(self, rutas, demo=False, parent=None):
            construidos.append(self)

        def ir_a_resumen(self):
            pass

        def exec(self):
            return 0

    monkeypatch.setattr(mod_ventana, "AsistenteConfiguracion", _AsistenteFalso)
    v = Ventana(rutas_tmp, demo=False, gestor_atajos=None)
    try:
        v.comprobar_arranque()
        assert construidos  # asistente modal de primer uso
    finally:
        v.close()