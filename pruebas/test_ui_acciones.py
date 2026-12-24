"""Pruebas de las acciones del Paso 3 en la UI (offscreen).

Cubren importar (diálogo con propuesta de preamp y modelo; cancelar no
escribe), editar con el bloc de notas, eliminar importados con confirmación y
papelera (los incluidos se rechazan), deshacer, arrastrar y soltar `.txt`,
menú contextual, el aviso unificado de modificación externa de `config.txt`
en todas las acciones que lo escriben (tarjeta, interruptor, atajos, aplicar
al importar, eliminar activo, deshacer) y los estados de los botones según
perfil incluido/importado/activo (PROMPTS 03 §3, ESPECIFICACION 6 y 10).

No se toca hardware: salidas y APO simulados, `gestor_atajos=None` y los
diálogos modales reemplazados por helpers parcheados; los tres diálogos de
decisión se prueban además ejecutando su QMessageBox real (offscreen) con un
clic programado.
"""

import os
from pathlib import Path

import pytest

from PySide6.QtCore import QPoint, QMimeData, Qt, QUrl, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
)

from wzswitch import servicio
from wzswitch.modelos import Salida
from wzswitch.ui import dialogos
from wzswitch.ui import ventana as ventana_mod
from wzswitch.ui.ventana import Ventana
from wzswitch.ui.widgets import TarjetaPerfil

CONFIG_JUEGO = "Include: wzswitch\\Juego.txt\n"
CONFIG_ORIGINAL = "# config original\n"


# -- dobles de prueba -----------------------------------------------------------


class _EventoArrastre:
    """Evento mínimo de drag & drop: sólo `mimeData`, `accept` e `ignore`."""

    def __init__(self, mime):
        self._mime = mime
        self.aceptado = False
        self.ignorada = False

    def mimeData(self):
        return self._mime

    def acceptProposedAction(self):
        self.aceptado = True

    def ignore(self):
        self.ignorada = True


class _EventoContexto:
    """Evento mínimo de menú contextual (`accept` + `globalPos`)."""

    def __init__(self, pos):
        self._pos = pos
        self.aceptado = False

    def accept(self):
        self.aceptado = True

    def globalPos(self):
        return self._pos


class _Senal:
    def __init__(self):
        self._slots = []

    def connect(self, fn):
        self._slots.append(fn)

    def emit(self, *args):
        for fn in list(self._slots):
            fn(*args)


class _Accion:
    def __init__(self, texto):
        self.texto = texto
        self.triggered = _Senal()


class _Menu:
    """Reemplaza `QMenu` en la ventana: registra acciones sin abrir nada."""

    ultimos = []

    def __init__(self, parent=None):
        self.acciones = []  # `_Accion` o None (separador)
        type(self).ultimos.append(self)

    def addAction(self, texto):
        accion = _Accion(texto)
        self.acciones.append(accion)
        return accion

    def addSeparator(self):
        self.acciones.append(None)

    def exec(self, punto=None):
        return 0


class _DialogoImportarFalso:
    """Reemplaza `dialogos.DialogoImportar`: no abre UI modal."""

    resultado_exec = 1
    modelo_valor = None
    aplicar_preamp_valor = False
    ultimo = None
    construcciones = 0

    def __init__(self, parent, datos):
        self.parent = parent
        self.datos = datos
        self.modelo = type(self).modelo_valor
        self.aplicar_preamp = type(self).aplicar_preamp_valor
        type(self).ultimo = self
        type(self).construcciones += 1

    def exec(self):
        return type(self).resultado_exec


class _FileDialogFalso:
    ruta_elegida = ""

    @staticmethod
    def getOpenFileName(*args, **kwargs):
        return (_FileDialogFalso.ruta_elegida, "")


class _QProcessFalso:
    llamadas = []
    resultado_start = True

    @staticmethod
    def startDetached(programa, argumentos=None):
        _QProcessFalso.llamadas.append((programa, list(argumentos or [])))
        return _QProcessFalso.resultado_start


# -- fixtures y helpers ----------------------------------------------------------


@pytest.fixture(scope="session")
def app_qt():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _simular_apis_externas(monkeypatch):
    """Salidas y APO simulados (igual que `test_ui_humo`)."""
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
def ventana(rutas_tmp, monkeypatch, app_qt):
    """Ventana con Juego activo (incluido) y un respaldo fechado disponible."""
    _simular_apis_externas(monkeypatch)
    servicio.listar_perfiles(rutas_tmp)  # siembra los incluidos
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    v = Ventana(rutas_tmp, demo=False, gestor_atajos=None)
    yield v
    v.close()


@pytest.fixture
def ventana_fresca(rutas_tmp, monkeypatch, app_qt):
    """Ventana sin aplicar ningún perfil: sin respaldos ni perfil activo."""
    _simular_apis_externas(monkeypatch)
    servicio.listar_perfiles(rutas_tmp)
    v = Ventana(rutas_tmp, demo=False, gestor_atajos=None)
    yield v
    v.close()


def _tarjeta(ventana, archivo):
    for tarjeta in ventana.findChildren(TarjetaPerfil):
        if tarjeta.archivo == archivo:
            return tarjeta
    raise AssertionError(f"No existe la tarjeta {archivo}")


def _contenido_config(rutas_tmp) -> str:
    return Path(rutas_tmp.config_txt).read_text(encoding="utf-8")


def _linea_estado(ventana) -> str:
    return ventana.findChild(QLabel, "lineaEstado").text()


def _importar_desde_datos(rutas_tmp, datos_dir, nombre_archivo, modelo="Prueba"):
    """Importa un fixture por la fachada (sin UI) y devuelve el nombre final."""
    resultado = servicio.importar_perfil(
        rutas_tmp, datos_dir / nombre_archivo, modelo=modelo, preamp="mantener"
    )
    assert resultado.ok, resultado.mensaje
    return (resultado.datos or {}).get("archivo")


