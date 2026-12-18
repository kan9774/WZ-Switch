"""Instalación y configuración inicial (T6, ruta A).

ESPECIFICACION 7.3: la app instala Equalizer APO en silencio con el instalador
vendorizado y el usuario marca la salida en el Device Selector oficial. Esta
app **nunca** escribe `FxProperties` ni `Child APOs`, no adapta código del
selector y no reinicia `audiosrv`.

Este módulo separa dos capas:

- Funciones **puras** (este archivo, sin efectos de sistema): buscar y
  verificar el instalador, la guardia de Call of Duty abierto (M4), los
  comandos de `icacls`, los argumentos del helper elevado, la lectura del
  `setup_resultado.json` y el valor de `RunOnce`.
- Efectos de sistema (elevar, ejecutar, escribir el registro): se agregan en
  la unidad siguiente y siempre reciben lo suyo inyectable para pruebas.

Las pruebas nunca ejecutan el instalador real ni tocan el registro o el audio
real (ESPECIFICACION S12).
"""

import hashlib
import json
import os
from pathlib import Path

# Patrón del instalador vendorizado (D3: el archivo puede llamarse
# `EqualizerAPO-x64-1.4.2.exe` o `EqualizerAPO64-1.4.2.exe`).
PATRON_INSTALADOR = "EqualizerAPO*.exe"
ENLACE_OFICIAL = "https://sourceforge.net/projects/equalizerapo/"
TAMANO_MINIMO_INSTALADOR = 1024 * 1024  # más de 1 MB

# M4: procesos del juego o del launcher que conviene cerrar antes de instalar.
NOMBRES_JUEGO = ("call of duty", "warzone", "battle.net", "blizzard")
CARPETA_JUEGO = "\\call of duty\\"

# RunOnce: única escritura propia en el registro de la app (ESPECIFICACION 7.3).
NOMBRE_RUNONCE = "WZSwitch"

_CLAVES_RESULTADO = ("ok", "paso", "mensaje")


# ------------------------------------------------------------------ instalador


def buscar_instalador(vendor_dir) -> Path | None:
    """Busca el instalador vendorizado con el patrón `EqualizerAPO*.exe`.

    Determinista: si hay varios, toma el primero por nombre. `None` si no
    hay ninguno o la carpeta no existe (la app nunca descarga el instalador).
    """
    carpeta = Path(vendor_dir)
    if not carpeta.is_dir():
        return None
    candidatos = sorted(carpeta.glob(PATRON_INSTALADOR))
    return candidatos[0] if candidatos else None


def mensaje_instalador_faltante() -> str:
    """Texto exacto de ESPECIFICACION 7.3 cuando falta el instalador."""
    return (
        "Falta el instalador de Equalizer APO en la app. Descargalo del "
        f"sitio oficial y colocarlo en la carpeta vendor: {ENLACE_OFICIAL}"
    )


def _sha256_de(ruta: Path) -> str:
    digest = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for trozo in iter(lambda: archivo.read(1024 * 1024), b""):
            digest.update(trozo)
    return digest.hexdigest()


def verificar_instalador(ruta_instalador) -> tuple[bool, str | None]:
    """Verifica que el instalador exista, pese más de 1 MB y, si existe un
    `SHA256SUMS.txt` al lado, que su hash coincida. Devuelve `(ok, mensaje)`."""
    ruta = Path(ruta_instalador)
    if not ruta.is_file():
        return False, "No se encontró el instalador de Equalizer APO."
    try:
        tamano = ruta.stat().st_size
    except OSError as error:
        return False, f"No se puede leer el instalador: {error}"
    if tamano <= TAMANO_MINIMO_INSTALADOR:
        return False, "El instalador de Equalizer APO parece incompleto (peso mínimo 1 MB)."

    sums = ruta.parent / "SHA256SUMS.txt"
    if sums.is_file():
        nombre = ruta.name.lower()
        esperado = None
        try:
            lineas = sums.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            lineas = []
        for linea in lineas:
            partes = linea.split()
            if len(partes) >= 2 and partes[-1].lower() == nombre:
                esperado = partes[0].lower()
                break
        if esperado is not None and _sha256_de(ruta) != esperado:
            return False, (
                "El instalador de Equalizer APO no pasó la verificación SHA-256 "
                "(archivo dañado o no oficial)."
            )
    return True, None


# ------------------------------------------------------------------------- M4


def juegos_abiertos(procesos) -> list:
    """Devuelve los nombres de los procesos de COD/launcher que estén abiertos.

    `procesos` es una lista de pares `(nombre, ruta_o_None)`. Función pura:
    las pruebas le inyectan la lista de procesos (M4). Un proceso cuenta si su
    nombre contiene uno de `NOMBRES_JUEGO` o su ruta contiene
    `\\Call of Duty\\`.
    """
    detectados = []
    for nombre, ruta in procesos:
        nombre_txt = str(nombre or "").lower()
        ruta_txt = str(ruta or "").lower()
        if any(fragmento in nombre_txt for fragmento in NOMBRES_JUEGO) or (
            CARPETA_JUEGO in ruta_txt
        ):
            original = str(nombre)
            if original not in detectados:
                detectados.append(original)
    return detectados


# ------------------------------------------------------------------- comandos


def comando_instalacion(instalador) -> list:
    """Argumentos de instalación silenciosa: el instalador con `/S` (elevado)."""
    return [str(instalador), "/S"]


def comandos_icacls(config_txt, perfiles_dir, usuario: str) -> list:
    """Comandos `icacls` que otorgan Modificar al usuario actual.

    ESPECIFICACION 7.3: permiso Modificar sobre `config.txt` y sobre
    `config\\wzswitch` (con herencia en la subcarpeta). No se cambian dueño
    ni permisos de toda la carpeta `config`. El usuario se obtuvo con `whoami`
    **antes** de elevar y se pasa al helper.
    """
    return [
        ["icacls", str(config_txt), "/grant", f"{usuario}:(M)"],
        ["icacls", str(perfiles_dir), "/grant", f"{usuario}:(OI)(CI)M"],
    ]


def argumentos_helper(usuario: str, data_dir) -> list:
    """Argumentos internos del helper elevado: `--configurar --usuario … --data-dir …`."""
    return [
        "--configurar",
        "--usuario",
        str(usuario),
        "--data-dir",
        str(data_dir),
    ]


# ------------------------------------------------------- setup_resultado.json


def ruta_setup_resultado(data_dir) -> Path:
    return Path(data_dir) / "setup_resultado.json"


def leer_setup_resultado(data_dir) -> dict | None:
    """Lee el `setup_resultado.json` que escribe el helper elevado.

    Devuelve `{"ok": bool, "paso": str, "mensaje": str}` o `None` si no
    existe, está corrupto o le faltan claves. Solo esas tres claves (la
    versión con `requiere_reinicio` fue descartada).
    """
    ruta = ruta_setup_resultado(data_dir)
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(datos, dict):
        return None
    if not all(clave in datos for clave in _CLAVES_RESULTADO):
        return None
    if not isinstance(datos["ok"], bool):
        return None
    return {clave: datos[clave] for clave in _CLAVES_RESULTADO}


def borrar_setup_resultado(data_dir) -> None:
    """Borra el resultado de una configuración anterior; nunca lanza."""
    try:
        ruta_setup_resultado(data_dir).unlink(missing_ok=True)
    except OSError:
        pass


# -------------------------------------------------------------------- RunOnce


def valor_runonce(app_path) -> str:
    """Valor de la entrada `RunOnce` que relanza la app una sola vez tras el reinicio."""
    return f'"{app_path}"'