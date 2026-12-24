"""Ventana principal de WZ Switch (ESPECIFICACION 8.2).

Composición: encabezado con pastilla de estado, tarjeta de salida de audio,
tarjeta de perfiles con grilla de tarjetas e interruptor de EQ, fila de
acciones (deshabilitadas hasta el Paso 3) y línea de estado. Toda la lectura
y escritura pasa por la fachada `wzswitch.servicio`.
"""

import os
from pathlib import Path

from PySide6.QtCore import QProcess, QSize, QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import estado as estado_app, instalacion, servicio
from . import cursor, dialogos
from .asistente import AsistenteConfiguracion
from .bandeja import Bandeja, bandeja_disponible, icono_bandeja
from .widgets import ControlVolumen, PastillaEstado, SwitchEQ, TarjetaPerfil

_PLANO = "Plano.txt"
_INTERVALO_ESTADO_MS = 4000
_ANCHO_INICIAL = 1040
_ALTO_INICIAL = 760


def _tamano_ventana(disponible=None) -> tuple:
    """Tamaño de arranque, acotado a la pantalla disponible.

    `disponible` es `(ancho, alto)` en píxeles lógicos del monitor (Qt ya tiene
    en cuenta el DPI). Sin datos, usa el tamaño preferido.
    """
    ancho, alto = _ANCHO_INICIAL, _ALTO_INICIAL
    if disponible is not None:
        disp_ancho, disp_alto = disponible
        # Margen para barras de tareas/bordes; nunca por debajo del mínimo usable.
        ancho = min(ancho, max(640, disp_ancho - 80))
        alto = min(alto, max(480, disp_alto - 120))
    return ancho, alto