def _respaldos_fechados(rutas_tmp):
    """Contenido de los respaldos fechados (`config_<fecha>.txt`)."""
    return [
        Path(p).read_bytes()
        for p in sorted(Path(rutas_tmp.backups_dir).glob("config_2*.txt"))
    ]


def _parchear_confirmacion_externa(monkeypatch, resultado=True):
    llamadas = []

    def fake(parent, mensaje):
        llamadas.append(mensaje)
        return resultado

    monkeypatch.setattr(dialogos, "confirmar_modificacion_externa", fake)
    return llamadas


def _parchear_confirmar_eliminar(monkeypatch, resultado=True):
    llamadas = []

    def fake(parent, nombre):
        llamadas.append(nombre)
        return resultado

    monkeypatch.setattr(dialogos, "confirmar_eliminar", fake)
    return llamadas


def _parchear_preguntar_aplicar(monkeypatch, resultado=False):
    llamadas = []

    def fake(parent, nombre):
        llamadas.append(nombre)
        return resultado

    monkeypatch.setattr(dialogos, "preguntar_aplicar_ahora", fake)
    return llamadas


def _parchear_error_importacion(monkeypatch):
    llamadas = []

    def fake(parent, mensaje):
        llamadas.append(mensaje)

    monkeypatch.setattr(dialogos, "mostrar_error_importacion", fake)
    return llamadas


def _parchear_dialogo_importar(monkeypatch, **valores):
    """Reemplaza `DialogoImportar`; devuelve la clase falsa para configurarla."""
    monkeypatch.setattr(_DialogoImportarFalso, "ultimo", None)
    monkeypatch.setattr(_DialogoImportarFalso, "construcciones", 0)
    monkeypatch.setattr(dialogos, "DialogoImportar", _DialogoImportarFalso)
    for clave, valor in valores.items():
        monkeypatch.setattr(_DialogoImportarFalso, clave, valor)
    return _DialogoImportarFalso


def _forzar_cambio_externo(rutas_tmp, contenido=b"# editado por Peace\n"):
    """Simula que otro programa (Peace) modificó `config.txt` a mano."""
    Path(rutas_tmp.config_txt).write_bytes(contenido)


def _notepad() -> str:
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "notepad.exe")


def _mime_con(*archivos):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(a)) for a in archivos])
    return mime


def _ejecutar_con_clic(fn, *args, boton):
    """Ejecuta `fn(*args)` con su QMessageBox real y clica el botón `boton`.

    Un `QTimer.singleShot` hace clic cuando el cuadro ya está modal (offscreen).
    Devuelve `(resultado, cuadro, error)`; si el botón no existe, se registra
    el error y se cierra el cuadro para no colgar la prueba.
    """
    capturado = {}

    def _clic():
        cuadro = QApplication.activeModalWidget()
        capturado["cuadro"] = cuadro
        if not isinstance(cuadro, QMessageBox):
            capturado["error"] = f"widget modal inesperado: {cuadro!r}"
            return
        botones = cuadro.findChildren(QPushButton)
        elegido = next((b for b in botones if b.text() == boton), None)
        if elegido is None:
            capturado["error"] = [b.text() for b in botones]
            cuadro.reject()
            return
        elegido.click()

    QTimer.singleShot(0, _clic)
    resultado = fn(*args)
    return resultado, capturado.get("cuadro"), capturado.get("error")


def _textos_botones(cuadro):
    return sorted(b.text() for b in cuadro.findChildren(QPushButton))


# -- estados de los botones ------------------------------------------------------


def test_botones_con_incluido_activo(ventana):
    # Fixture: Juego (incluido) activo y un respaldo creado al aplicar.
    assert ventana.findChild(QPushButton, "btnImportar").isEnabled()
    assert ventana.findChild(QPushButton, "btnEditar").isEnabled()
    btn_eliminar = ventana.findChild(QPushButton, "btnEliminar")
    assert not btn_eliminar.isEnabled()
    assert btn_eliminar.toolTip() == "Los perfiles incluidos no se eliminan"
    assert ventana.findChild(QPushButton, "btnDeshacer").isEnabled()


def test_botones_con_importado_activo(ventana, rutas_tmp, datos_dir):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    servicio.aplicar_perfil(rutas_tmp, archivo)
    ventana.refrescar()
    btn_eliminar = ventana.findChild(QPushButton, "btnEliminar")
    assert btn_eliminar.isEnabled()
    assert btn_eliminar.toolTip() == "Eliminar «autoeq_valido»"
    assert ventana.findChild(QPushButton, "btnEditar").isEnabled()


def test_botones_sin_perfil_activo(ventana_fresca):
    btn_editar = ventana_fresca.findChild(QPushButton, "btnEditar")
    btn_eliminar = ventana_fresca.findChild(QPushButton, "btnEliminar")
    btn_deshacer = ventana_fresca.findChild(QPushButton, "btnDeshacer")
    assert not btn_editar.isEnabled()
    assert btn_editar.toolTip() == "Elegí un perfil para editarlo"
    assert not btn_eliminar.isEnabled()
    assert btn_eliminar.toolTip() == "Elegí un perfil para eliminarlo"
    assert not btn_deshacer.isEnabled()
    assert btn_deshacer.toolTip() == "No hay nada para deshacer"
    assert ventana_fresca.findChild(QPushButton, "btnImportar").isEnabled()


def test_botones_activo_borrado_por_fuera(ventana, rutas_tmp, datos_dir):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    servicio.aplicar_perfil(rutas_tmp, archivo)
    ventana.refrescar()
    Path(rutas_tmp.perfiles_dir, archivo).unlink()  # borrado externo
    ventana.refrescar()
    assert not ventana.findChild(QPushButton, "btnEditar").isEnabled()
    assert not ventana.findChild(QPushButton, "btnEliminar").isEnabled()


def test_boton_importar_sin_perfiles_dir_indica_configurar(ventana):
    ventana._rutas.perfiles_dir = None
    ventana.refrescar()
    btn = ventana.findChild(QPushButton, "btnImportar")
    assert not btn.isEnabled()
    assert btn.toolTip() == "Falta configurar el EQ"


