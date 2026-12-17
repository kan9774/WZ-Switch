"""Asistente de primera configuración (ESPECIFICACION 8.3).

En el Paso 2 es el **armazón visual** del flujo: las páginas están completas,
pero al pulsar `Configurar` solo se emite `configuracion_solicitada(guid)` y la
ventana muestra el aviso honesto de que la instalación/activación automáticas
llegan en el Paso 4. No se escribe nada ni se marca `primer_uso_completo`.

En el Paso 4 esta señal se conectará al helper elevado sin rehacer la UI.
"""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import servicio

_PAG_BIENVENIDA = 0
_PAG_SALIDA = 1
_PAG_RESUMEN = 2


class AsistenteConfiguracion(QDialog):
    """Asistente modal de primera vez: bienvenida → elegir salida → resumen."""

    #: guid de la salida elegida; en el Paso 2 la ventana muestra el aviso.
    configuracion_solicitada = Signal(str)

    def __init__(self, rutas, demo: bool = False, parent=None):
        super().__init__(parent)
        self._rutas = rutas
        self._demo = demo
        self._guid_elegido = None
        self._nombres_salidas = {}

        self.setWindowTitle("Configurar WZ Switch")
        self.setModal(True)
        self.resize(620, 480)

        self._paginas = QStackedWidget(self)
        self._paginas.addWidget(self._pagina_bienvenida())
        self._paginas.addWidget(self._pagina_salida())
        self._paginas.addWidget(self._pagina_resumen())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        layout.addWidget(self._paginas)

        self._cargar_salidas()

    # -- datos -------------------------------------------------------------------

    def _cargar_salidas(self):
        """Llena la lista de salidas reales (solo lectura) y preselecciona."""
        try:
            salidas = servicio.listar_salidas(self._rutas)
        except Exception:
            salidas = []
        self._lista_salidas.clear()
        self._nombres_salidas = {}
        guia_preseleccion = None
        try:
            guia_preseleccion = servicio.obtener_estado(self._rutas).get("salida")
        except Exception:
            guia_preseleccion = None

        for salida in salidas:
            self._nombres_salidas[salida.guid] = salida.nombre
            texto = salida.nombre
            if salida.es_predeterminada:
                texto += " (Predeterminada)"
            item = QListWidgetItem(texto)
            item.setData(Qt.UserRole, salida.guid)
            item.setToolTip(salida.nombre)
            self._lista_salidas.addItem(item)
            if guia_preseleccion is None and salida.es_predeterminada:
                guia_preseleccion = salida.guid

        if guia_preseleccion is not None:
            for fila in range(self._lista_salidas.count()):
                item = self._lista_salidas.item(fila)
                if item.data(Qt.UserRole) == guia_preseleccion:
                    self._lista_salidas.setCurrentItem(item)
                    break
        self._actualizar_resumen()

    def _guid_seleccionado(self):
        item = self._lista_salidas.currentItem()
        if item is not None:
            return item.data(Qt.UserRole)
        return None

    # -- páginas -----------------------------------------------------------------

    def _pagina_bienvenida(self):
        pagina = QWidget()
        layout = QVBoxLayout(pagina)
        layout.setSpacing(12)
        titulo = QLabel("Bienvenido a WZ Switch")
        titulo.setObjectName("seccionTitulo")
        texto = QLabel("Vamos a dejar tu EQ listo en 3 pasos.")
        texto.setWordWrap(True)
        layout.addStretch(1)
        layout.addWidget(titulo)
        layout.addWidget(texto)
        layout.addStretch(2)
        fila = QHBoxLayout()
        fila.addStretch(1)
        boton = QPushButton("Empezar")
        boton.setProperty("primario", True)
        boton.clicked.connect(lambda: self._paginas.setCurrentIndex(_PAG_SALIDA))
        fila.addWidget(boton)
        layout.addLayout(fila)
        return pagina

    def _pagina_salida(self):
        pagina = QWidget()
        layout = QVBoxLayout(pagina)
        layout.setSpacing(12)
        titulo = QLabel("¿Por dónde escuchás?")
        titulo.setObjectName("seccionTitulo")
        ayuda = QLabel("Elegí la salida de audio donde vas a usar el EQ.")
        ayuda.setObjectName("seccionAyuda")
        self._lista_salidas = QListWidget()
        self._lista_salidas.itemSelectionChanged.connect(self._actualizar_resumen)

        fila = QHBoxLayout()
        atras = QPushButton("Atrás")
        atras.clicked.connect(lambda: self._paginas.setCurrentIndex(_PAG_BIENVENIDA))
        siguiente = QPushButton("Siguiente")
        siguiente.setProperty("primario", True)
        siguiente.clicked.connect(self._al_siguiente)
        fila.addWidget(atras)
        fila.addStretch(1)
        fila.addWidget(siguiente)

        layout.addWidget(titulo)
        layout.addWidget(ayuda)
        layout.addWidget(self._lista_salidas, 1)
        layout.addLayout(fila)
        return pagina

    def _pagina_resumen(self):
        pagina = QWidget()
        layout = QVBoxLayout(pagina)
        layout.setSpacing(12)
        titulo = QLabel("Esto es lo que hará WZ Switch")
        titulo.setObjectName("seccionTitulo")
        self._lbl_resumen = QLabel("")
        self._lbl_resumen.setObjectName("estadoSalida")
        self._lbl_resumen.setWordWrap(True)
        nota = QLabel("Windows va a pedir permiso de administrador una sola vez.")
        nota.setObjectName("seccionAyuda")
        nota.setWordWrap(True)

        fila = QHBoxLayout()
        atras = QPushButton("Atrás")
        atras.clicked.connect(lambda: self._paginas.setCurrentIndex(_PAG_SALIDA))
        configurar = QPushButton("Configurar")
        configurar.setProperty("primario", True)
        configurar.clicked.connect(self._al_configurar)
        fila.addWidget(atras)
        fila.addStretch(1)
        fila.addWidget(configurar)

        layout.addWidget(titulo)
        layout.addWidget(self._lbl_resumen)
        layout.addWidget(nota)
        layout.addStretch(1)
        layout.addLayout(fila)
        return pagina

    def _actualizar_resumen(self):
        guid = self._guid_seleccionado()
        nombre = self._nombres_salidas.get(guid, "la salida elegida") if guid else "la salida elegida"
        lineas = [
            f"· Activar el EQ en {nombre}.",
            "· Dar permiso de escritura a WZ Switch sobre la configuración.",
            "· Aplicar el perfil «Juego» como perfil inicial.",
        ]
        try:
            info = servicio.obtener_info_apo()
            if not info.get("instalado"):
                lineas.insert(0, "· Instalar Equalizer APO (falta en esta PC).")
        except Exception:
            pass
        self._lbl_resumen.setText("\n".join(lineas))

    # -- acciones ------------------------------------------------------------------

    def _al_siguiente(self):
        guid = self._guid_seleccionado()
        if guid is None:
            return
        self._guid_elegido = guid
        self._actualizar_resumen()
        self._paginas.setCurrentIndex(_PAG_RESUMEN)

    def _al_configurar(self):
        if self._guid_elegido is None:
            self._guid_elegido = self._guid_seleccionado()
        self.configuracion_solicitada.emit(self._guid_elegido or "")

    def ir_a_resumen(self):
        """Abre el asistente directamente en el paso de resumen (Paso 2: botón
        "Activar EQ aquí" de la tarjeta de salida)."""
        guid = self._guid_seleccionado()
        if guid is not None:
            self._guid_elegido = guid
        self._actualizar_resumen()
        self._paginas.setCurrentIndex(_PAG_RESUMEN)