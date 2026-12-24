"""Rutas de Equalizer APO y de los datos de la app, con overrides de prueba."""

import os
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

CLAVE_APO = r"SOFTWARE\EqualizerAPO"
CLAVE_UNINSTALL_APO = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\EqualizerAPO"
CLAVE_UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"


def _vista64():
    import winreg

    return winreg.KEY_READ | winreg.KEY_WOW64_64KEY


def directorio_recursos() -> Path:
    """Raíz de los recursos de la app, en desarrollo o dentro del `.exe`.

    En PyInstaller los datos incluidos se extraen en `sys._MEIPASS`; en
    desarrollo la raíz es la carpeta del proyecto (donde viven `recursos\\` y
    `vendor\\`). Es la única implementación que usan UI, bandeja e instalación.
    """
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", None)
        if base:
            return Path(base)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def ruta_recurso(*partes) -> Path | None:
    """Devuelve la ruta del recurso si existe, o `None` si no está."""
    candidato = directorio_recursos().joinpath(*partes)
    return candidato if candidato.exists() else None


def detectar_apo() -> dict:
    """Detecta Equalizer APO leyendo SOLO el registro (vista 64 bits).

    Devuelve `{"instalado": bool, "install_dir": str|None,
    "config_dir": str|None, "version": str|None, "uninstall_string": str|None}`.
    Si no hay clave, no adivina.
    """
    resultado = {
        "instalado": False,
        "install_dir": None,
        "config_dir": None,
        "version": None,
        "uninstall_string": None,
    }
    if sys.platform != "win32":
        return resultado
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, CLAVE_APO, 0, _vista64()) as clave:
            install_dir, _ = winreg.QueryValueEx(clave, "InstallPath")
            config_dir, _ = winreg.QueryValueEx(clave, "ConfigPath")
            resultado["instalado"] = True
            resultado["install_dir"] = str(install_dir)
            resultado["config_dir"] = str(config_dir)
    except OSError:
        pass

    version = None
    uninstall_string = None
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, CLAVE_UNINSTALL_APO, 0, _vista64()) as clave:
            version, _ = winreg.QueryValueEx(clave, "DisplayVersion")
            try:
                uninstall_string, _ = winreg.QueryValueEx(clave, "UninstallString")
            except OSError:
                uninstall_string = None
    except OSError:
        # Alternativa: buscar la subclave con DisplayName == "Equalizer APO".
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, CLAVE_UNINSTALL, 0, _vista64()) as base:
                cantidad = winreg.QueryInfoKey(base)[0]
                for i in range(cantidad):
                    subnombre = winreg.EnumKey(base, i)
                    try:
                        with winreg.OpenKey(base, subnombre, 0, _vista64()) as sub:
                            nombre, _ = winreg.QueryValueEx(sub, "DisplayName")
                            if str(nombre).strip().lower() == "equalizer apo":
                                version, _ = winreg.QueryValueEx(sub, "DisplayVersion")
                                try:
                                    uninstall_string, _ = winreg.QueryValueEx(sub, "UninstallString")
                                except OSError:
                                    uninstall_string = None
                                break
                    except OSError:
                        continue
        except OSError:
            pass
    resultado["version"] = str(version) if version else None
    resultado["uninstall_string"] = str(uninstall_string) if uninstall_string else None
    return resultado


@dataclass
class Rutas:
    """Rutas resueltas de la app y de la configuración de APO."""

    install_dir: str | None
    config_dir: str | None
    perfiles_dir: Path | None
    config_txt: Path | None
    data_dir: Path
    backups_dir: Path
    usados_dir: Path
    papelera_dir: Path
    catalogo_path: Path
    estado_path: Path
    log_path: Path


def _data_dir_por_defecto() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home()
    return base / "WZSwitch"


def resolver_rutas(config_dir=None, data_dir=None, detectar: bool = True) -> Rutas:
    """Resuelve todas las rutas.

    Orden: argumento explícito, variable de entorno
    (`WZSWITCH_CONFIG_DIR` / `WZSWITCH_DATA_DIR`), detección de APO o
    `%LocalAppData%\\WZSwitch`. Con `config_dir` explícito no se exige APO
    instalado y `install_dir` queda `None`.
    """
    config_explicito = config_dir is not None
    if config_dir is None:
        config_dir = os.environ.get("WZSWITCH_CONFIG_DIR")
        config_explicito = config_dir is not None

    info_apo = None
    if detectar and not config_explicito:
        info_apo = detectar_apo()
        config_dir = info_apo.get("config_dir")
        install_dir = info_apo.get("install_dir")
    else:
        install_dir = None

    if data_dir is None:
        data_dir = os.environ.get("WZSWITCH_DATA_DIR")
    if data_dir is None:
        data_dir = _data_dir_por_defecto()

    cfg = Path(config_dir) if config_dir else None
    datos = Path(data_dir)
    return Rutas(
        install_dir=install_dir,
        config_dir=str(cfg) if cfg else None,
        perfiles_dir=(cfg / "wzswitch") if cfg else None,
        config_txt=(cfg / "config.txt") if cfg else None,
        data_dir=datos,
        backups_dir=datos / "backups",
        usados_dir=datos / "backups" / "usados",
        papelera_dir=datos / "papelera",
        catalogo_path=datos / "catalogo.json",
        estado_path=datos / "estado.json",
        log_path=datos / "registro.log",
    )


def registrar_error(rutas: Rutas, texto: str) -> None:
    """Agrega una línea con fecha a `registro.log`; nunca lanza excepción."""
    try:
        ruta = Path(rutas.log_path)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        marca = datetime.now().isoformat(timespec="seconds")
        with open(ruta, "a", encoding="utf-8") as archivo:
            archivo.write(f"{marca} {texto}\n")
    except Exception:
        pass