# -- importar ---------------------------------------------------------------------


def test_importar_aceptado_no_aplica(ventana, rutas_tmp, datos_dir, monkeypatch):
    _parchear_dialogo_importar(
        monkeypatch,
        resultado_exec=1,
        modelo_valor="Sennheiser HD 560S",
        aplicar_preamp_valor=False,
    )
    preguntas = _parchear_preguntar_aplicar(monkeypatch, resultado=False)

    ventana._importar_desde(str(datos_dir / "autoeq_valido.txt"))

    # El archivo quedó copiado y apareció la tarjeta nueva.
    assert Path(rutas_tmp.perfiles_dir, "autoeq_valido.txt").exists()
    assert len(ventana.findChildren(TarjetaPerfil)) == 7
    contenido = Path(rutas_tmp.perfiles_dir, "autoeq_valido.txt").read_text(
        encoding="utf-8"
    )
    assert "Filter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41" in contenido
    # El diálogo recibió los datos de la previsualización (propuesta de preamp).
    datos = _DialogoImportarFalso.ultimo.datos
    assert datos["nombre_original"] == "autoeq_valido"
    assert datos["filtros_validos"] == 1
    assert datos["propuesta"] == -6.0
    # «No ahora»: config.txt no cambia.
    assert preguntas == ["autoeq_valido"]
    assert _contenido_config(rutas_tmp) == CONFIG_JUEGO
    assert _linea_estado(ventana) == "Perfil «autoeq_valido» importado."


def test_importar_cancelado_no_escribe(ventana, rutas_tmp, datos_dir, monkeypatch):
    _parchear_dialogo_importar(monkeypatch, resultado_exec=0)  # Cancelar
    preguntas = _parchear_preguntar_aplicar(monkeypatch)
    errores = _parchear_error_importacion(monkeypatch)

    ventana._importar_desde(str(datos_dir / "autoeq_valido.txt"))

    assert _DialogoImportarFalso.construcciones == 1
    assert not Path(rutas_tmp.perfiles_dir, "autoeq_valido.txt").exists()
    assert len(ventana.findChildren(TarjetaPerfil)) == 6
    assert preguntas == []
    assert errores == []
    assert _contenido_config(rutas_tmp) == CONFIG_JUEGO


def test_importar_invalido_muestra_error(ventana, rutas_tmp, datos_dir, monkeypatch):
    _parchear_dialogo_importar(monkeypatch)
    errores = _parchear_error_importacion(monkeypatch)

    ventana._importar_desde(str(datos_dir / "invalido_directiva.txt"))

    assert len(errores) == 1
    assert "No parece un perfil de Equalizer APO o AutoEq" in errores[0]
    assert "MiDirectiva" in errores[0]
    assert _DialogoImportarFalso.construcciones == 0  # ni siquiera se abrió
    assert not Path(rutas_tmp.perfiles_dir, "invalido_directiva.txt").exists()
    assert _contenido_config(rutas_tmp) == CONFIG_JUEGO


def test_importar_con_aplicar_ahora(ventana, rutas_tmp, datos_dir, monkeypatch):
    _parchear_dialogo_importar(monkeypatch, resultado_exec=1, aplicar_preamp_valor=False)
    _parchear_preguntar_aplicar(monkeypatch, resultado=True)  # Aplicar

    ventana._importar_desde(str(datos_dir / "autoeq_valido.txt"))

    assert _contenido_config(rutas_tmp) == "Include: wzswitch\\autoeq_valido.txt\n"
    # Aplicar tras importar también informa el éxito (sin salida conocida).
    assert _linea_estado(ventana) == "Perfil «autoeq_valido» aplicado."


def test_importar_preamp_aceptado(ventana, rutas_tmp, datos_dir, monkeypatch):
    _parchear_dialogo_importar(
        monkeypatch, resultado_exec=1, aplicar_preamp_valor=True
    )
    _parchear_preguntar_aplicar(monkeypatch, resultado=False)

    ventana._importar_desde(str(datos_dir / "con_preamp_insuficiente.txt"))

    # El fixture traía -2.0 dB (insuficiente); al aceptar queda el recomendado.
    assert _DialogoImportarFalso.ultimo.datos["propuesta"] == -6.0
    assert _DialogoImportarFalso.ultimo.datos["preamp_actual"] == -2.0
    lineas = Path(
        rutas_tmp.perfiles_dir, "con_preamp_insuficiente.txt"
    ).read_text(encoding="utf-8").splitlines()
    preamps = [linea for linea in lineas if linea.startswith("Preamp:")]
    assert preamps == ["Preamp: -6.0 dB"]


def test_importar_preamp_mantenido(ventana, rutas_tmp, datos_dir, monkeypatch):
    _parchear_dialogo_importar(
        monkeypatch, resultado_exec=1, aplicar_preamp_valor=False
    )
    _parchear_preguntar_aplicar(monkeypatch, resultado=False)

    ventana._importar_desde(str(datos_dir / "con_preamp_insuficiente.txt"))

    lineas = Path(
        rutas_tmp.perfiles_dir, "con_preamp_insuficiente.txt"
    ).read_text(encoding="utf-8").splitlines()
    preamps = [linea for linea in lineas if linea.startswith("Preamp:")]
    assert preamps == ["Preamp: -2.0 dB"]  # se conserva el original


def test_boton_importar_abre_archivo_elegido(ventana, rutas_tmp, datos_dir, monkeypatch):
    monkeypatch.setattr(ventana_mod, "QFileDialog", _FileDialogFalso)
    monkeypatch.setattr(
        _FileDialogFalso, "ruta_elegida", str(datos_dir / "sin_preamp.txt")
    )
    _parchear_dialogo_importar(monkeypatch, resultado_exec=1)
    _parchear_preguntar_aplicar(monkeypatch, resultado=False)

    QTest.mouseClick(ventana.findChild(QPushButton, "btnImportar"), Qt.LeftButton)

    assert Path(rutas_tmp.perfiles_dir, "sin_preamp.txt").exists()
    assert len(ventana.findChildren(TarjetaPerfil)) == 7


