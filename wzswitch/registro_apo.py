"""Detección en SOLO LECTURA de la instalación de Equalizer APO (M3).

ESPECIFICACION 2.1/7.3: APO se considera instalado solo si están la clave de
registro **y** los archivos reales. Si la clave quedó huérfana (desinstalación
incompleta), solo se avisa; este módulo nunca borra ni modifica claves del
registro ni archivos de APO. La activación la hace el usuario en el Device
Selector oficial, no la app.
"""

import os

# Archivos que delatan una instalación real en `InstallPath` (basta uno).
_ARCHIVOS_INSTALACION = (
    "EqualizerAPO.dll",
    "DeviceSelector.exe",
    "Configurator.exe",
    "Editor.exe",
)

# La app está probada con 1.4.x; otra versión ⇒ modo limitado (ESPECIFICACION 2.1).
_VERSION_ESPERADA = "1.4.2"
_PREFIJO_SOPORTADO = ("1", "4")


def _version_soportada(version):
    """`True` si la versión es 1.4.x, `False` si es otra conocida, `None` si falta."""
    if not version:
        return None
    partes = str(version).strip().split(".")
    if len(partes) < 2:
        return None
    return tuple(partes[:2]) == _PREFIJO_SOPORTADO


def evaluar_instalacion(info_registro, existe_archivo=None):
    """Evalúa M3 a partir de lo que devolvió `rutas.detectar_apo()`.

    Función pura: `existe_archivo` es inyectable para pruebas (nunca se toca
    el disco real ni el registro real desde acá). Devuelve un dict con:

    - `instalado`: la clave **y** los archivos reales (M3).
    - `clave` / `huerfana`: la clave existe; existe pero faltan archivos.
    - `faltan`: descripciones legibles de lo que falta.
    - `version_soportada`: `True`/`False`/`None` (1.4.x sí, otra no, falta no se sabe).
    - `mensaje`: aviso para la UI/CLI (clave huérfana o modo limitado), o `None`.
    """
    if existe_archivo is None:
        existe_archivo = os.path.isfile

    clave = bool(info_registro.get("instalado"))
    install_dir = info_registro.get("install_dir")
    config_dir = info_registro.get("config_dir")
    version = info_registro.get("version")

    faltan = []
    if clave:
        hay_instalacion = bool(install_dir) and any(
            existe_archivo(os.path.join(install_dir, nombre))
            for nombre in _ARCHIVOS_INSTALACION
        )
        if not hay_instalacion:
            faltan.append(
                "los ejecutables o EqualizerAPO.dll en InstallPath"
            )
        if not config_dir or not existe_archivo(os.path.join(config_dir, "config.txt")):
            faltan.append("config.txt en ConfigPath")

    instalado = clave and not faltan
    huerfana = clave and bool(faltan)
    soportada = _version_soportada(version)

    mensaje = None
    if huerfana:
        mensaje = (
            "La clave de registro de Equalizer APO quedó huérfana: faltan "
            + " y ".join(faltan)
            + ". No se borra nada del registro; reinstalá Equalizer APO "
            "para repararlo."
        )
    elif instalado and soportada is False:
        mensaje = f"WZ Switch está probado con Equalizer APO {_VERSION_ESPERADA}."

    return {
        "instalado": instalado,
        "clave": clave,
        "huerfana": huerfana,
        "faltan": faltan,
        "install_dir": install_dir,
        "config_dir": config_dir,
        "version": version,
        "version_soportada": soportada,
        "mensaje": mensaje,
    }


def estado_instalacion(info_registro=None, existe_archivo=None):
    """Estado M3 con datos reales: registro vía `rutas.detectar_apo()` (solo
    lectura) y archivos verificados en disco.

    `info_registro` y `existe_archivo` son inyectables para pruebas.
    """
    if info_registro is None:
        from . import rutas

        info_registro = rutas.detectar_apo()
    return evaluar_instalacion(info_registro, existe_archivo)