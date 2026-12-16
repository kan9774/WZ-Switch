"""Escritura de `config.txt` de Equalizer APO, respaldos y deshacer.

Cubre ESPECIFICACION 3.4 (aplicar un perfil) y 3.5 (deshacer). Solo biblioteca
estándar. Nunca escribe fuera de `rutas.config_txt`, `rutas.backups_dir` y
`rutas.usados_dir`; el estado se actualiza en memoria y se guarda de forma
atómica solo cuando la operación tuvo éxito.
"""

import os
import re
from pathlib import Path

from .estado import guardar_estado
from .modelos import resultado_confirmacion, resultado_error, resultado_ok
from .perfiles import es_incluido_conocido, parsear_archivo
from .util import sha256_bytes, sello_tiempo, validar_nombre_perfil

MAX_RESPALDOS = 50

# Un respaldo válido es `config_AAAAMMDD_HHMMSS_mmm.txt`; así se excluye
# `config_original.txt`, que no es un respaldo fechado.
_RE_RESPALDO = re.compile(r"^config_\d{8}_\d{6}_\d{3}\.txt$")
_RE_INCLUDE = re.compile(r"^\s*Include\s*:\s*(.+?)\s*$", re.IGNORECASE)

_PLANO = "Plano.txt"


def _hash_config(rutas) -> str | None:
    """SHA-256 del `config.txt` actual, o None si no existe."""
    ruta = Path(rutas.config_txt) if rutas.config_txt else None
    if ruta is None or not ruta.exists():
        return None
    try:
        return sha256_bytes(ruta.read_bytes())
    except OSError:
        return None


def _escribir_atomico(ruta, texto: str) -> None:
    """Escribe texto UTF-8 (sin BOM, saltos LF) de forma atómica.

    Se escriben bytes exactos para que el contenido del archivo coincida con el
    hash que se guarda en el estado (en Windows `write_text` convertiría los
    `\n` en `\r\n` y descuadraría la verificación de cambios externos).
    """
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.parent / (ruta.name + ".tmp")
    temporal.write_bytes(texto.encode("utf-8"))
    os.replace(temporal, ruta)