def test_importar_aplicar_con_aviso_externo(ventana, rutas_tmp, datos_dir, monkeypatch):
    externo = b"# editado por Peace\n"
    _parchear_dialogo_importar(monkeypatch, resultado_exec=1, aplicar_preamp_valor=False)
    _parchear_preguntar_aplicar(monkeypatch, resultado=True)
    _forzar_cambio_externo(rutas_tmp, externo)
    llamadas = _parchear_confirmacion_externa(monkeypatch, resultado=True)

    ventana._importar_desde(str(datos_dir / "autoeq_valido.txt"))

    assert len(llamadas) == 1
    assert "config.txt" in llamadas[0]
    assert _contenido_config(rutas_tmp) == "Include: wzswitch\\autoeq_valido.txt\n"
    # Se guardó una copia de la versión externa antes de reemplazar.
    assert externo in _respaldos_fechados(rutas_tmp)


def test_importar_aplicar_cancela_aviso_externo(ventana, rutas_tmp, datos_dir, monkeypatch):
    externo = b"# editado por Peace\n"
    _parchear_dialogo_importar(monkeypatch, resultado_exec=1, aplicar_preamp_valor=False)
    _parchear_preguntar_aplicar(monkeypatch, resultado=True)
    _forzar_cambio_externo(rutas_tmp, externo)
    _parchear_confirmacion_externa(monkeypatch, resultado=False)

    ventana._importar_desde(str(datos_dir / "autoeq_valido.txt"))

    # Cancelar sólo detiene la aplicación: el perfil sí quedó importado.
    assert Path(rutas_tmp.perfiles_dir, "autoeq_valido.txt").exists()
    assert Path(rutas_tmp.config_txt).read_bytes() == externo


def test_verificar_instalacion_muestra_diagnostico(ventana, monkeypatch):
    diagnostico = {
        "ok": True,
        "problemas": 0,
        "avisos": 0,
        "chequeos": [
            {
                "id": "apo",
                "titulo": "Equalizer APO instalado",
                "estado": "ok",
                "detalle": "Instalado.",
            }
        ],
    }
    monkeypatch.setattr(servicio, "diagnostico", lambda rutas: diagnostico)
    mostrados = []
    monkeypatch.setattr(
        dialogos, "mostrar_diagnostico", lambda parent, d: mostrados.append(d)
    )
    boton = ventana.findChild(QPushButton, "btnVerificarInstalacion")
    assert boton is not None
    boton.click()
    assert mostrados == [diagnostico]
    assert "todo en orden" in ventana._linea_estado.text().lower()


def test_verificar_instalacion_con_problemas(ventana, monkeypatch):
    diagnostico = {"ok": False, "problemas": 2, "avisos": 1, "chequeos": []}
    monkeypatch.setattr(servicio, "diagnostico", lambda rutas: diagnostico)
    monkeypatch.setattr(dialogos, "mostrar_diagnostico", lambda parent, d: None)
    ventana.findChild(QPushButton, "btnVerificarInstalacion").click()
    texto = ventana._linea_estado.text()
    assert "2 problema(s)" in texto
    assert "1 aviso(s)" in texto


# -- diálogo de importación (widget real, offscreen) ------------------------------


def test_dialogo_importar_propuesta_y_modelo(app_qt, rutas_tmp, datos_dir):
    resultado = servicio.previsualizar_importacion(
        rutas_tmp, datos_dir / "con_preamp_insuficiente.txt"
    )
    assert resultado.ok
    d = dialogos.DialogoImportar(None, resultado.datos)
    try:
        assert d.windowTitle() == "Importar perfil"
        # El modelo se precarga con el nombre del archivo, editable y borrable.
        assert d._campo_modelo.text() == "con_preamp_insuficiente"
        assert not d._campo_modelo.isReadOnly()
        textos = [etiqueta.text() for etiqueta in d.findChildren(QLabel)]
        assert "con_preamp_insuficiente" in textos  # nombre del archivo original
        assert any("1 filtros válidos" in t for t in textos)
        assert any("Ahora tiene -2.0 dB, que no alcanza." in t for t in textos)
        # Hay propuesta: radiobotón recomendado marcado por defecto.
        assert d._radio_recomendado is not None
        assert d._radio_recomendado.isChecked()
        assert (
            d._radio_recomendado.text()
            == "Aplicar el ajuste recomendado (Preamp: -6.0 dB)"
        )
        d._campo_modelo.setText("  Sennheiser HD 560S  ")
        d._aceptar()
        assert d.modelo == "Sennheiser HD 560S"
        assert d.aplicar_preamp is True
    finally:
        d.deleteLater()


def test_dialogo_importar_mantener_volumen(app_qt, rutas_tmp, datos_dir):
    resultado = servicio.previsualizar_importacion(
        rutas_tmp, datos_dir / "autoeq_valido.txt"
    )
    d = dialogos.DialogoImportar(None, resultado.datos)
    try:
        mantener = next(
            r
            for r in d.findChildren(QRadioButton)
            if r is not d._radio_recomendado
        )
        mantener.setChecked(True)
        assert d._campo_modelo.text() == "autoeq_valido"  # precargado
        d._campo_modelo.setText("")  # borrable
        d._aceptar()
        assert d.aplicar_preamp is False
        assert d.modelo is None  # campo vacío → None
    finally:
        d.deleteLater()


def test_dialogo_importar_avisa_device(app_qt):
    d = dialogos.DialogoImportar(
        None,
        {
            "nombre_original": "con_device",
            "filtros_validos": 1,
            "propuesta": None,
            "preamp_actual": None,
            "advertencias": [
                "Se quitó la línea «Device:» (la línea 1) al importar: un perfil "
                "no debe apuntar a la salida de otra PC."
            ],
        },
    )
    try:
        textos = [etiqueta.text() for etiqueta in d.findChildren(QLabel)]
        assert any("Device:" in t for t in textos)
    finally:
        d.deleteLater()


