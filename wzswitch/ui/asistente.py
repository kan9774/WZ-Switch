"""Asistente de primera configuración (ESPECIFICACION 8.3, flujo 7.3 ruta A).

Pasos: bienvenida → elegir salida → resumen → progreso (helper elevado:
instalar + permisos, un solo UAC) → marcaje de la salida en el selector
oficial + reinicio → listo. La configuración real corre en un `QThread` a
través de la fachada `servicio.configurar_equipo` (S10); el selector se abre
con la carpeta de instalación como directorio de trabajo y **el usuario marca
la salida** (ruta A: la app nunca escribe `FxProperties`). El reinicio se
ofrece como «Reiniciar ahora» / «Más tarde» (7.3): «ahora» escribe el
`RunOnce` (única escritura propia en el registro) y reinicia Windows;
«más tarde» marca `reinicio_pendiente` para retomar la comprobación al
abrir la app.
"""

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import instalacion, servicio
from ..modelos import resultado_error
from . import cursor
from .widgets import SwitchEQ

_PAG_BIENVENIDA = 0
_PAG_SALIDA = 1
_PAG_RESUMEN = 2
_PAG_PROGRESO = 3
_PAG_LISTO = 4

_TXT_PERMISO = (
    "Windows va a pedir permiso de administrador una sola vez "
    "(instalar Equalizer APO y dar permiso de escritura)."
)


class _TrabajoConfiguracion(QThread):
    """Ejecuta `servicio.configurar_equipo` fuera del hilo de la UI (S10)."""

    resultado_listo = Signal(object)

    def __init__(self, rutas, parent=None):
        super().__init__(parent)
        self._rutas = rutas

    def run(self):
        try:
            self.resultado_listo.emit(servicio.configurar_equipo(self._rutas))
        except Exception as exc:  # la fachada no debería lanzar; igual no se congela
            self.resultado_listo.emit(resultado_error(f"Error inesperado: {exc}"))


