"""Diálogos reutilizables de WZ Switch (ESPECIFICACION 8.4 y PROMPTS 03 §2).

Todos en español, con el tema oscuro heredado del QSS y el botón principal a
la derecha. Ninguno escribe archivos ni toca el registro: solo muestran
información y devuelven la decisión del usuario. La escritura la hace
`wzswitch.servicio`.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from . import cursor

_AMBAR = "#ffb020"
_SECUNDARIO = "#a0a0ab"


def _etiqueta_ayuda(texto: str) -> QLabel:
    """Leyenda chica y secundaria (ayuda, notas de volumen)."""
    etiqueta = QLabel(texto)
    etiqueta.setWordWrap(True)
    etiqueta.setStyleSheet(f"color: {_SECUNDARIO}; font-size: 12px;")
    return etiqueta


class DialogoImportar(QDialog):
    """Diálogo de importación: modelo de audífonos y ajuste de preamp.

    Se abre con los `datos` ya validados de `previsualizar_importacion`. No
    importa nada por sí mismo: tras aceptar expone `modelo` (str | None) y
    `aplicar_preamp` (bool). Si no hay propuesta de preamp, `aplicar_preamp`
    queda en False y quien llama pasa `"mantener"`.
    """

    def __init__(self, parent, datos: dict):
        super().__init__(parent)
        self._datos = datos or {}
        self.modelo = None
        self.aplicar_preamp = False
        self._radio_recomendado = None
        self._construir()
        cursor.configurar_cursors()

    def _construir(self):
        self.setWindowTitle("Importar perfil")
        self.setMinimumWidth(440)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(20, 20, 20, 20)
        raiz.setSpacing(10)

        nombre = str(self._datos.get("nombre_original") or "")
        filtros = self._datos.get("filtros_validos", 0)

        encabezado = QLabel(nombre)
        encabezado.setWordWrap(True)
        encabezado.setStyleSheet("font-size: 15px; font-weight: 600;")
        raiz.addWidget(encabezado)

        raiz.addWidget(_etiqueta_ayuda(f"{filtros} filtros válidos"))

        for aviso in self._avisos_ambar():
            etiqueta = QLabel(aviso)
            etiqueta.setWordWrap(True)
            etiqueta.setStyleSheet(f"color: {_AMBAR};")
            raiz.addWidget(etiqueta)

        raiz.addSpacing(4)

        # Campo del modelo de audífonos (opcional).
        etiqueta_modelo = QLabel("¿Para qué audífonos es? (opcional)")
        etiqueta_modelo.setObjectName("etiquetaCampo")
        raiz.addWidget(etiqueta_modelo)
        # Precargado con el nombre del archivo original (editable y borrable).
        self._campo_modelo = QLineEdit(nombre)
        self._campo_modelo.setPlaceholderText("Ej.: Sennheiser HD 560S")
        raiz.addWidget(self._campo_modelo)
        raiz.addWidget(_etiqueta_ayuda("Se muestra en la tarjeta del perfil"))

        raiz.addSpacing(4)
        raiz.addLayout(self._seccion_volumen())

        raiz.addStretch(1)
        raiz.addLayout(self._fila_botones())

    def _avisos_ambar(self) -> list:
        """Lista corta de advertencias en ámbar (ESPECIFICACION 8.4)."""
        avisos = []
        lineas_invalidas = self._datos.get("lineas_invalidas") or []
        if lineas_invalidas:
            avisos.append(f"Se ignoraron {len(lineas_invalidas)} líneas no válidas.")
        advertencias = self._datos.get("advertencias") or []
        if any("no entra en el cálculo" in str(a) for a in advertencias):
            avisos.append(
                "Se ignoran filtros que no son PK/LS/HS para el ajuste de volumen."
            )
        if any("Device:" in str(a) for a in advertencias):
            avisos.append(
                "Se quitarán las líneas «Device:» al importar: el perfil no debe "
                "apuntar a la salida de otra PC."
            )
        return avisos

    def _seccion_volumen(self) -> QVBoxLayout:
        propuesta = self._datos.get("propuesta")
        preamp_actual = self._datos.get("preamp_actual")
        columna = QVBoxLayout()
        columna.setSpacing(8)

        if propuesta is None:
            if preamp_actual is not None:
                texto = "El volumen (preamp) ya está bien."
            else:
                texto = "Este perfil no necesita ajuste de volumen."
            columna.addWidget(_etiqueta_ayuda(texto))
            return columna

        titulo = QLabel("Ajuste de volumen (preamp)")
        titulo.setStyleSheet("font-size: 14px; font-weight: 600;")
        columna.addWidget(titulo)

        explicacion = (
            "Tus filtros suben algunas frecuencias. Para que no distorsione, "
            f"el volumen general debería bajar a {propuesta:.1f} dB."
        )
        if preamp_actual is not None:
            explicacion += f" Ahora tiene {preamp_actual:.1f} dB, que no alcanza."
        else:
            explicacion += " Ahora no tiene."
        etiqueta_explicacion = QLabel(explicacion)
        etiqueta_explicacion.setWordWrap(True)
        columna.addWidget(etiqueta_explicacion)

        self._radio_recomendado = QRadioButton(
            f"Aplicar el ajuste recomendado (Preamp: {propuesta:.1f} dB)"
        )
        self._radio_recomendado.setChecked(True)
        radio_mantener = QRadioButton("Dejarlo como está (puede distorsionar)")
        grupo = QButtonGroup(self)
        grupo.addButton(self._radio_recomendado)
        grupo.addButton(radio_mantener)
        columna.addWidget(self._radio_recomendado)
        columna.addWidget(radio_mantener)
        return columna

    def _fila_botones(self) -> QHBoxLayout:
        fila = QHBoxLayout()
        fila.addStretch(1)
        boton_cancelar = QPushButton("Cancelar")
        boton_importar = QPushButton("Importar")
        boton_importar.setDefault(True)
        boton_cancelar.clicked.connect(self.reject)
        boton_importar.clicked.connect(self._aceptar)
        fila.addWidget(boton_cancelar)
        fila.addWidget(boton_importar)
        return fila

    def _aceptar(self):
        texto = self._campo_modelo.text().strip()
        self.modelo = texto if texto else None
        if self._radio_recomendado is not None:
            self.aplicar_preamp = self._radio_recomendado.isChecked()
        else:
            self.aplicar_preamp = False
        self.accept()


class DialogoAjustes(QDialog):
    """Ajustes de la ventana: opción «Al cerrar la ventana».

    Opciones: `bandeja` (por defecto; ocultar la ventana) o `salir` (terminar
    la app). La elección se persiste en el estado de la app (`estado.json`),
    nunca en `config.txt` de Equalizer APO.
    """

    def __init__(self, parent, al_cerrar: str = "bandeja"):
        super().__init__(parent)
        self.setWindowTitle("Ajustes")
        # Diálogo ampliable (se puede maximizar).
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint)
        self._combo = QComboBox()
        self._combo.addItem("Ocultar la ventana (bandeja)", "bandeja")
        self._combo.addItem("Salir (cerrar la aplicación)", "salir")
        indice = 1 if al_cerrar == "salir" else 0
        self._combo.setCurrentIndex(indice)
        self._combo.setToolTip("Qué hace el botón de cerrar de la ventana")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        layout.addWidget(QLabel("Al cerrar la ventana:"))
        layout.addWidget(self._combo)
        fila = QHBoxLayout()
        fila.addStretch(1)
        boton_cancelar = QPushButton("Cancelar")
        boton_cancelar.clicked.connect(self.reject)
        boton_aceptar = QPushButton("Aceptar")
        boton_aceptar.setDefault(True)
        boton_aceptar.clicked.connect(self.accept)
        fila.addWidget(boton_cancelar)
        fila.addWidget(boton_aceptar)
        layout.addLayout(fila)
        cursor.configurar_cursors()

    def valor(self) -> str:
        """La opción elegida: `"bandeja"` o `"salir"`."""
        return self._combo.currentData()


def mostrar_diagnostico(parent, diagnostico: dict) -> None:
    """M6: muestra el diagnóstico chequeo por chequeo (solo lectura)."""
    cuadro = QMessageBox(parent)
    cuadro.setWindowTitle("Verificar instalación")
    problemas = diagnostico.get("problemas", 0)
    avisos = diagnostico.get("avisos", 0)
    if problemas:
        cuadro.setIcon(QMessageBox.Warning)
        cuadro.setText(f"Se encontraron {problemas} problema(s).")
    elif avisos:
        cuadro.setIcon(QMessageBox.Information)
        cuadro.setText(f"Todo funciona, con {avisos} aviso(s).")
    else:
        cuadro.setIcon(QMessageBox.Information)
        cuadro.setText("Todo en orden.")
    marcas = {"ok": "✓", "aviso": "!", "error": "✗"}
    lineas = [
        f"{marcas.get(c.get('estado'), '·')} {c.get('titulo')}: {c.get('detalle')}"
        for c in diagnostico.get("chequeos") or []
    ]
    cuadro.setInformativeText("\n".join(lineas))
    cuadro.setStandardButtons(QMessageBox.Ok)
    cursor.configurar_cursors()
    cuadro.exec()


def mostrar_error_importacion(parent, mensaje: str) -> None:
    """Error de importación: explica el motivo sin volcar trazas (§8.4)."""
    cuadro = QMessageBox(parent)
    cuadro.setIcon(QMessageBox.Warning)
    cuadro.setWindowTitle("No se pudo importar el perfil")
    cuadro.setText(mensaje)
    cuadro.setStandardButtons(QMessageBox.Ok)
    cursor.configurar_cursors()
    cuadro.exec()


def confirmar_modificacion_externa(parent, mensaje: str) -> bool:
    """Aviso unificado de 'otro programa cambió config.txt' (ESPECIFICACION 10).

    Botones `Guardar copia y continuar` (aceptar, por defecto) y `Cancelar`.
    Devuelve True solo si el usuario acepta continuar.
    """
    cuadro = QMessageBox(parent)
    cuadro.setIcon(QMessageBox.Warning)
    cuadro.setWindowTitle("Otro programa cambió config.txt")
    cuadro.setText(mensaje)
    cuadro.setStandardButtons(QMessageBox.NoButton)
    # No usar `cuadro.button(RejectRole)`: en PySide6 lanza TypeError
    # (RejectRole es ButtonRole, no StandardButton); se guarda el botón.
    boton_cancelar = cuadro.addButton("Cancelar", QMessageBox.RejectRole)
    boton_continuar = cuadro.addButton(
        "Guardar copia y continuar", QMessageBox.AcceptRole
    )
    cuadro.setDefaultButton(boton_continuar)
    boton_continuar.clicked.connect(cuadro.accept)
    boton_cancelar.clicked.connect(cuadro.reject)
    cursor.configurar_cursors()
    resultado = cuadro.exec()
    return resultado == QMessageBox.Accepted


def confirmar_eliminar(parent, nombre: str) -> bool:
    """Confirmación de eliminación de un perfil importado (ESPECIFICACION 6).

    `Cancelar` es el botón por defecto para evitar borrar por accidente.
    Devuelve True solo si el usuario elige `Eliminar`.
    """
    cuadro = QMessageBox(parent)
    cuadro.setIcon(QMessageBox.Warning)
    cuadro.setWindowTitle("Eliminar perfil")
    cuadro.setText(
        f"¿Eliminar el perfil «{nombre}»? Dejará de estar en la lista. "
        "Si lo estabas usando, se activa Plano. El archivo se guarda en la "
        "papelera de WZ Switch."
    )
    cuadro.setStandardButtons(QMessageBox.NoButton)
    # Igual que arriba: se guarda el botón devuelto por `addButton`, porque
    # `cuadro.button(RejectRole)` lanza TypeError en PySide6.
    boton_cancelar = cuadro.addButton("Cancelar", QMessageBox.RejectRole)
    boton_eliminar = cuadro.addButton("Eliminar", QMessageBox.AcceptRole)
    cuadro.setDefaultButton(boton_cancelar)
    boton_eliminar.clicked.connect(cuadro.accept)
    boton_cancelar.clicked.connect(cuadro.reject)
    cursor.configurar_cursors()
    resultado = cuadro.exec()
    return resultado == QMessageBox.Accepted


def preguntar_aplicar_ahora(parent, nombre: str) -> bool:
    """«¿Aplicar «X» ahora?» tras importar un perfil (PROMPTS 03 §3.2 paso 5).

    Botones `Aplicar` (por defecto) y `No ahora`. Devuelve True solo si el
    usuario elige aplicar; quien llama pasa por el flujo común de aplicación,
    que avisa si `config.txt` fue modificado por fuera.
    """
    cuadro = QMessageBox(parent)
    cuadro.setIcon(QMessageBox.Information)
    cuadro.setWindowTitle("Perfil importado")
    cuadro.setText(f"¿Aplicar «{nombre}» ahora?")
    cuadro.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
    cuadro.button(QMessageBox.Ok).setText("Aplicar")
    cuadro.button(QMessageBox.Cancel).setText("No ahora")
    cuadro.setDefaultButton(QMessageBox.Ok)
    cursor.configurar_cursors()
    return cuadro.exec() == QMessageBox.Ok


def preguntar_salida_invalida(parent, mensaje: str) -> str:
    """La salida guardada ya no está: qué hacer (M1, ESPECIFICACION 5.1).

    Devuelve `"reapuntar"` (usar la salida actual), `"global"` (olvidar la
    salida elegida) o `"cancelar"`.
    """
    cuadro = QMessageBox(parent)
    cuadro.setIcon(QMessageBox.Warning)
    cuadro.setWindowTitle("Tus audífonos no están conectados")
    cuadro.setText(
        mensaje
        + " Podés re-apuntar a la salida actual o aplicar el EQ a todas las salidas."
    )
    cuadro.setStandardButtons(QMessageBox.NoButton)
    boton_cancelar = cuadro.addButton("Cancelar", QMessageBox.RejectRole)
    boton_global = cuadro.addButton("Aplicar global", QMessageBox.DestructiveRole)
    boton_reapuntar = cuadro.addButton(
        "Re-apuntar a la salida actual", QMessageBox.AcceptRole
    )
    cuadro.setDefaultButton(boton_reapuntar)
    boton_reapuntar.clicked.connect(cuadro.accept)
    boton_global.clicked.connect(cuadro.accept)
    boton_cancelar.clicked.connect(cuadro.reject)
    cursor.configurar_cursors()
    if cuadro.exec() != QMessageBox.Accepted:
        return "cancelar"
    elegido = cuadro.clickedButton()
    if elegido is boton_global:
        return "global"
    if elegido is boton_reapuntar:
        return "reapuntar"
    return "cancelar"