def test_dialogo_importar_sin_propuesta(app_qt):
    d = dialogos.DialogoImportar(
        None,
        {
            "nombre_original": "plano_de_test",
            "filtros_validos": 1,
            "propuesta": None,
            "preamp_actual": None,
            "lineas_invalidas": 0,
            "advertencias": [],
        },
    )
    try:
        assert d._radio_recomendado is None
        textos = [etiqueta.text() for etiqueta in d.findChildren(QLabel)]
        assert any("no necesita ajuste de volumen" in t for t in textos)
        assert d._campo_modelo.text() == "plano_de_test"  # precargado
        d._campo_modelo.setText("")  # borrable → vacío
        d._aceptar()
        assert d.aplicar_preamp is False
        assert d.modelo is None
    finally:
        d.deleteLater()

    d2 = dialogos.DialogoImportar(
        None,
        {
            "nombre_original": "ya_bien",
            "filtros_validos": 1,
            "propuesta": None,
            "preamp_actual": -6.0,
        },
    )
    try:
        textos = [etiqueta.text() for etiqueta in d2.findChildren(QLabel)]
        assert any("ya está bien" in t for t in textos)
    finally:
        d2.deleteLater()


# -- diálogos de decisión reales (offscreen, con clic programado) ---------------------


def test_dialogo_modificacion_externa_aceptar(app_qt):
    resultado, cuadro, error = _ejecutar_con_clic(
        dialogos.confirmar_modificacion_externa,
        None,
        "Otro programa modificó config.txt.",
        boton="Guardar copia y continuar",
    )
    assert error is None
    assert resultado is True
    assert cuadro.windowTitle() == "Otro programa cambió config.txt"
    assert cuadro.text() == "Otro programa modificó config.txt."
    assert _textos_botones(cuadro) == ["Cancelar", "Guardar copia y continuar"]
    assert cuadro.defaultButton().text() == "Guardar copia y continuar"


def test_dialogo_modificacion_externa_cancelar(app_qt):
    resultado, cuadro, error = _ejecutar_con_clic(
        dialogos.confirmar_modificacion_externa,
        None,
        "Otro programa modificó config.txt.",
        boton="Cancelar",
    )
    assert error is None
    assert resultado is False
    assert cuadro.defaultButton().text() == "Guardar copia y continuar"


def test_dialogo_confirmar_eliminar_eliminar(app_qt):
    resultado, cuadro, error = _ejecutar_con_clic(
        dialogos.confirmar_eliminar, None, "autoeq_valido", boton="Eliminar"
    )
    assert error is None
    assert resultado is True
    assert cuadro.windowTitle() == "Eliminar perfil"
    assert cuadro.text() == (
        "¿Eliminar el perfil «autoeq_valido»? Dejará de estar en la lista. "
        "Si lo estabas usando, se activa Plano. El archivo se guarda en la "
        "papelera de WZ Switch."
    )
    assert _textos_botones(cuadro) == ["Cancelar", "Eliminar"]
    # Cancelar es el botón por defecto para evitar borrar por accidente.
    assert cuadro.defaultButton().text() == "Cancelar"


def test_dialogo_confirmar_eliminar_cancelar(app_qt):
    resultado, cuadro, error = _ejecutar_con_clic(
        dialogos.confirmar_eliminar, None, "autoeq_valido", boton="Cancelar"
    )
    assert error is None
    assert resultado is False
    assert cuadro.defaultButton().text() == "Cancelar"


def test_dialogo_preguntar_aplicar_ahora_aplicar(app_qt):
    resultado, cuadro, error = _ejecutar_con_clic(
        dialogos.preguntar_aplicar_ahora, None, "autoeq_valido", boton="Aplicar"
    )
    assert error is None
    assert resultado is True
    assert cuadro.windowTitle() == "Perfil importado"
    assert cuadro.text() == "¿Aplicar «autoeq_valido» ahora?"
    assert _textos_botones(cuadro) == ["Aplicar", "No ahora"]
    assert cuadro.defaultButton().text() == "Aplicar"


def test_dialogo_preguntar_aplicar_ahora_no_ahora(app_qt):
    resultado, cuadro, error = _ejecutar_con_clic(
        dialogos.preguntar_aplicar_ahora, None, "autoeq_valido", boton="No ahora"
    )
    assert error is None
    assert resultado is False
    assert cuadro.defaultButton().text() == "Aplicar"


# -- editar -------------------------------------------------------------------------


def test_editar_abre_bloc_de_notas(ventana, rutas_tmp, datos_dir, monkeypatch):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    ventana.refrescar()
    monkeypatch.setattr(_QProcessFalso, "llamadas", [])
    monkeypatch.setattr(_QProcessFalso, "resultado_start", True)
    monkeypatch.setattr(ventana_mod, "QProcess", _QProcessFalso)

    ventana._accion_editar(archivo)

    assert _QProcessFalso.llamadas == [
        (_notepad(), [str(Path(rutas_tmp.perfiles_dir) / archivo)])
    ]
    assert (
        _linea_estado(ventana)
        == "Se abrió «autoeq_valido» en el Bloc de notas. "
        "Guardá y APO lo aplica solo."
    )


def test_editar_fallback_startfile(ventana, rutas_tmp, datos_dir, monkeypatch):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    ventana.refrescar()
    monkeypatch.setattr(_QProcessFalso, "llamadas", [])
    monkeypatch.setattr(_QProcessFalso, "resultado_start", False)
    monkeypatch.setattr(ventana_mod, "QProcess", _QProcessFalso)
    usados = []
    monkeypatch.setattr(os, "startfile", lambda ruta: usados.append(ruta))

    ventana._accion_editar(archivo)

    assert usados == [str(Path(rutas_tmp.perfiles_dir) / archivo)]
    assert (
        _linea_estado(ventana)
        == "Se abrió «autoeq_valido» en el Bloc de notas. "
        "Guardá y APO lo aplica solo."
    )