class AsistenteConfiguracion(QDialog):
    """Asistente modal de primera vez: bienvenida → salida → resumen → progreso → listo."""

    #: se emite al pulsar «Terminar» con la configuración completa.
    configuracion_completada = Signal()

    def __init__(self, rutas, demo: bool = False, parent=None):
        super().__init__(parent)
        self._rutas = rutas
        self._demo = demo
        self._guid_elegido = None
        self._nombres_salidas = {}
        self._trabajo = None
        self._install_dir = None

        self.setWindowTitle("Configurar WZ Switch")
        self.setModal(True)
        self.resize(620, 480)

        self._paginas = QStackedWidget(self)
        self._paginas.addWidget(self._pagina_bienvenida())
        self._paginas.addWidget(self._pagina_salida())
        self._paginas.addWidget(self._pagina_resumen())
        self._paginas.addWidget(self._pagina_progreso())
        self._paginas.addWidget(self._pagina_listo())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        layout.addWidget(self._paginas)

        self._cargar_salidas()
        cursor.configurar_cursors()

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

    def _nombre_elegido(self):
        return self._nombres_salidas.get(self._guid_elegido, "la salida elegida")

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
        configurar.setObjectName("btnConfigurar")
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

    def _pagina_progreso(self):
        pagina = QWidget()
        layout = QVBoxLayout(pagina)
        layout.setSpacing(12)
        self._lbl_progreso = QLabel("Configurando el equipo…")
        self._lbl_progreso.setObjectName("seccionTitulo")
        self._lbl_progreso_detalle = QLabel(_TXT_PERMISO)
        self._lbl_progreso_detalle.setObjectName("seccionAyuda")
        self._lbl_progreso_detalle.setWordWrap(True)
        self._fila_progreso = QHBoxLayout()
        self._fila_progreso.addStretch(1)
        layout.addWidget(self._lbl_progreso)
        layout.addWidget(self._lbl_progreso_detalle)
        layout.addStretch(1)
        layout.addLayout(self._fila_progreso)
        return pagina

    def _pagina_listo(self):
        pagina = QWidget()
        layout = QVBoxLayout(pagina)
        layout.setSpacing(12)
        self._lbl_listo = QLabel("")
        self._lbl_listo.setObjectName("seccionTitulo")
        self._lbl_listo.setWordWrap(True)
        self._lbl_listo_detalle = QLabel("")
        self._lbl_listo_detalle.setObjectName("estadoSalida")
        self._lbl_listo_detalle.setWordWrap(True)

        self._fila_listo = QHBoxLayout()  # botones por etapa (se reconstruyen)

        # Estado final (8.3 paso 5): comparar con el interruptor y Terminar.
        self._widget_final = QWidget()
        self._fila_final = QHBoxLayout(self._widget_final)
        lbl_eq = QLabel("EQ encendido")
        lbl_eq.setObjectName("etiquetaCampo")
        self._switch_final = SwitchEQ()
        self._switch_final.setObjectName("switchEQFinal")
        self._switch_final.setAccessibleName("EQ encendido")
        self._switch_final.setToolTip("Apagalo para escuchar la diferencia")
        self._switch_final.toggled.connect(self._al_cambiar_eq_final)
        self._btn_terminar = QPushButton("Terminar")
        self._btn_terminar.setObjectName("btnTerminar")
        self._btn_terminar.setProperty("primario", True)
        self._btn_terminar.clicked.connect(self._al_terminar)
        self._fila_final.addWidget(lbl_eq)
        self._fila_final.addWidget(self._switch_final)
        self._fila_final.addStretch(1)
        self._fila_final.addWidget(self._btn_terminar)
        self._widget_final.hide()

        layout.addWidget(self._lbl_listo)
        layout.addWidget(self._lbl_listo_detalle)
        layout.addStretch(1)
        layout.addLayout(self._fila_listo)
        layout.addWidget(self._widget_final)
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
        if self._demo:
            QMessageBox.information(
                self,
                "Demo",
                "Modo demo: la configuración real no se ejecuta. "
                "Así se vería el flujo completo en la app normal.",
            )
            return
        self._iniciar_configuracion()

    def _iniciar_configuracion(self):
        """Paso 4 (8.3): progreso mientras corre el helper elevado."""
        self._lbl_progreso.setText("Configurando el equipo…")
        self._lbl_progreso_detalle.setText(_TXT_PERMISO)
        self._limpiar_fila(self._fila_progreso)
        self._paginas.setCurrentIndex(_PAG_PROGRESO)
        self._trabajo = _TrabajoConfiguracion(self._rutas, self)
        self._trabajo.resultado_listo.connect(self._al_resultado_configuracion)
        self._trabajo.start()

    def _al_resultado_configuracion(self, resultado):
        self._trabajo = None
        if not resultado.ok:
            # 7.3: «Reintentar» — cancelar el UAC no deja estados a mitad.
            self._lbl_progreso.setText("La configuración no se completó.")
            self._lbl_progreso_detalle.setText(
                resultado.mensaje or "Algo salió mal. Podés reintentar."
            )
            self._limpiar_fila(self._fila_progreso)
            reintentar = QPushButton("Reintentar")
            reintentar.setObjectName("btnReintentar")
            reintentar.setProperty("primario", True)
            reintentar.clicked.connect(self._iniciar_configuracion)
            cerrar = QPushButton("Cerrar")
            cerrar.setObjectName("btnCerrarProgreso")
            cerrar.clicked.connect(self.close)
            self._fila_progreso.addStretch(1)
            self._fila_progreso.addWidget(cerrar)
            self._fila_progreso.addWidget(reintentar)
            return

        datos = resultado.datos or {}
        self._install_dir = datos.get("install_dir")
        abierto = instalacion.abrir_selector_official(self._install_dir)
        nombre = self._nombre_elegido()
        if abierto:
            self._lbl_listo.setText("Marcá tu salida en el selector de Equalizer APO")
            self._lbl_listo_detalle.setText(
                f"El selector oficial está abierto. Verificá que «{nombre}» "
                "esté marcada y cerrá el selector."
            )
        else:
            self._lbl_listo.setText("Abrí el selector de Equalizer APO")
            self._lbl_listo_detalle.setText(
                f"No se pudo abrir el selector solo. Abrilo y marcá «{nombre}»."
            )
        self._widget_final.hide()
        reabrir = QPushButton("Reabrir selector")
        reabrir.setObjectName("btnReabrirSelector")
        reabrir.clicked.connect(lambda: instalacion.abrir_selector_official(self._install_dir))
        verificar = QPushButton("Ya la marqué — Verificar")
        verificar.setObjectName("btnVerificar")
        verificar.setProperty("primario", True)
        verificar.clicked.connect(self._verificar_marcado)
        self._set_botones_listo([reabrir, verificar])
        self._paginas.setCurrentIndex(_PAG_LISTO)

    def _verificar_marcado(self):
        """Comprobación en solo lectura (7.3): ¿la salida quedó con APO activo?"""
        guid = self._guid_elegido
        salida = None
        try:
            for candidato in servicio.listar_salidas(self._rutas):
                if guid is not None and candidato.guid == guid:
                    salida = candidato
                    break
        except Exception:
            salida = None
        if salida is not None and salida.tiene_apo:
            self._mostrar_paso_reinicio()
            return
        self._lbl_listo_detalle.setText(
            f"Todavía no se ve el EQ activo en «{self._nombre_elegido()}». "
            "Verificá que la marcaste en el selector y volvé a verificar."
        )

    def _mostrar_paso_reinicio(self):
        self._lbl_listo.setText(f"El EQ quedó activo en {self._nombre_elegido()}")
        self._lbl_listo_detalle.setText(
            "Hace falta reiniciar para que APO quede activo del todo."
        )
        ahora = QPushButton("Reiniciar ahora")
        ahora.setObjectName("btnReiniciarAhora")
        ahora.setProperty("primario", True)
        ahora.clicked.connect(self._al_reiniciar_ahora)
        tarde = QPushButton("Más tarde")
        tarde.setObjectName("btnReiniciarMasTarde")
        tarde.clicked.connect(self._al_reiniciar_mas_tarde)
        self._set_botones_listo([tarde, ahora])

    def _al_reiniciar_ahora(self):
        # 7.3: primero el RunOnce (única escritura propia en el registro),
        # después el reinicio de Windows.
        instalacion.programar_reinicio()
        instalacion.reiniciar_sistema()
        self._mostrar_listo_final()

    def _al_reiniciar_mas_tarde(self):
        # La app lo recuerda y retoma la comprobación al abrirse a mano.
        try:
            servicio.marcar_reinicio_pendiente(self._rutas, True)
        except Exception:
            pass
        self._mostrar_listo_final()

    def _mostrar_listo_final(self):
        self._set_botones_listo([])
        self._lbl_listo.setText("¡Listo! Ya podés escuchar la diferencia")
        self._lbl_listo_detalle.setText(
            "El perfil «Juego» quedó aplicado. Usá el interruptor para comparar."
        )
        try:
            encendido = bool(servicio.obtener_estado(self._rutas).get("eq_encendido"))
        except Exception:
            encendido = False
        self._switch_final.blockSignals(True)
        self._switch_final.setChecked(encendido)
        self._switch_final.blockSignals(False)
        self._widget_final.show()

    def _al_cambiar_eq_final(self, encendido):
        try:
            if encendido:
                resultado = servicio.encender_eq(self._rutas)
            else:
                resultado = servicio.apagar_eq(self._rutas)
        except Exception:
            resultado = None
        if resultado is not None and not resultado.ok:
            # Si la fachada lo rechaza, el interruptor vuelve atrás.
            self._switch_final.blockSignals(True)
            self._switch_final.setChecked(not encendido)
            self._switch_final.blockSignals(False)

    def _al_terminar(self):
        self.configuracion_completada.emit()
        self.accept()

    # -- utilidades de layout ---------------------------------------------------

    def _limpiar_fila(self, fila):
        while fila.count():
            item = fila.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _set_botones_listo(self, botones):
        self._limpiar_fila(self._fila_listo)
        for boton in botones:
            self._fila_listo.addWidget(boton)

    def ir_a_resumen(self):
        """Abre el asistente directamente en el paso de resumen (botón
        "Activar EQ aquí" de la tarjeta de salida)."""
        guid = self._guid_seleccionado()
        if guid is not None:
            self._guid_elegido = guid
        self._actualizar_resumen()
        self._paginas.setCurrentIndex(_PAG_RESUMEN)