class Ventana(QMainWindow):
    """Ventana única de WZ Switch."""

    def __init__(
        self, rutas, demo: bool = False, gestor_atajos=None, permitir_bandeja: bool = True
    ):
        super().__init__()
        self._rutas = rutas
        self._demo = demo
        self._gestor_atajos = gestor_atajos
        self._bandeja = None
        self._saliendo = False
        self._tarjetas = {}
        self._origenes = {}
        self._perfiles = []
        self._lista_perfiles = None
        self._filtro = "Todos"
        self._botones_filtro = {}
        self._nombres_salidas = {}
        self._ultimo_estado = {}
        self._falta_config = False
        self._operando = False
        self._estado_seq = 0
        self._seq_pendiente = None
        self._timer_estado = QTimer(self)
        self._timer_estado.setSingleShot(True)
        self._timer_estado.timeout.connect(self._al_vencer_estado)

        self.setWindowTitle("WZ Switch")
        pantalla = QGuiApplication.primaryScreen()
        disponible = None
        if pantalla is not None:
            geometria = pantalla.availableGeometry()
            disponible = (geometria.width(), geometria.height())
        ancho, alto = _tamano_ventana(disponible)
        self.setMinimumSize(min(900, ancho), min(640, alto))
        self.resize(ancho, alto)
        self.setAcceptDrops(True)

        self._construir_ui()
        self._conectar_atajos()
        if permitir_bandeja:
            self._bandeja = self._crear_bandeja()
        cursor.configurar_cursors()
        self.refrescar()

        if self._gestor_atajos is not None:
            fallidos = self._gestor_atajos.iniciar(self)
            if fallidos:
                etiquetas = ", ".join(fallidos)
                self.mostrar_estado(
                    f"No se pudo usar {etiquetas}: otra app lo tiene tomado.", "aviso"
                )
    # -- construcción de la UI -----------------------------------------------------

    def _construir_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        raiz = QVBoxLayout(central)
        raiz.setContentsMargins(24, 20, 24, 14)
        raiz.setSpacing(14)

        raiz.addLayout(self._construir_encabezado())
        raiz.addWidget(self._construir_tarjeta_salida())
        raiz.addWidget(self._construir_bloque_eq())
        raiz.addWidget(self._construir_tarjeta_perfiles(), 1)
        raiz.addLayout(self._construir_fila_acciones())

        self._linea_estado = QLabel("", central)
        self._linea_estado.setObjectName("lineaEstado")
        self._linea_estado.setProperty("tipo", "info")
        self._linea_estado.setWordWrap(True)
        raiz.addWidget(self._linea_estado)

    def _construir_encabezado(self):
        layout = QHBoxLayout()
        columna = QVBoxLayout()
        columna.setSpacing(2)
        titulo = QLabel("WZ Switch")
        titulo.setObjectName("tituloApp")
        subtitulo = QLabel("Tu ecualizador, simple")
        subtitulo.setObjectName("subtitulo")
        columna.addWidget(titulo)
        columna.addWidget(subtitulo)
        self._pastilla = PastillaEstado()
        layout.addLayout(columna)
        layout.addStretch(1)
        layout.addWidget(self._pastilla, 0, Qt.AlignTop)
        self._btn_ajustes = QPushButton("⚙")
        self._btn_ajustes.setObjectName("btnAjustes")
        self._btn_ajustes.setToolTip("Ajustes")
        self._btn_ajustes.clicked.connect(self._abrir_ajustes)
        layout.addWidget(self._btn_ajustes, 0, Qt.AlignTop)
        return layout

    def _construir_tarjeta_salida(self):
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjeta")
        layout = QVBoxLayout(tarjeta)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        titulo = QLabel("Salida de audio (audífonos)")
        titulo.setObjectName("seccionTitulo")
        layout.addWidget(titulo)

        fila = QHBoxLayout()
        fila.setSpacing(10)
        etiqueta = QLabel("¿Por dónde escuchás?")
        etiqueta.setObjectName("etiquetaCampo")
        self._combo_salidas = QComboBox()
        self._combo_salidas.setObjectName("comboSalidas")
        self._combo_salidas.setMinimumWidth(360)
        self._combo_salidas.setToolTip("Salidas de audio activas")
        self._combo_salidas.currentIndexChanged.connect(self._al_cambiar_salida)
        self._btn_actualizar = QPushButton("Actualizar")
        self._btn_actualizar.setObjectName("btnActualizar")
        self._btn_actualizar.setToolTip("Volver a consultar las salidas de audio")
        self._btn_actualizar.clicked.connect(self.refrescar)
        self._btn_verificar = QPushButton("Verificar instalación")
        self._btn_verificar.setObjectName("btnVerificarInstalacion")
        self._btn_verificar.setToolTip(
            "Revisa APO, la salida, config.txt, respaldos y perfiles (solo lectura)"
        )
        self._btn_verificar.clicked.connect(self._accion_verificar)
        fila.addWidget(etiqueta)
        fila.addWidget(self._combo_salidas, 1)
        fila.addWidget(self._btn_actualizar)
        fila.addWidget(self._btn_verificar)
        layout.addLayout(fila)

        if self._demo:
            nota_demo = QLabel("Demo: no cambia la salida de Windows.")
            nota_demo.setObjectName("estadoSalida")
            layout.addWidget(nota_demo)

        fila_estado = QHBoxLayout()
        self._lbl_estado_salida = QLabel()
        self._lbl_estado_salida.setObjectName("estadoSalida")
        self._lbl_estado_salida.setWordWrap(True)
        fila_estado.addWidget(self._lbl_estado_salida, 1)
        self._btn_instalar = QPushButton("Instalar y activar EQ")
        self._btn_instalar.setProperty("primario", True)
        self._btn_instalar.setObjectName("btnInstalar")
        self._btn_instalar.setToolTip("Abre el asistente de configuración")
        self._btn_instalar.clicked.connect(self._al_instalar)
        self._btn_activar = QPushButton("Activar EQ aquí")
        self._btn_activar.setProperty("primario", True)
        self._btn_activar.setObjectName("btnActivar")
        self._btn_activar.setToolTip("Abre el asistente en el paso de resumen")
        self._btn_activar.clicked.connect(self._al_activar_aqui)
        self._btn_selector = QPushButton("Marcar la salida en el selector")
        self._btn_selector.setProperty("enlace", True)
        self._btn_selector.setObjectName("btnSelector")
        self._btn_selector.setToolTip(
            "Abrí el selector oficial de Equalizer APO y marcá esta salida"
        )
        self._btn_selector.clicked.connect(self._al_abrir_selector)
        for boton in (self._btn_instalar, self._btn_activar, self._btn_selector):
            boton.hide()
            fila_estado.addWidget(boton)
        layout.addLayout(fila_estado)
        return tarjeta

    def _construir_bloque_eq(self):
        """Bloque dedicado para encender el EQ y ajustar el volumen extra."""
        bloque = QFrame()
        bloque.setObjectName("bloqueEq")
        fila = QHBoxLayout(bloque)
        fila.setContentsMargins(18, 16, 18, 16)
        fila.setSpacing(12)

        lbl_switch = QLabel("EQ encendido")
        lbl_switch.setObjectName("etiquetaCampo")
        self._switch = SwitchEQ()
        self._switch.setObjectName("switchEQ")
        self._switch.setToolTip("Apagalo para escuchar la diferencia")
        self._switch.setAccessibleName("EQ encendido")
        self._switch.toggled.connect(self._al_cambiar_eq)
        fila.addWidget(lbl_switch)
        fila.addWidget(self._switch, 0, Qt.AlignVCenter)
        fila.addStretch(1)

        lbl_volumen = QLabel("Volumen extra")
        lbl_volumen.setObjectName("etiquetaCampo")
        self._control_volumen = ControlVolumen()
        self._control_volumen.valor_comprometido.connect(self._al_comprometer_volumen)
        fila.addWidget(lbl_volumen)
        fila.addWidget(self._control_volumen)
        return bloque

    def _construir_tarjeta_perfiles(self):
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjeta")
        layout = QVBoxLayout(tarjeta)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        columna = QVBoxLayout()
        columna.setSpacing(2)
        titulo = QLabel("Perfiles de EQ")
        titulo.setObjectName("seccionTitulo")
        ayuda = QLabel("Elegí uno y se aplica al instante")
        ayuda.setObjectName("seccionAyuda")
        columna.addWidget(titulo)
        columna.addWidget(ayuda)
        layout.addLayout(columna)

        layout.addLayout(self._construir_filtros())

        self._lista_perfiles = QListWidget()
        self._lista_perfiles.setObjectName("listaPerfiles")
        self._lista_perfiles.setFrameShape(QFrame.NoFrame)
        self._lista_perfiles.setSelectionMode(QAbstractItemView.NoSelection)
        self._lista_perfiles.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self._lista_perfiles.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._lista_perfiles.setSpacing(2)
        layout.addWidget(self._lista_perfiles, 1)
        return tarjeta

    def _construir_filtros(self):
        """Pestañas de categoría del rediseño: Todos, Juego, Música, Importados."""
        fila = QHBoxLayout()
        fila.setSpacing(6)
        for nombre in ("Todos", "Juego", "Música", "Importados"):
            boton = QPushButton(nombre)
            boton.setObjectName(f"filtro{nombre}")
            boton.setProperty("filtro", True)
            boton.setCheckable(True)
            boton.setChecked(nombre == self._filtro)
            boton.setCursor(Qt.PointingHandCursor)
            boton.clicked.connect(lambda _=False, n=nombre: self._al_filtrar(n))
            self._botones_filtro[nombre] = boton
            fila.addWidget(boton)
        fila.addStretch(1)
        return fila

    def _al_filtrar(self, nombre: str):
        """Cambia la categoría visible y vuelve a armar la lista de perfiles."""
        self._filtro = nombre
        for clave, boton in self._botones_filtro.items():
            boton.setChecked(clave == nombre)
        self._actualizar_tarjetas(self._perfiles, self._ultimo_estado)

    def _perfil_coincide(self, perfil: dict) -> bool:
        """True si el perfil entra en la pestaña actual."""
        if self._filtro == "Todos":
            return True
        if self._filtro == "Importados":
            return (
                perfil.get("origen") == "importado"
                or perfil.get("categoria") == "Importado"
            )
        return perfil.get("categoria") == self._filtro

    def _construir_fila_acciones(self):
        layout = QHBoxLayout()
        layout.setSpacing(10)
        self._btn_importar = QPushButton("Importar…")
        self._btn_editar = QPushButton("Editar")
        self._btn_eliminar = QPushButton("Eliminar")
        self._btn_deshacer = QPushButton("Deshacer")
        self._btn_importar.setObjectName("btnImportar")
        self._btn_editar.setObjectName("btnEditar")
        self._btn_eliminar.setObjectName("btnEliminar")
        self._btn_deshacer.setObjectName("btnDeshacer")
        self._btn_importar.clicked.connect(lambda _=False: self._accion_importar())
        self._btn_editar.clicked.connect(lambda _=False: self._accion_editar())
        self._btn_eliminar.clicked.connect(lambda _=False: self._accion_eliminar())
        self._btn_deshacer.clicked.connect(lambda _=False: self._accion_deshacer())
        for boton in (self._btn_importar, self._btn_editar, self._btn_eliminar, self._btn_deshacer):
            boton.setEnabled(False)  # el estado real lo fija refrescar()
        layout.addWidget(self._btn_importar)
        layout.addWidget(self._btn_editar)
        layout.addWidget(self._btn_eliminar)
        layout.addStretch(1)
        layout.addWidget(self._btn_deshacer)
        return layout

    # -- acciones del Paso 3 ---------------------------------------------------------

    def _accion_verificar(self):
        """M6: diagnóstico completo en solo lectura, chequeo por chequeo."""
        if self._operando:
            return
        try:
            resultado = servicio.diagnostico(self._rutas)
        except Exception as error:
            self.mostrar_estado(f"No se pudo verificar la instalación: {error}", "error")
            return
        dialogos.mostrar_diagnostico(self, resultado)
        if resultado.get("ok"):
            self.mostrar_estado("Verificación: todo en orden.", "ok")
        else:
            problemas = resultado.get("problemas", 0)
            avisos = resultado.get("avisos", 0)
            self.mostrar_estado(
                f"Verificación: {problemas} problema(s), {avisos} aviso(s).",
                "error" if problemas else "aviso",
            )

    def _accion_importar(self):
        """Importar un perfil AutoEq/APO desde un archivo `.txt`."""
        if self._operando:
            return
        perfiles_dir = self._rutas.perfiles_dir
        inicial = str(Path(perfiles_dir)) if perfiles_dir else ""
        ruta, _filtro = QFileDialog.getOpenFileName(
            self,
            "Importar perfil",
            inicial,
            "Perfiles de EQ (*.txt);;Todos los archivos (*)",
        )
        if ruta:
            self._importar_desde(ruta)

    def _importar_desde(self, ruta):
        """Previsualiza e importa un perfil desde `ruta` (Paso 3)."""
        if self._operando:
            return
        resultado = servicio.previsualizar_importacion(self._rutas, ruta)
        if not resultado.ok:
            dialogos.mostrar_error_importacion(self, resultado.mensaje)
            return
        dialogo = dialogos.DialogoImportar(self, resultado.datos or {})
        if not dialogo.exec():
            return
        modo = "aceptar" if dialogo.aplicar_preamp else "mantener"
        self._operando = True
        self._establecer_tarjetas_habilitadas(False)
        try:
            importado = servicio.importar_perfil(
                self._rutas, ruta, modelo=dialogo.modelo, preamp=modo
            )
            if importado.codigo == "requiere_confirmacion":
                # Defensivo: sin `aplicar` no debería darse; se conserva el aviso.
                if not dialogos.confirmar_modificacion_externa(
                    self, importado.mensaje
                ):
                    return
                importado = servicio.importar_perfil(
                    self._rutas, ruta, modelo=dialogo.modelo, preamp=modo, forzar=True
                )
            if importado.ok:
                self.refrescar()
                archivo = (importado.datos or {}).get("archivo") or Path(ruta).name
                nombre = self._nombre_perfil(archivo)
                self.mostrar_estado(f"Perfil «{nombre}» importado.", "ok")
                if dialogos.preguntar_aplicar_ahora(self, nombre):
                    # «¿Aplicar ahora?» (PROMPTS 03 §3.2 paso 5): pasa por el
                    # flujo común, que avisa si config.txt cambió por fuera.
                    self._aplicar_con_confirmacion(archivo)
            else:
                self.refrescar()
                dialogos.mostrar_error_importacion(
                    self, importado.mensaje or "No se pudo importar el perfil."
                )
        finally:
            self._operando = False
            self._establecer_tarjetas_habilitadas(True)

    def _accion_editar(self, archivo=None):
        """Abre el perfil `archivo` (o el activo) en el editor externo."""
        if self._operando:
            return
        destino = archivo or self._perfil_activo()
        ruta = self._ruta_perfil(destino) if destino else None
        if ruta is None or not ruta.exists():
            self.mostrar_estado("No se encontró el archivo del perfil.", "error")
            return
        self._abrir_editor(str(ruta), self._nombre_perfil(destino))

    def _abrir_editor(self, ruta, nombre):
        """Abre `ruta` con el bloc de notas; si falla, con el archivo predeterminado."""
        notepad = os.path.join(
            os.environ.get("SystemRoot", r"C:\Windows"), "notepad.exe"
        )
        lanzado = False
        if os.path.exists(notepad):
            lanzado = QProcess.startDetached(notepad, [ruta])
        if not lanzado:
            try:
                os.startfile(ruta)  # solo Windows
                lanzado = True
            except (OSError, AttributeError):
                lanzado = False
        if lanzado:
            self.mostrar_estado(
                f"Se abrió «{nombre}» en el Bloc de notas. "
                "Guardá y APO lo aplica solo.",
                "ok",
            )
        else:
            self.mostrar_estado("No se pudo abrir el editor.", "error")

    def _accion_eliminar(self, archivo=None):
        """Elimina el perfil importado `archivo` (o el activo)."""
        if self._operando:
            return
        destino = archivo or self._perfil_activo()
        if not destino:
            return
        if not self._es_importado(destino):
            self.mostrar_estado("Los perfiles incluidos no se eliminan.", "info")
            return
        nombre = self._nombre_perfil(destino)
        if not dialogos.confirmar_eliminar(self, nombre):
            return
        estaba_activo = self._perfil_activo() == destino
        self._operando = True
        self._establecer_tarjetas_habilitadas(False)
        try:
            resultado = servicio.eliminar_perfil(self._rutas, destino)
            if resultado.codigo == "requiere_confirmacion":
                if not dialogos.confirmar_modificacion_externa(
                    self, resultado.mensaje
                ):
                    self.refrescar()
                    return
                resultado = servicio.eliminar_perfil(self._rutas, destino, forzar=True)
            if resultado.ok:
                self.refrescar()
                if estaba_activo:
                    self.mostrar_estado(
                        f"Perfil «{nombre}» eliminado. Se activó Plano.", "ok"
                    )
                else:
                    self.mostrar_estado(f"Perfil «{nombre}» eliminado.", "ok")
            else:
                self.refrescar()
                self.mostrar_estado(
                    resultado.mensaje or "No se pudo eliminar el perfil.", "error"
                )
        finally:
            self._operando = False
            self._establecer_tarjetas_habilitadas(True)

    def _accion_deshacer(self):
        """Restaura el `config.txt` anterior."""
        if self._operando:
            return
        self._operando = True
        self._establecer_tarjetas_habilitadas(False)
        try:
            resultado = servicio.deshacer(self._rutas)
            if resultado.codigo == "requiere_confirmacion":
                if not dialogos.confirmar_modificacion_externa(
                    self, resultado.mensaje
                ):
                    self.refrescar()
                    return
                resultado = servicio.deshacer(self._rutas, forzar=True)
            if resultado.ok:
                self.refrescar()
                datos = resultado.datos or {}
                if not datos.get("deshizo", True):
                    # Sin nada que deshacer: el mensaje lo pone el servicio.
                    self.mostrar_estado(
                        resultado.mensaje or "No hay cambios para deshacer.", "ok"
                    )
                else:
                    perfil = self._perfil_activo()
                    if perfil:
                        self.mostrar_estado(
                            f"Se restauró «{self._nombre_perfil(perfil)}»", "ok"
                        )
                    else:
                        self.mostrar_estado(
                            "Se restauró la configuración anterior.", "ok"
                        )
            else:
                self.refrescar()
                self.mostrar_estado(
                    resultado.mensaje or "No se pudo deshacer.", "error"
                )
        finally:
            self._operando = False
            self._establecer_tarjetas_habilitadas(True)

    # -- helpers de acciones ----------------------------------------------------------

    def _perfil_activo(self):
        return (self._ultimo_estado or {}).get("perfil_activo")

    def _ruta_perfil(self, archivo):
        base = self._rutas.perfiles_dir
        return Path(base) / archivo if base else None

    def _es_importado(self, archivo) -> bool:
        return self._origenes.get(archivo) == "importado"

    def _actualizar_habilitacion_acciones(self):
        """Habilita Importar/Editar/Eliminar/Deshacer según el estado actual."""
        activo = self._perfil_activo()
        try:
            hay_respaldos = servicio.contar_respaldos(self._rutas) > 0
        except Exception:
            hay_respaldos = False

        hay_perfiles = bool(self._rutas.perfiles_dir)
        self._btn_importar.setEnabled(hay_perfiles)
        self._btn_importar.setToolTip(
            "Importar un perfil de AutoEq o Equalizer APO (.txt)"
            if hay_perfiles
            else "Falta configurar el EQ"
        )

        ruta_activo = self._ruta_perfil(activo) if activo else None
        editable = ruta_activo is not None and ruta_activo.exists()
        self._btn_editar.setEnabled(editable)
        self._btn_editar.setToolTip(
            f"Editar «{self._nombre_perfil(activo)}» en el bloc de notas"
            if editable
            else "Elegí un perfil para editarlo"
        )

        eliminable = editable and self._es_importado(activo)
        self._btn_eliminar.setEnabled(eliminable)
        if not activo:
            razon_eliminar = "Elegí un perfil para eliminarlo"
        elif not self._es_importado(activo):
            razon_eliminar = "Los perfiles incluidos no se eliminan"
        else:
            razon_eliminar = f"Eliminar «{self._nombre_perfil(activo)}»"
        self._btn_eliminar.setToolTip(razon_eliminar)

        self._btn_deshacer.setEnabled(hay_respaldos)
        self._btn_deshacer.setToolTip(
            "Volver al config.txt anterior"
            if hay_respaldos
            else "No hay nada para deshacer"
        )

    # -- refresco ------------------------------------------------------------------

    def refrescar(self):
        """Re-consulta estado, perfiles y salidas y actualiza toda la UI."""
        self._combo_salidas.blockSignals(True)
        try:
            estado = servicio.obtener_estado(self._rutas)
        except Exception:
            estado = {}
        self._ultimo_estado = estado

        self._falta_config = False
        try:
            perfiles = servicio.listar_perfiles(self._rutas)
        except Exception:
            perfiles = []
            self._falta_config = True
        try:
            salidas = servicio.listar_salidas(self._rutas)
        except Exception:
            salidas = []
        try:
            info_apo = servicio.obtener_info_apo()
        except Exception:
            info_apo = {"instalado": False, "install_dir": None, "version": None}

        self._actualizar_pastilla(estado, info_apo, salidas)
        self._actualizar_combo_salidas(estado, salidas)
        self._actualizar_estado_salida(info_apo, salidas)
        self._actualizar_tarjetas(perfiles, estado)
        self._actualizar_habilitacion_acciones()

        self._switch.blockSignals(True)
        self._switch.setChecked(bool(estado.get("eq_encendido")))
        self._switch.blockSignals(False)

        self._control_volumen.set_valor(estado.get("volumen_extra_db") or 0)

        self._combo_salidas.blockSignals(False)
        if self._bandeja is not None:
            self._bandeja.actualizar(estado, self._perfiles)
        self._mostrar_estado_general()
        guia = estado.get("salida")
        if guia is not None and guia not in self._nombres_salidas:
            self.mostrar_estado(
                "Tus audífonos no están conectados. Conectalos o elegí otra salida.",
                "aviso",
            )

    def _actualizar_pastilla(self, estado, info_apo, salidas):
        if not info_apo.get("instalado"):
            self._pastilla.setText("Falta instalar Equalizer APO")
            self._pastilla.set_tono("error")
            return
        version = info_apo.get("version") or ""
        salida = self._salida_actual(salidas, estado)
        if salida is not None and not salida.tiene_apo:
            self._pastilla.setText("Falta activar el EQ")
            self._pastilla.set_tono("aviso")
            return
        if version and not version.startswith("1.4"):
            self._pastilla.setText("APO no es 1.4.x")
            self._pastilla.set_tono("aviso")
            return
        if estado.get("eq_encendido"):
            self._pastilla.setText("EQ activo")
            self._pastilla.set_tono("ok")
        else:
            self._pastilla.setText("EQ apagado")
            self._pastilla.set_tono("neutro")

    def _salida_actual(self, salidas, estado):
        guia = estado.get("salida")
        if guia is None:
            for salida in salidas:
                if salida.es_predeterminada:
                    return salida
            return salidas[0] if salidas else None
        for salida in salidas:
            if salida.guid == guia:
                return salida
        return None

    def _actualizar_combo_salidas(self, estado, salidas):
        self._combo_salidas.clear()
        self._nombres_salidas = {}
        for salida in salidas:
            texto = salida.nombre
            if salida.es_predeterminada:
                texto += " (Predeterminada)"
            self._combo_salidas.addItem(texto, salida.guid)
            indice = self._combo_salidas.count() - 1
            self._combo_salidas.setItemData(indice, salida.nombre, Qt.ToolTipRole)
            self._nombres_salidas[salida.guid] = salida.nombre
        guia = estado.get("salida")
        indice = self._combo_salidas.findData(guia) if guia is not None else -1
        if indice < 0:
            for i, salida in enumerate(salidas):
                if salida.es_predeterminada:
                    indice = i
                    break
        if indice < 0 and salidas:
            indice = 0
        if indice >= 0:
            self._combo_salidas.setCurrentIndex(indice)
        self._combo_salidas.setEnabled(bool(salidas))

    def _actualizar_estado_salida(self, info_apo, salidas):
        self._btn_instalar.hide()
        self._btn_activar.hide()
        self._btn_selector.hide()
        guia = self._combo_salidas.currentData()
        salida = None
        for candidato in salidas:
            if candidato.guid == guia:
                salida = candidato
                break
        if not info_apo.get("instalado"):
            self._lbl_estado_salida.setText(
                "Equalizer APO todavía no está instalado. "
                "WZ Switch puede instalarlo por vos."
            )
            self._btn_instalar.show()
            return
        if salida is not None and not salida.tiene_apo:
            self._lbl_estado_salida.setText("El EQ no está activo en esta salida.")
            self._btn_activar.show()
            self._btn_selector.show()
            return
        if salida is not None:
            self._lbl_estado_salida.setText("EQ activo en esta salida.")
            return
        self._lbl_estado_salida.setText(
            "No se encontraron salidas de audio activas. "
            "Revisá que los audífonos estén conectados."
        )

    def _actualizar_tarjetas(self, perfiles, estado):
        self._perfiles = list(perfiles or [])
        for tarjeta in self._tarjetas.values():
            tarjeta.setParent(None)
            tarjeta.deleteLater()
        self._lista_perfiles.clear()
        self._tarjetas = {}
        self._origenes = {}
        activo = estado.get("perfil_activo")
        visibles = [p for p in self._perfiles if self._perfil_coincide(p)]
        for perfil in visibles:
            archivo = perfil.get("archivo", "")
            self._origenes[archivo] = perfil.get("origen")
            item = QListWidgetItem(self._lista_perfiles)
            item.setSizeHint(QSize(0, 50))
            tarjeta = TarjetaPerfil(
                archivo,
                perfil.get("nombre") or Path(archivo).stem,
                perfil.get("categoria") or "",
                perfil.get("descripcion") or "",
            )
            tarjeta.clicked.connect(self._al_clic_tarjeta)
            tarjeta.menu_contextual.connect(self._al_menu_contextual)
            tarjeta.set_activa(archivo == activo)
            self._tarjetas[archivo] = tarjeta
            self._lista_perfiles.setItemWidget(item, tarjeta)

    # -- línea de estado -------------------------------------------------------------

    def mostrar_estado(self, texto: str, tipo: str = "info") -> None:
        """Muestra un mensaje en la línea de estado.

        `ok` e `info` vuelven al estado general a los 4 s; `error` y `aviso`
        quedan hasta la próxima acción.
        """
        self._timer_estado.stop()
        self._estado_seq += 1
        self._establecer_linea_estado(texto, tipo)
        if tipo in ("ok", "info"):
            self._seq_pendiente = self._estado_seq
            self._timer_estado.start(_INTERVALO_ESTADO_MS)

    def _al_vencer_estado(self):
        if self._seq_pendiente == self._estado_seq:
            self._mostrar_estado_general()

    def _establecer_linea_estado(self, texto: str, tipo: str) -> None:
        self._linea_estado.setText(texto)
        if self._linea_estado.property("tipo") != tipo:
            self._linea_estado.setProperty("tipo", tipo)
            self._linea_estado.style().unpolish(self._linea_estado)
            self._linea_estado.style().polish(self._linea_estado)

    def _mostrar_estado_general(self):
        estado = self._ultimo_estado or {}
        if self._falta_config:
            self._establecer_linea_estado("Falta configurar el EQ", "info")
            return
        partes = []
        perfil = estado.get("perfil_activo")
        if perfil:
            partes.append(f"Perfil «{self._nombre_perfil(perfil)}» activo")
        guia = estado.get("salida")
        if guia and guia in self._nombres_salidas:
            partes.append(f"Salida: {self._nombres_salidas[guia]}")
        texto = " · ".join(partes) if partes else "Falta configurar el EQ"
        self._establecer_linea_estado(texto, "info")

    def _nombre_perfil(self, archivo):
        if not archivo:
            return ""
        for tarjeta in self._tarjetas.values():
            if tarjeta.archivo == archivo:
                return tarjeta._lbl_nombre.text()
        return Path(archivo).stem

    def _nombre_salida_actual(self):
        guia = (self._ultimo_estado or {}).get("salida")
        return self._nombres_salidas.get(guia, "")

    # -- acciones sobre perfiles ----------------------------------------------------

    def _al_clic_tarjeta(self, archivo: str):
        if self._operando or not archivo:
            return
        estado = self._ultimo_estado or {}
        if estado.get("perfil_activo") == archivo and estado.get("eq_encendido"):
            self.mostrar_estado(f"Ya está activo «{self._nombre_perfil(archivo)}».", "info")
            return
        self._operando = True
        self._establecer_tarjetas_habilitadas(False)
        try:
            self._aplicar_con_confirmacion(archivo)
        finally:
            self._operando = False
            self._establecer_tarjetas_habilitadas(True)

    def _establecer_tarjetas_habilitadas(self, habilitadas: bool):
        for tarjeta in self._tarjetas.values():
            tarjeta.setEnabled(habilitadas)

    def _resolver_salida_invalida(self, resultado) -> bool:
        """Ofrece re-apuntar o aplicar global ante `salida_invalida` (M1).

        Devuelve True si la situación quedó resuelta y se puede reintentar.
        """
        opcion = dialogos.preguntar_salida_invalida(self, resultado.mensaje)
        if opcion == "reapuntar":
            nuevo = servicio.reapuntar_salida(self._rutas)
        elif opcion == "global":
            nuevo = servicio.olvidar_salida(self._rutas)
        else:
            return False
        if not nuevo.ok:
            self.mostrar_estado(nuevo.mensaje or "No se pudo cambiar la salida.", "error")
            return False
        return True

    def _con_confirmaciones(self, repetir):
        """Ejecuta `repetir(forzar)` resolviendo las confirmaciones pendientes.

        - `salida_invalida` (M1): diálogo para re-apuntar o aplicar global, y
          se reintenta.
        - `config_modificado`: aviso de 5.1; si el usuario acepta, se reintenta
          con `forzar=True`.

        Devuelve el último `Resultado` (ok, error o confirmación cancelada).
        """
        forzar = False
        while True:
            resultado = repetir(forzar)
            if resultado.codigo != "requiere_confirmacion":
                return resultado
            motivo = (resultado.datos or {}).get("motivo")
            if motivo == "salida_invalida":
                if not self._resolver_salida_invalida(resultado):
                    return resultado
                forzar = False
                continue
            if not dialogos.confirmar_modificacion_externa(self, resultado.mensaje):
                return resultado
            forzar = True

    def _aplicar_con_confirmacion(self, archivo, mensaje_ok=None) -> bool:
        """Aplica `archivo`; ante confirmaciones avisa y reintenta.

        Devuelve True si el perfil quedó aplicado. Todas las acciones que
        escriben `config.txt` pasan por este helper (ESPECIFICACION 10).
        """
        resultado = self._con_confirmaciones(
            lambda forzar: servicio.aplicar_perfil(self._rutas, archivo, forzar=forzar)
        )
        if resultado.ok:
            self.refrescar()
            if mensaje_ok is None:
                mensaje_ok = self._mensaje_aplicado(archivo)
            self.mostrar_estado(mensaje_ok, "ok")
            return True
        self.refrescar()
        self.mostrar_estado(
            resultado.mensaje or "No se pudo aplicar el perfil.", "error"
        )
        return False

    def _al_comprometer_volumen(self, valor):
        """Escribe el volumen extra al soltar/tras la pausa (M9, nunca al arrastrar)."""
        if self._operando:
            return
        self._operando = True
        try:
            resultado = self._con_confirmaciones(
                lambda forzar: servicio.volumen(self._rutas, valor, forzar=forzar)
            )
            self.refrescar()
            if resultado.ok:
                self.mostrar_estado(f"Volumen extra: +{float(valor):.1f} dB", "ok")
            else:
                self.mostrar_estado(
                    resultado.mensaje or "No se pudo cambiar el volumen.", "error"
                )
        finally:
            self._operando = False

    def _mensaje_aplicado(self, archivo) -> str:
        """«Perfil «X» aplicado» y, si se conoce, la salida actual."""
        nombre = self._nombre_perfil(archivo)
        salida = self._nombre_salida_actual()
        if salida:
            return f"Perfil «{nombre}» aplicado · Salida: {salida}"
        return f"Perfil «{nombre}» aplicado."

    def _al_menu_contextual(self, archivo, punto):
        """Menú de una tarjeta: «Editar» y, si es importado, «Eliminar»."""
        if self._operando or not archivo:
            return
        menu = QMenu(self)
        accion_editar = menu.addAction("Editar")
        accion_editar.triggered.connect(lambda _=False: self._accion_editar(archivo))
        if self._es_importado(archivo):
            menu.addSeparator()
            accion_eliminar = menu.addAction("Eliminar")
            accion_eliminar.triggered.connect(
                lambda _=False: self._accion_eliminar(archivo)
            )
        menu.exec(punto)

    # -- arrastrar y soltar -----------------------------------------------------------

    def _archivos_txt_de_mime(self, mime) -> list:
        rutas = []
        if mime is not None and mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile():
                    ruta = url.toLocalFile()
                    if ruta.lower().endswith(".txt"):
                        rutas.append(ruta)
        return rutas

    def dragEnterEvent(self, evento):
        if self._archivos_txt_de_mime(evento.mimeData()):
            evento.acceptProposedAction()
        else:
            evento.ignore()

    def dropEvent(self, evento):
        """Con uno o varios `.txt`, importa el primero; sin ninguno, lo indica."""
        rutas = self._archivos_txt_de_mime(evento.mimeData())
        if rutas:
            self._importar_desde(rutas[0])
            evento.acceptProposedAction()
        else:
            self.mostrar_estado(
                "Soltá un archivo .txt de Equalizer APO o AutoEq", "aviso"
            )
            evento.ignore()

    def _al_cambiar_eq(self, encendido: bool):
        if self._operando:
            return
        self._operando = True
        self._switch.setEnabled(False)
        try:
            resultado = (
                servicio.encender_eq(self._rutas)
                if encendido
                else servicio.apagar_eq(self._rutas)
            )
            if resultado.codigo == "requiere_confirmacion":
                if dialogos.confirmar_modificacion_externa(self, resultado.mensaje):
                    resultado = (
                        servicio.encender_eq(self._rutas, forzar=True)
                        if encendido
                        else servicio.apagar_eq(self._rutas, forzar=True)
                    )
                else:
                    self._switch.blockSignals(True)
                    self._switch.setChecked(not encendido)
                    self._switch.blockSignals(False)
                    return
            self.refrescar()
            if resultado.ok:
                nombre = self._nombre_perfil(self._ultimo_estado.get("perfil_activo"))
                if encendido:
                    self.mostrar_estado(f"EQ encendido · Perfil «{nombre}».", "ok")
                else:
                    self.mostrar_estado("EQ apagado · Perfil «Plano».", "ok")
            else:
                self.mostrar_estado(
                    resultado.mensaje or "No se pudo cambiar el EQ.", "error"
                )
        finally:
            self._operando = False
            self._switch.setEnabled(True)

    # -- salida de audio -------------------------------------------------------------

    def _al_cambiar_salida(self, indice: int):
        if indice < 0 or self._operando:
            return
        if self._demo:
            self.refrescar()
            self.mostrar_estado("Demo: no cambia la salida de Windows.", "aviso")
            return
        guid = self._combo_salidas.itemData(indice)
        nombre = self._nombres_salidas.get(guid, "")
        self._operando = True
        self._combo_salidas.setEnabled(False)
        try:
            resultado = servicio.elegir_salida(self._rutas, guid)
        finally:
            self._combo_salidas.setEnabled(True)
            self._operando = False
        self.refrescar()  # revierte la selección si la operación falló
        if resultado.ok:
            self.mostrar_estado(f"Salida cambiada a {nombre}.", "ok")
        else:
            self.mostrar_estado(
                resultado.mensaje or "No se pudo cambiar la salida.", "error"
            )

    def _al_abrir_selector(self):
        info_apo = servicio.obtener_info_apo()
        install_dir = info_apo.get("install_dir")
        if not install_dir:
            self.mostrar_estado(
                "No se encontró la carpeta de instalación de Equalizer APO.", "error"
            )
            return
        # 7.3: el selector se abre con su carpeta de instalación como cwd.
        if not instalacion.abrir_selector_official(install_dir):
            self.mostrar_estado(
                "No se encontró el selector de dispositivos de Equalizer APO.", "error"
            )
            return
        self.mostrar_estado(
            "Selector de Equalizer APO abierto. Marcá la salida y cerralo.", "ok"
        )

    # -- asistente de configuración ----------------------------------------------------

    def _al_instalar(self):
        self._abrir_asistente(resumen=False)

    def _al_activar_aqui(self):
        self._abrir_asistente(resumen=True)

    def _abrir_asistente(self, resumen: bool = False):
        asistente = AsistenteConfiguracion(self._rutas, demo=self._demo, parent=self)
        asistente.configuracion_completada.connect(self._al_configuracion_completada)
        if resumen:
            asistente.ir_a_resumen()
        asistente.exec()

    def _al_configuracion_completada(self):
        """El asistente terminó la configuración de primer uso (8.3/7.3)."""
        self.refrescar()
        self.mostrar_estado(
            "Equipo configurado. El perfil «Juego» quedó aplicado.", "ok"
        )

    # -- ajustes de la ventana -------------------------------------------------

    def _abrir_ajustes(self):
        """Abre el diálogo de ajustes (botón de engranaje)."""
        actual = self._al_cerrar_opcion()
        dialogo = dialogos.DialogoAjustes(self, actual)
        if dialogo.exec() != QDialog.Accepted:
            return
        valor = dialogo.valor()
        try:
            estado = servicio.obtener_estado(self._rutas)
            estado["al_cerrar"] = valor
            estado_app.guardar_estado(self._rutas, estado)
        except Exception as error:
            self.mostrar_estado(f"No se pudo guardar el ajuste: {error}", "error")
            return
        self.mostrar_estado(
            "Al cerrar la ventana: " + ("salir" if valor == "salir" else "bandeja"),
            "ok",
        )

    def _al_cerrar_opcion(self) -> str:
        """Lee la opción «Al cerrar la ventana» desde el estado de la app."""
        try:
            estado = servicio.obtener_estado(self._rutas)
            valor = (estado or {}).get("al_cerrar", "bandeja")
        except Exception:
            return "bandeja"
        return valor if valor in ("bandeja", "salir") else "bandeja"

    def abrir_asistente_si_corresponde(self):
        """Modo real: abre el asistente si falta APO, activación o primer uso."""
        if self._demo:
            return
        try:
            info_apo = servicio.obtener_info_apo()
        except Exception:
            info_apo = {"instalado": False}
        estado = self._ultimo_estado or {}
        falta = not info_apo.get("instalado") or not estado.get(
            "primer_uso_completo", False
        )
        if not falta:
            try:
                salidas = servicio.listar_salidas(self._rutas)
            except Exception:
                salidas = []
            guia = estado.get("salida")
            salida = None
            for candidato in salidas:
                if guia is not None and candidato.guid == guia:
                    salida = candidato
                    break
            if salida is None:
                for candidato in salidas:
                    if candidato.es_predeterminada:
                        salida = candidato
                        break
            if salida is None and salidas:
                salida = salidas[0]
            if salida is not None and not salida.tiene_apo:
                falta = True
        if falta:
            self._abrir_asistente(resumen=False)

    def comprobar_arranque(self):
        """Chequeos al abrir la app (7.3/8.3).

        Retoma un reinicio pendiente («Más tarde») comprobando que APO esté
        activo en la salida guardada, y si no falta nada de eso abre el
        asistente de primer uso cuando hace falta.
        """
        if self._demo:
            return
        if self._comprobar_reinicio_pendiente():
            return
        self.abrir_asistente_si_corresponde()

    def _comprobar_reinicio_pendiente(self) -> bool:
        """Atiende un reinicio pendiente; devuelve True si lo hizo.

        Solo lectura: comprueba vía la fachada si APO quedó activo en la salida
        guardada. Si ya está activo, limpia el aviso y lo muestra; si falta,
        guía al usuario (7.3) y «Reiniciar ahora» programa el RunOnce antes de
        reiniciar.
        """
        try:
            info = servicio.comprobar_reinicio_pendiente(self._rutas)
        except Exception:
            return False
        if not info.get("pendiente"):
            return False
        if info.get("activo"):
            servicio.marcar_reinicio_pendiente(self._rutas, False)
            salida = info.get("salida")
            nombre = salida.nombre if salida is not None else "la salida elegida"
            self.refrescar()
            self.mostrar_estado(f"El EQ quedó activo en {nombre}.", "ok")
            return True
        respuesta = QMessageBox.question(
            self,
            "Reinicio pendiente",
            "Falta reiniciar para que el EQ quede activo. ¿Reiniciás ahora?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if respuesta == QMessageBox.Yes:
            instalacion.programar_reinicio()
            instalacion.reiniciar_sistema()
        return True

    # -- atajos globales -----------------------------------------------------------------

    def _conectar_atajos(self):
        if self._gestor_atajos is None:
            return
        self._gestor_atajos.activarEq.connect(self._atajo_activar)
        self._gestor_atajos.alternarEq.connect(self._atajo_alternar)
        self._gestor_atajos.siguientePerfil.connect(self._atajo_siguiente)

    def _hay_dialogo_modal(self) -> bool:
        return QApplication.activeModalWidget() is not None

    def _escribe_en_campo(self) -> bool:
        foco = QApplication.focusWidget()
        return isinstance(foco, (QLineEdit, QTextEdit, QPlainTextEdit))

    def _atajo_activar(self):
        if self._hay_dialogo_modal() or self._escribe_en_campo() or self._operando:
            return
        estado = self._ultimo_estado or {}
        if not estado.get("eq_encendido"):
            self._al_cambiar_eq(True)
            return
        perfil = estado.get("perfil_activo")
        if perfil and perfil != _PLANO and perfil in self._tarjetas:
            self._al_clic_tarjeta(perfil)
        else:
            self._al_cambiar_eq(True)

    def _atajo_alternar(self):
        if self._hay_dialogo_modal() or self._operando:
            return
        estado = self._ultimo_estado or {}
        self._al_cambiar_eq(not estado.get("eq_encendido"))

    def _atajo_siguiente(self):
        if self._hay_dialogo_modal() or self._escribe_en_campo() or self._operando:
            return
        resultado = servicio.siguiente_perfil(self._rutas)
        if resultado.codigo == "requiere_confirmacion":
            if dialogos.confirmar_modificacion_externa(self, resultado.mensaje):
                resultado = servicio.siguiente_perfil(self._rutas, forzar=True)
            else:
                return
        if resultado.ok:
            self.refrescar()
            archivo = (resultado.datos or {}).get("perfil") or self._ultimo_estado.get(
                "perfil_activo"
            )
            self.mostrar_estado(f"Perfil «{self._nombre_perfil(archivo)}» aplicado.", "ok")
        else:
            self.refrescar()
            self.mostrar_estado(
                resultado.mensaje or "No se pudo cambiar de perfil.", "error"
            )

    # -- bandeja del sistema (M10) -------------------------------------------------------

    def _crear_bandeja(self):
        """Crea la bandeja solo si el sistema la ofrece (nunca en modo demo)."""
        if self._demo or not bandeja_disponible():
            return None
        bandeja = Bandeja(self, icono=icono_bandeja())
        bandeja.iniciar()
        return bandeja

    def mostrar_ventana(self):
        """Muestra y trae al frente la ventana (desde la bandeja o 2.ª instancia)."""
        self.setWindowState((self.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
        self.show()
        self.raise_()
        self.activateWindow()

    def aplicar_desde_bandeja(self, archivo):
        """Aplica un perfil desde la bandeja sin resolver confirmaciones ahí.

        Pasa por `servicio.aplicar_perfil`; si pide confirmación, muestra la
        ventana principal y delega el flujo normal en `_al_clic_tarjeta`.
        """
        if self._operando or not archivo:
            return
        estado = self._ultimo_estado or {}
        if estado.get("perfil_activo") == archivo and estado.get("eq_encendido"):
            return
        self._operando = True
        try:
            resultado = servicio.aplicar_perfil(self._rutas, archivo)
        finally:
            self._operando = False
        if resultado.codigo == "requiere_confirmacion":
            self.mostrar_ventana()
            self._al_clic_tarjeta(archivo)
            return
        self.refrescar()
        if resultado.ok:
            self.mostrar_estado(self._mensaje_aplicado(archivo), "ok")
        else:
            self.mostrar_estado(
                resultado.mensaje or "No se pudo aplicar el perfil.", "error"
            )

    def cambiar_eq_desde_bandeja(self, encendido: bool):
        """Enciende/apaga el EQ desde la bandeja; ante confirmación abre la ventana."""
        if self._operando:
            return
        encendido = bool(encendido)
        estado = self._ultimo_estado or {}
        if bool(estado.get("eq_encendido")) == encendido:
            return
        self._operando = True
        try:
            resultado = (
                servicio.encender_eq(self._rutas)
                if encendido
                else servicio.apagar_eq(self._rutas)
            )
        finally:
            self._operando = False
        if resultado.codigo == "requiere_confirmacion":
            self.mostrar_ventana()
            self._switch.blockSignals(True)
            self._switch.setChecked(encendido)
            self._switch.blockSignals(False)
            self._al_cambiar_eq(encendido)
            return
        self.refrescar()
        if resultado.ok:
            nombre = self._nombre_perfil(self._ultimo_estado.get("perfil_activo"))
            if encendido:
                self.mostrar_estado(f"EQ encendido · Perfil «{nombre}».", "ok")
            else:
                self.mostrar_estado("EQ apagado · Perfil «Plano».", "ok")
        else:
            self.mostrar_estado(
                resultado.mensaje or "No se pudo cambiar el EQ.", "error"
            )

    def salir(self):
        """Cierra del todo: quita bandeja, libera atajos y termina la app."""
        self._saliendo = True
        if self._bandeja is not None:
            self._bandeja.detener()
        if self._gestor_atajos is not None:
            self._gestor_atajos.detener()
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def closeEvent(self, evento):
        if not self._saliendo and self._al_cerrar_opcion() == "salir":
            # Opción «salir»: cerrar la ventana termina la app completa.
            self._saliendo = True
            if self._bandeja is not None:
                self._bandeja.detener()
            if self._gestor_atajos is not None:
                self._gestor_atajos.detener()
            app = QApplication.instance()
            if app is not None:
                app.quit()
            return
        if self._bandeja is not None and self._bandeja.activa and not self._saliendo:
            evento.ignore()
            self.hide()
            self._bandeja.avisar_primera_vez()
            return
        if self._gestor_atajos is not None:
            self._gestor_atajos.detener()
        if self._bandeja is not None:
            self._bandeja.detener()
        super().closeEvent(evento)