def test_editar_falla_ambos(ventana, rutas_tmp, datos_dir, monkeypatch):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    ventana.refrescar()
    monkeypatch.setattr(_QProcessFalso, "llamadas", [])
    monkeypatch.setattr(_QProcessFalso, "resultado_start", False)
    monkeypatch.setattr(ventana_mod, "QProcess", _QProcessFalso)

    def _sin_startfile(ruta):
        raise OSError("sin programa predeterminado")

    monkeypatch.setattr(os, "startfile", _sin_startfile)

    ventana._accion_editar(archivo)

    assert len(_QProcessFalso.llamadas) == 1  # intentó startDetached primero
    assert _linea_estado(ventana) == "No se pudo abrir el editor."


def test_editar_archivo_inexistente(ventana, monkeypatch):
    monkeypatch.setattr(_QProcessFalso, "llamadas", [])
    monkeypatch.setattr(ventana_mod, "QProcess", _QProcessFalso)

    ventana._accion_editar("no_existe.txt")

    assert _QProcessFalso.llamadas == []
    assert _linea_estado(ventana) == "No se encontró el archivo del perfil."


def test_boton_editar_abre_activo(ventana, rutas_tmp, datos_dir, monkeypatch):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    servicio.aplicar_perfil(rutas_tmp, archivo)
    ventana.refrescar()
    monkeypatch.setattr(_QProcessFalso, "llamadas", [])
    monkeypatch.setattr(_QProcessFalso, "resultado_start", True)
    monkeypatch.setattr(ventana_mod, "QProcess", _QProcessFalso)

    QTest.mouseClick(ventana.findChild(QPushButton, "btnEditar"), Qt.LeftButton)

    assert _QProcessFalso.llamadas == [
        (_notepad(), [str(Path(rutas_tmp.perfiles_dir) / archivo)])
    ]


# -- eliminar --------------------------------------------------------------------------


def test_eliminar_importado_activo_con_confirmacion(
    ventana, rutas_tmp, datos_dir, monkeypatch
):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    servicio.aplicar_perfil(rutas_tmp, archivo)
    ventana.refrescar()

    llamadas = _parchear_confirmar_eliminar(monkeypatch, resultado=True)
    ventana._accion_eliminar()

    assert llamadas == ["autoeq_valido"]
    assert not Path(rutas_tmp.perfiles_dir, archivo).exists()
    assert len(list(Path(rutas_tmp.papelera_dir).glob(f"*_{archivo}"))) == 1
    assert _contenido_config(rutas_tmp) == "Include: wzswitch\\Plano.txt\n"
    assert (
        _linea_estado(ventana)
        == "Perfil «autoeq_valido» eliminado. Se activó Plano."
    )
    assert not ventana.findChild(QPushButton, "btnEliminar").isEnabled()
    assert len(ventana.findChildren(TarjetaPerfil)) == 6


def test_eliminar_cancelar_no_cambia_nada(ventana, rutas_tmp, datos_dir, monkeypatch):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    servicio.aplicar_perfil(rutas_tmp, archivo)
    ventana.refrescar()

    _parchear_confirmar_eliminar(monkeypatch, resultado=False)
    ventana._accion_eliminar()

    assert Path(rutas_tmp.perfiles_dir, archivo).exists()
    assert _contenido_config(rutas_tmp) == f"Include: wzswitch\\{archivo}\n"
    assert not list(Path(rutas_tmp.papelera_dir).glob(f"*_{archivo}"))


def test_eliminar_importado_no_activo(ventana, rutas_tmp, datos_dir, monkeypatch):
    importado = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    ventana.refrescar()  # sin esto, _origenes no conoce el perfil nuevo
    # Juego sigue activo; el importado no se aplica.
    _parchear_confirmar_eliminar(monkeypatch, resultado=True)

    ventana._accion_eliminar(importado)

    assert not Path(rutas_tmp.perfiles_dir, importado).exists()
    assert _contenido_config(rutas_tmp) == CONFIG_JUEGO  # no se tocó
    assert _linea_estado(ventana) == "Perfil «autoeq_valido» eliminado."


def test_eliminar_incluido_rechazado(ventana, rutas_tmp, monkeypatch):
    llamadas = _parchear_confirmar_eliminar(monkeypatch, resultado=True)

    ventana._accion_eliminar("Juego.txt")

    assert llamadas == []  # ni siquiera pregunta
    assert _linea_estado(ventana) == "Los perfiles incluidos no se eliminan."
    assert Path(rutas_tmp.perfiles_dir, "Juego.txt").exists()
    assert _contenido_config(rutas_tmp) == CONFIG_JUEGO


def test_boton_eliminar_elimina_activo(ventana, rutas_tmp, datos_dir, monkeypatch):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    servicio.aplicar_perfil(rutas_tmp, archivo)
    ventana.refrescar()
    _parchear_confirmar_eliminar(monkeypatch, resultado=True)

    QTest.mouseClick(ventana.findChild(QPushButton, "btnEliminar"), Qt.LeftButton)

    assert not Path(rutas_tmp.perfiles_dir, archivo).exists()
    assert len(list(Path(rutas_tmp.papelera_dir).glob(f"*_{archivo}"))) == 1


# -- deshacer ----------------------------------------------------------------------------


def test_deshacer_desde_ui(ventana, rutas_tmp):
    # Fixture: config = Juego (respaldo 1 = original). Aplicar Musica crea el
    # respaldo 2 (= Juego); el más reciente es el que se restaura primero.
    servicio.aplicar_perfil(rutas_tmp, "Musica.txt")
    ventana.refrescar()
    assert ventana.findChild(QPushButton, "btnDeshacer").isEnabled()

    ventana._accion_deshacer()
    assert _contenido_config(rutas_tmp) == CONFIG_JUEGO
    # El respaldo restaurado apuntaba a Juego: se informa el perfil.
    assert _linea_estado(ventana) == "Se restauró «Juego»"
    assert list(Path(rutas_tmp.usados_dir).glob("config_2*.txt"))  # movido a usados
    # Queda el respaldo 1, así que el botón sigue habilitado.
    assert ventana.findChild(QPushButton, "btnDeshacer").isEnabled()

    ventana._accion_deshacer()
    assert _contenido_config(rutas_tmp) == CONFIG_ORIGINAL
    # Sin Include restaurable: perfil_activo queda None.
    assert _linea_estado(ventana) == "Se restauró la configuración anterior."
    btn = ventana.findChild(QPushButton, "btnDeshacer")
    assert not btn.isEnabled()
    assert btn.toolTip() == "No hay nada para deshacer"


