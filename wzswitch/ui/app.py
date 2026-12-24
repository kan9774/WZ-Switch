"""Arranque de la aplicación WZ Switch: QApplication, tema, instancia única,
modo demo y atajos globales.

`python -m wzswitch` abre la ventana normal; `python -m wzswitch --demo` usa
una carpeta temporal bajo `%TEMP%` y no toca la configuración real de APO.
"""

import shutil
import sys
import tempfile
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from .. import servicio
from ..atajos import GestorAtajos
from ..rutas import resolver_rutas
from .ventana import Ventana

NOMBRE_INSTANCIA = "WZSwitch-Instancia"


def _ruta_recurso(*partes):
    """Resuelve un recurso en desarrollo o dentro del `.exe` de PyInstaller."""
    candidatos = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidatos.append(Path(meipass).joinpath(*partes))
    aqui = Path(__file__).resolve().parent  # wzswitch/ui
    candidatos.append(aqui.joinpath(*partes))
    candidatos.append(aqui.parent.parent.joinpath(*partes))  # raíz del proyecto
    for candidato in candidatos:
        if candidato.exists():
            return candidato
    return None


def _aplicar_estilo(app: QApplication):
    app.setStyle("Fusion")
    qss = _ruta_recurso("estilos.qss")
    if qss is not None:
        app.setStyleSheet(qss.read_text(encoding="utf-8"))


def _aplicar_icono(app: QApplication):
    ico = _ruta_recurso("recursos", "wzswitch.ico")
    if ico is None:
        return
    icono = QIcon(str(ico))
    if not icono.isNull():
        app.setWindowIcon(icono)


def _preparar_demo():
    """Carpeta temporal de demo con incluidos sembrados y `Juego` aplicado."""
    base = Path(tempfile.mkdtemp(prefix="wzswitch_demo_"))
    config_dir = base / "config"
    data_dir = base / "datos"
    config_dir.mkdir(parents=True)
    data_dir.mkdir(parents=True)
    (config_dir / "config.txt").write_text("# config de demostracion\n", encoding="utf-8")
    rutas = resolver_rutas(
        config_dir=str(config_dir), data_dir=str(data_dir), detectar=False
    )
    servicio.listar_perfiles(rutas)  # siembra los incluidos (best effort)
    servicio.aplicar_perfil(rutas, "Juego.txt")
    return rutas, base


def _otra_instancia_viva():
    """Devuelve un socket conectado si ya hay una instancia abierta."""
    socket = QLocalSocket()
    socket.connectToServer(NOMBRE_INSTANCIA)
    if socket.waitForConnected(300):
        return socket
    socket.abort()
    return None


def _avisar_instancia_existente(socket):
    try:
        socket.write(b"traer")
        socket.flush()
        socket.waitForBytesWritten(500)
    finally:
        socket.abort()


def _iniciar_servidor_instancia(ventana):
    """QLocalServer que trae la ventana al frente cuando hay otra ejecución."""
    servidor = QLocalServer()
    servidor.removeServer(NOMBRE_INSTANCIA)  # limpia pipes colgados
    if not servidor.listen(NOMBRE_INSTANCIA):
        return None

    def al_nueva_conexion():
        conexion = servidor.nextPendingConnection()
        if conexion is None:
            return
        conexion.waitForReadyRead(200)
        conexion.readAll()  # consume el mensaje "traer"
        conexion.disconnectFromServer()
        if hasattr(ventana, "mostrar_ventana"):
            ventana.mostrar_ventana()
        else:
            ventana.raise_()
            ventana.activateWindow()

    servidor.newConnection.connect(al_nueva_conexion)
    return servidor


def lanzar(demo: bool = False, config_dir=None, data_dir=None) -> int:
    """Punto de entrada de la GUI; devuelve el código de salida de Qt."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    _aplicar_estilo(app)
    _aplicar_icono(app)

    base_demo = None
    servidor = None
    if demo:
        rutas, base_demo = _preparar_demo()
    else:
        socket = _otra_instancia_viva()
        if socket is not None:
            _avisar_instancia_existente(socket)
            return 0
        rutas = resolver_rutas(config_dir=config_dir, data_dir=data_dir)

    gestor = GestorAtajos()
    ventana = Ventana(rutas, demo=demo, gestor_atajos=gestor)
    if app.windowIcon() is not None and not app.windowIcon().isNull():
        ventana.setWindowIcon(app.windowIcon())
    ventana.show()
    # 7.3/8.3: al abrir la app (por RunOnce o a mano) se retoma un reinicio
    # pendiente y se abre el asistente si falta la configuración de primer uso.
    ventana.comprobar_arranque()

    if not demo:
        servidor = _iniciar_servidor_instancia(ventana)

    codigo = app.exec()

    if servidor is not None:
        servidor.close()
        QLocalServer.removeServer(NOMBRE_INSTANCIA)
    if base_demo is not None:
        shutil.rmtree(base_demo, ignore_errors=True)
    return codigo