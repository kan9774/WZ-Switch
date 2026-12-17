"""Atajos globales de Windows para WZ Switch (ESPECIFICACION 5.4).

Registra `Ctrl+Alt+A`, `Ctrl+Alt+B` y `Ctrl+Alt+N` con `RegisterHotKey` y
recibe los `WM_HOTKEY` con un `QAbstractNativeEventFilter`. Si otro programa
ya tiene tomado un atajo, no es fatal: se registra el resto y `iniciar()`
devuelve las etiquetas fallidas para que la ventana avise una vez.
"""

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Signal

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000

_ID_ACTIVAR = 0xB001
_ID_ALTERNAR = 0xB002
_ID_SIGUIENTE = 0xB003

# (id, etiqueta visible, código de tecla virtual)
ATAJOS = (
    (_ID_ACTIVAR, "Ctrl+Alt+A", 0x41),
    (_ID_ALTERNAR, "Ctrl+Alt+B", 0x42),
    (_ID_SIGUIENTE, "Ctrl+Alt+N", 0x4E),
)


def _user32():
    user32 = ctypes.windll.user32
    user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_uint, ctypes.c_uint)
    user32.RegisterHotKey.restype = wintypes.BOOL
    user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
    user32.UnregisterHotKey.restype = wintypes.BOOL
    return user32


class _FiltroNativo(QAbstractNativeEventFilter):
    """Traduce los `WM_HOTKEY` de Windows en señales del gestor."""

    def __init__(self, gestor):
        super().__init__()
        self._gestor = gestor

    def nativeEventFilter(self, eventType, message):
        if sys.platform != "win32":
            return False
        try:
            msg = wintypes.MSG.from_address(int(message))
        except (TypeError, ValueError, OSError):
            return False
        if msg.message == WM_HOTKEY:
            self._gestor._recibir_hotkey(int(msg.wParam))
            return True
        return False


class GestorAtajos(QObject):
    """Atajos globales; las señales las conecta la ventana principal."""

    activarEq = Signal()
    alternarEq = Signal()
    siguientePerfil = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._filtro = _FiltroNativo(self)
        self._registrados = []  # lista de (id, etiqueta) registrados con éxito
        self._ventana = None

    def iniciar(self, ventana=None):
        """Registra los tres atajos; devuelve las etiquetas que fallaron."""
        self._ventana = ventana
        if sys.platform != "win32":
            return [etiqueta for _, etiqueta, _ in ATAJOS]
        user32 = _user32()
        app = QCoreApplication.instance()
        if app is not None:
            app.installNativeEventFilter(self._filtro)
        fallidos = []
        for id_, etiqueta, vk in ATAJOS:
            if user32.RegisterHotKey(None, id_, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, vk):
                self._registrados.append((id_, etiqueta))
            else:
                fallidos.append(etiqueta)
        return fallidos

    def detener(self):
        """Libera los atajos y quita el filtro nativo (al cerrar la ventana)."""
        if sys.platform != "win32":
            return
        user32 = _user32()
        for id_, _ in self._registrados:
            user32.UnregisterHotKey(None, id_)
        self._registrados.clear()
        app = QCoreApplication.instance()
        if app is not None:
            app.removeNativeEventFilter(self._filtro)

    def _recibir_hotkey(self, hotkey_id):
        if hotkey_id == _ID_ACTIVAR:
            self.activarEq.emit()
        elif hotkey_id == _ID_ALTERNAR:
            self.alternarEq.emit()
        elif hotkey_id == _ID_SIGUIENTE:
            self.siguientePerfil.emit()