def test_aviso_externo_deshacer(ventana, rutas_tmp, monkeypatch):
    # Fixture: config = Juego, con el respaldo fechado "# config original".
    _forzar_cambio_externo(rutas_tmp)
    llamadas = _parchear_confirmacion_externa(monkeypatch, resultado=True)

    ventana._accion_deshacer()

    assert len(llamadas) == 1
    assert "config.txt" in llamadas[0]
    assert _contenido_config(rutas_tmp) == CONFIG_ORIGINAL
    assert _linea_estado(ventana) == "Se restauró la configuración anterior."


def test_deshacer_sin_respaldos_muestra_mensaje_del_servicio(ventana_fresca):
    # Sin respaldos el servicio devuelve `deshizo=False` con su propio mensaje;
    # la UI lo muestra tal cual.
    ventana_fresca._accion_deshacer()
    assert _linea_estado(ventana_fresca) == "No hay cambios para deshacer."


# -- arrastrar y soltar ---------------------------------------------------------------------


def test_drag_enter_acepta_solo_txt(ventana, tmp_path):
    txt = tmp_path / "perfil.txt"
    txt.write_text("Filter 1: ON PK Fc 100 Hz Gain 1 dB Q 1.41\n", encoding="utf-8")
    pdf = tmp_path / "notas.pdf"
    pdf.write_bytes(b"%PDF")

    evento = _EventoArrastre(_mime_con(txt))
    ventana.dragEnterEvent(evento)
    assert evento.aceptado and not evento.ignorada

    evento = _EventoArrastre(_mime_con(pdf))
    ventana.dragEnterEvent(evento)
    assert evento.ignorada and not evento.aceptado

    evento = _EventoArrastre(QMimeData())  # sin URLs
    ventana.dragEnterEvent(evento)
    assert evento.ignorada


def test_drop_un_txt_importa(ventana, rutas_tmp, datos_dir, monkeypatch):
    _parchear_dialogo_importar(monkeypatch, resultado_exec=1)
    _parchear_preguntar_aplicar(monkeypatch, resultado=False)

    evento = _EventoArrastre(_mime_con(datos_dir / "autoeq_valido.txt"))
    ventana.dropEvent(evento)

    assert evento.aceptado and not evento.ignorada
    assert Path(rutas_tmp.perfiles_dir, "autoeq_valido.txt").exists()
    assert len(ventana.findChildren(TarjetaPerfil)) == 7


def test_drop_varios_txt_importa_el_primero(ventana, rutas_tmp, datos_dir, monkeypatch):
    _parchear_dialogo_importar(monkeypatch, resultado_exec=1)
    _parchear_preguntar_aplicar(monkeypatch, resultado=False)

    evento = _EventoArrastre(
        _mime_con(datos_dir / "autoeq_valido.txt", datos_dir / "sin_preamp.txt")
    )
    ventana.dropEvent(evento)

    assert evento.aceptado and not evento.ignorada
    assert _DialogoImportarFalso.construcciones == 1  # un solo diálogo
    assert Path(rutas_tmp.perfiles_dir, "autoeq_valido.txt").exists()
    assert not Path(rutas_tmp.perfiles_dir, "sin_preamp.txt").exists()
    assert len(ventana.findChildren(TarjetaPerfil)) == 7


def test_drop_sin_txt_muestra_mensaje(ventana, monkeypatch):
    monkeypatch.setattr(Ventana, "_importar_desde", lambda self, ruta: None)

    evento = _EventoArrastre(_mime_con())  # sin URLs
    ventana.dropEvent(evento)

    assert evento.ignorada and not evento.aceptado
    assert (
        _linea_estado(ventana)
        == "Soltá un archivo .txt de Equalizer APO o AutoEq"
    )


# -- menú contextual -------------------------------------------------------------------------


def test_menu_contextual_incluido_no_ofrece_eliminar(ventana, monkeypatch):
    monkeypatch.setattr(_Menu, "ultimos", [])
    monkeypatch.setattr(ventana_mod, "QMenu", _Menu)

    ventana._al_menu_contextual("Musica.txt", QPoint(10, 20))

    assert len(_Menu.ultimos) == 1
    textos = [a.texto for a in _Menu.ultimos[0].acciones if a is not None]
    assert textos == ["Editar"]


def test_menu_contextual_importado_ofrece_eliminar(
    ventana, rutas_tmp, datos_dir, monkeypatch
):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    ventana.refrescar()
    monkeypatch.setattr(_Menu, "ultimos", [])
    monkeypatch.setattr(ventana_mod, "QMenu", _Menu)

    ventana._al_menu_contextual(archivo, QPoint(10, 20))

    menu = _Menu.ultimos[-1]
    assert menu.acciones[0].texto == "Editar"
    assert menu.acciones[1] is None  # separador
    assert menu.acciones[2].texto == "Eliminar"

    # «Eliminar» actúa sobre la tarjeta concreta y pasa por su confirmación.
    llamadas = _parchear_confirmar_eliminar(monkeypatch, resultado=False)
    menu.acciones[2].triggered.emit()
    assert llamadas == ["autoeq_valido"]
    assert Path(rutas_tmp.perfiles_dir, archivo).exists()  # cancelar no borra