def _escribir_bytes_atomico(ruta, datos: bytes) -> None:
    """Escribe bytes de forma atómica."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.parent / (ruta.name + ".tmp")
    temporal.write_bytes(datos)
    os.replace(temporal, ruta)


def _respaldos_fechados(rutas) -> list:
    """Respaldos `config_<fecha>.txt` ordenados por nombre (cronológico)."""
    carpeta = Path(rutas.backups_dir)
    if not carpeta.is_dir():
        return []
    salida = [p for p in carpeta.iterdir() if p.is_file() and _RE_RESPALDO.match(p.name)]
    salida.sort(key=lambda p: p.name)
    return salida


def _podar_respaldos(rutas) -> None:
    """Deja como máximo `MAX_RESPALDOS` respaldos fechados (borra el más viejo)."""
    respaldos = _respaldos_fechados(rutas)
    excedente = len(respaldos) - MAX_RESPALDOS
    for viejo in respaldos[: max(0, excedente)]:
        try:
            viejo.unlink()
        except OSError:
            pass


def _asegurar_original(rutas) -> None:
    """Crea `backups\\config_original.txt` solo si todavía no existe."""
    original = Path(rutas.backups_dir) / "config_original.txt"
    config = Path(rutas.config_txt)
    if original.exists() or not config.exists():
        return
    try:
        Path(rutas.backups_dir).mkdir(parents=True, exist_ok=True)
        original.write_bytes(config.read_bytes())
    except OSError:
        pass  # no es crítico: si falla, seguimos con el respaldo fechado.


def _perfil_valido(ruta, archivo: str) -> bool:
    """True si `archivo` es un perfil de APO usable (incluido conocido o filtros)."""
    if es_incluido_conocido(archivo):
        return True
    try:
        perfil = parsear_archivo(ruta)
    except (OSError, ValueError):
        return False
    return len(perfil.filtros) >= 1 and not perfil.directivas_desconocidas


def _archivo_desde_include(texto: str) -> str | None:
    """Extrae el nombre de perfil de la línea `Include: wzswitch\\X.txt`."""
    for linea in texto.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        m = _RE_INCLUDE.match(linea.split("#", 1)[0])
        if not m:
            continue
        destino = m.group(1).strip().replace("/", "\\")
        nombre = Path(destino).name
        if nombre:
            return nombre
    return None


def _aviso_externo(rutas, estado: dict, forzar: bool):
    """Resultado de confirmación si el config cambió por fuera; None si no."""
    if forzar:
        return None
    hash_actual = _hash_config(rutas)
    base = estado.get("hash_config")
    if base and hash_actual and hash_actual != base:
        return resultado_confirmacion(
            "Otro programa modificó config.txt (por ejemplo, Peace o el Editor de "
            "APO). Si continuás, se guarda una copia y se reemplaza.",
            {"motivo": "config_modificado"},
        )
    return None


# ---------------------------------------------------------------------------
# Aplicar un perfil (ESPECIFICACION 3.4)
# ---------------------------------------------------------------------------

def aplicar_perfil_a_config(rutas, estado: dict, archivo: str, forzar: bool = False):
    """Escribe `config.txt` apuntando al perfil `archivo` y actualiza el estado.

    Devuelve un `Resultado`. Si la validación falla usa `codigo="validacion"`;
    si el config cambió por fuera y no se pidió `forzar`,
    `codigo="requiere_confirmacion"`. El estado solo se toca cuando se escribe.
    """
    if rutas.config_txt is None or rutas.perfiles_dir is None:
        return resultado_error(
            "Equalizer APO no está instalado o no se encontró su carpeta de "
            "configuración."
        )

    if not validar_nombre_perfil(archivo):
        return resultado_error(f"Nombre de perfil no válido: {archivo}", "validacion")

    perfil_ruta = Path(rutas.perfiles_dir) / archivo
    if not perfil_ruta.is_file():
        return resultado_error(
            f"No existe el perfil {archivo} en la carpeta de WZ Switch.", "validacion"
        )
    if perfil_ruta.suffix.lower() != ".txt":
        return resultado_error(f"El perfil {archivo} debe ser un archivo .txt.", "validacion")
    if not _perfil_valido(perfil_ruta, archivo):
        return resultado_error(
            f"El perfil {archivo} no es un perfil de Equalizer APO válido.", "validacion"
        )

    config = Path(rutas.config_txt)
    if not config.exists():
        return resultado_error(
            f"No se encontró config.txt de Equalizer APO en {config}."
        )

    aviso = _aviso_externo(rutas, estado, forzar)
    if aviso is not None:
        return aviso

    _asegurar_original(rutas)

    try:
        respaldo = Path(rutas.backups_dir) / f"config_{sello_tiempo()}.txt"
        Path(rutas.backups_dir).mkdir(parents=True, exist_ok=True)
        respaldo.write_bytes(config.read_bytes())
        _podar_respaldos(rutas)

        contenido = f"Include: wzswitch\\{archivo}\n"
        _escribir_atomico(config, contenido)
    except PermissionError:
        return resultado_error(
            "Windows no deja escribir en config.txt. Volvé a ejecutar la "
            "configuración inicial (pide permiso de administrador una vez)."
        )
    except OSError as exc:
        return resultado_error(f"No se pudo escribir config.txt: {exc}")

    hash_nuevo = sha256_bytes(contenido.encode("utf-8"))
    estado["hash_config"] = hash_nuevo
    estado["perfil_activo"] = archivo
    estado["eq_encendido"] = archivo != _PLANO
    if archivo != _PLANO:
        estado["ultimo_perfil"] = archivo
    guardar_estado(rutas, estado)

    return resultado_ok(f"Perfil {archivo} aplicado.", {"perfil": archivo})


# ---------------------------------------------------------------------------
# Deshacer (ESPECIFICACION 3.5)
# ---------------------------------------------------------------------------

def deshacer(rutas, estado: dict, forzar: bool = False):
    """Restaura el respaldo fechado más reciente de `config.txt`.

    Mueve el respaldo a `backups\\usados\\` y restaura sus bytes de forma
    atómica. No consume `config_original.txt`. Si no hay respaldos devuelve
    `codigo="ok"` con `datos["deshizo"]=False`.
    """
    if rutas.config_txt is None:
        return resultado_error(
            "Equalizer APO no está instalado o no se encontró su carpeta de "
            "configuración."
        )

    aviso = _aviso_externo(rutas, estado, forzar)
    if aviso is not None:
        return aviso

    respaldos = _respaldos_fechados(rutas)
    if not respaldos:
        return resultado_ok("No hay cambios para deshacer.", {"deshizo": False})

    mas_reciente = respaldos[-1]
    try:
        Path(rutas.usados_dir).mkdir(parents=True, exist_ok=True)
        destino_usado = Path(rutas.usados_dir) / mas_reciente.name
        os.replace(mas_reciente, destino_usado)
        datos = destino_usado.read_bytes()
        _escribir_bytes_atomico(Path(rutas.config_txt), datos)
    except PermissionError:
        return resultado_error(
            "Windows no deja escribir en config.txt. Volvé a ejecutar la "
            "configuración inicial (pide permiso de administrador una vez)."
        )
    except OSError as exc:
        return resultado_error(f"No se pudo deshacer el cambio: {exc}")

    texto = datos.decode("utf-8", errors="replace")
    estado["hash_config"] = sha256_bytes(datos)
    archivo = _archivo_desde_include(texto)
    if archivo:
        estado["perfil_activo"] = archivo
        estado["eq_encendido"] = archivo != _PLANO
        if archivo != _PLANO:
            estado["ultimo_perfil"] = archivo
    else:
        estado["perfil_activo"] = None
        estado["eq_encendido"] = False
    guardar_estado(rutas, estado)

    return resultado_ok(
        "Cambio deshecho.", {"deshizo": True, "perfil": archivo}
    )