def test_menu_contextual_editar_abre_editor(
    ventana, rutas_tmp, datos_dir, monkeypatch
):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    ventana.refrescar()
    monkeypatch.setattr(_Menu, "ultimos", [])
    monkeypatch.setattr(ventana_mod, "QMenu", _Menu)
    monkeypatch.setattr(_QProcessFalso, "llamadas", [])
    monkeypatch.setattr(_QProcessFalso, "resultado_start", True)
    monkeypatch.setattr(ventana_mod, "QProcess", _QProcessFalso)

    ventana._al_menu_contextual(archivo, QPoint(10, 20))
    _Menu.ultimos[-1].acciones[0].triggered.emit()

    assert _QProcessFalso.llamadas == [
        (_notepad(), [str(Path(rutas_tmp.perfiles_dir) / archivo)])
    ]


def test_tarjeta_emite_menu_contextual(ventana, monkeypatch):
    # Sin este parche, la propia conexión de la ventana abriría un QMenu real
    # (nunca se cerraría en offscreen y la prueba se colgaría).
    monkeypatch.setattr(_Menu, "ultimos", [])
    monkeypatch.setattr(ventana_mod, "QMenu", _Menu)
    tarjeta = _tarjeta(ventana, "Musica.txt")
    recibidos = []
    tarjeta.menu_contextual.connect(
        lambda archivo, punto: recibidos.append((archivo, punto))
    )

    evento = _EventoContexto(QPoint(7, 9))
    tarjeta.contextMenuEvent(evento)

    assert evento.aceptado
    assert recibidos == [("Musica.txt", QPoint(7, 9))]


# -- aviso de modificación externa en todas las escrituras de config.txt ------------------


def test_aviso_externo_clic_tarjeta_aceptado(ventana, rutas_tmp, monkeypatch):
    externo = b"# editado por Peace\nInclude: wzswitch\\Musica.txt\n"
    _forzar_cambio_externo(rutas_tmp, externo)
    llamadas = _parchear_confirmacion_externa(monkeypatch, resultado=True)

    ventana._al_clic_tarjeta("Musica.txt")

    assert len(llamadas) == 1
    assert "config.txt" in llamadas[0]
    assert _contenido_config(rutas_tmp) == "Include: wzswitch\\Musica.txt\n"
    # Se guardó una copia de la versión externa antes de reemplazar.
    assert externo in _respaldos_fechados(rutas_tmp)
    assert _linea_estado(ventana) == "Perfil «Música» aplicado."


def test_aviso_externo_clic_tarjeta_cancelado(ventana, rutas_tmp, monkeypatch):
    externo = b"# editado por Peace\n"
    _forzar_cambio_externo(rutas_tmp, externo)
    llamadas = _parchear_confirmacion_externa(monkeypatch, resultado=False)

    ventana._al_clic_tarjeta("Musica.txt")

    assert len(llamadas) == 1
    assert Path(rutas_tmp.config_txt).read_bytes() == externo  # no se escribió


def test_aviso_externo_interruptor_aceptado(ventana, rutas_tmp, monkeypatch):
    _forzar_cambio_externo(rutas_tmp)
    llamadas = _parchear_confirmacion_externa(monkeypatch, resultado=True)

    ventana._switch.setChecked(False)  # apagar el EQ

    assert len(llamadas) == 1
    assert "config.txt" in llamadas[0]
    assert _contenido_config(rutas_tmp) == "Include: wzswitch\\Plano.txt\n"
    assert not ventana._switch.isChecked()
    assert _linea_estado(ventana) == "EQ apagado · Perfil «Plano»."


def test_aviso_externo_interruptor_cancelado(ventana, rutas_tmp, monkeypatch):
    externo = b"# editado por Peace\n"
    _forzar_cambio_externo(rutas_tmp, externo)
    _parchear_confirmacion_externa(monkeypatch, resultado=False)

    ventana._switch.setChecked(False)

    # El switch vuelve a su estado real (EQ encendido) y no se escribió nada.
    assert ventana._switch.isChecked()
    assert Path(rutas_tmp.config_txt).read_bytes() == externo


def test_aviso_externo_atajo_siguiente(ventana, rutas_tmp, monkeypatch):
    _forzar_cambio_externo(rutas_tmp)
    llamadas = _parchear_confirmacion_externa(monkeypatch, resultado=True)
    nombres = [p["archivo"] for p in servicio.listar_perfiles(rutas_tmp)]
    indice = nombres.index("Juego.txt")
    siguiente = nombres[(indice + 1) % len(nombres)]

    ventana._atajo_siguiente()

    assert len(llamadas) == 1
    assert "config.txt" in llamadas[0]
    assert _contenido_config(rutas_tmp) == f"Include: wzswitch\\{siguiente}\n"


def test_aviso_externo_atajo_alternar(ventana, rutas_tmp, monkeypatch):
    _forzar_cambio_externo(rutas_tmp)
    llamadas = _parchear_confirmacion_externa(monkeypatch, resultado=True)

    ventana._atajo_alternar()  # EQ encendido → apagar

    assert len(llamadas) == 1
    assert "config.txt" in llamadas[0]
    assert _contenido_config(rutas_tmp) == "Include: wzswitch\\Plano.txt\n"


def test_aviso_externo_eliminar_activo(ventana, rutas_tmp, datos_dir, monkeypatch):
    archivo = _importar_desde_datos(rutas_tmp, datos_dir, "autoeq_valido.txt")
    servicio.aplicar_perfil(rutas_tmp, archivo)
    ventana.refrescar()
    _forzar_cambio_externo(rutas_tmp)
    _parchear_confirmar_eliminar(monkeypatch, resultado=True)
    llamadas = _parchear_confirmacion_externa(monkeypatch, resultado=True)

    ventana._accion_eliminar()

    assert len(llamadas) == 1
    assert "config.txt" in llamadas[0]
    assert _contenido_config(rutas_tmp) == "Include: wzswitch\\Plano.txt\n"
    assert len(list(Path(rutas_tmp.papelera_dir).glob(f"*_{archivo}"))) == 1
    assert not Path(rutas_tmp.perfiles_dir, archivo).exists()