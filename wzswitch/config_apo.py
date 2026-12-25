"""Escritura de `config.txt` de Equalizer APO, respaldos y deshacer.

Cubre ESPECIFICACION 3.4 (aplicar un perfil) y 3.5 (deshacer). Solo biblioteca
estándar. Nunca escribe fuera de `rutas.config_txt`, `rutas.backups_dir` y
`rutas.usados_dir`; el estado se actualiza en memoria y se guarda de forma
atómica solo cuando la operación tuvo éxito.
"""

import os
import re
import time
from pathlib import Path

from .estado import guardar_estado
from .modelos import resultado_confirmacion, resultado_error, resultado_ok
from .perfiles import (
    mensaje_channel_no_soportado,
    mensaje_preamp_con_coma,
    parsear_archivo,
)
from .util import sha256_bytes, sello_tiempo, validar_nombre_perfil

MAX_RESPALDOS = 50

# Un respaldo válido es `config_AAAAMMDD_HHMMSS_mmm.txt`; así se excluye
# `config_original.txt`, que no es un respaldo fechado.
_RE_RESPALDO = re.compile(r"^config_\d{8}_\d{6}_\d{3}\.txt$")
_RE_INCLUDE = re.compile(r"^\s*Include\s*:\s*(.+?)\s*$", re.IGNORECASE)
# Línea `Preamp:` tal como la escribe la app (ESPECIFICACION 5.1/5.3).
_RE_PREAMP_ESTRICTO = re.compile(
    r"^\s*Preamp\s*:\s*([+-]?\d+\.\d+)\s*dB\s*$", re.IGNORECASE
)
# Cualquier línea `Preamp:` (aunque no sea del formato de la app): sirve para
# detectar un preamp externo al deshacer (ESPECIFICACION 5.3).
_RE_PREAMP_CUALQUIERA = re.compile(r"^\s*Preamp\s*:", re.IGNORECASE)
# GUID de dispositivo de Windows, con o sin llaves (M1, ESPECIFICACION 5.1).
_RE_GUID = re.compile(
    r"^\{?[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\}?$"
)

_PLANO = "Plano.txt"


def hash_config(rutas) -> str | None:
    """SHA-256 del `config.txt` actual, o None si no existe."""
    ruta = Path(rutas.config_txt) if rutas.config_txt else None
    if ruta is None or not ruta.exists():
        return None
    try:
        return sha256_bytes(ruta.read_bytes())
    except OSError:
        return None


def _escribir_bytes_con_reintentos(ruta, datos: bytes, reintentos: int = 3, espera: float = 0.1) -> None:
    """Escribe `datos` de forma atómica con recuperaciones M2.

    En Windows `audiosrv`/APO pueden mantener `config.txt` abierto y hacer que
    `os.replace` falle momentáneamente: se reintenta la escritura atómica antes
    de caer en una escritura en el lugar de los mismos bytes exactos. Ningún
    camino deja el archivo anterior truncado a medias: `os.replace` nunca
    modifica parcialmente el destino y el plan B trunca recién después de
    escribir completo.
    """
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.parent / (ruta.name + ".tmp")
    temporal.write_bytes(datos)
    for _ in range(reintentos):
        try:
            os.replace(temporal, ruta)
            return
        except PermissionError:
            time.sleep(espera)
    try:
        temporal.unlink()
    except OSError:
        pass
    with open(ruta, "r+b") as archivo:
        archivo.write(datos)
        archivo.flush()
        os.fsync(archivo.fileno())
        archivo.truncate()


def _escribir_atomico(ruta, texto: str, reintentos: int = 3, espera: float = 0.1) -> None:
    """Escribe texto UTF-8 (sin BOM, saltos LF) de forma atómica.

    Se escriben bytes exactos para que el contenido del archivo coincida con el
    hash que se guarda en el estado (en Windows `write_text` convertiría los
    `\n` en `\r\n` y descuadraría la verificación de cambios externos).
    """
    _escribir_bytes_con_reintentos(
        Path(ruta), texto.encode("utf-8"), reintentos, espera
    )


def _escribir_bytes_atomico(ruta, datos: bytes, reintentos: int = 3, espera: float = 0.1) -> None:
    """Escribe bytes de forma atómica."""
    _escribir_bytes_con_reintentos(Path(ruta), datos, reintentos, espera)


def leer_includes(rutas) -> list | None:
    """Destinos de las líneas `Include:` de config.txt, en orden.

    Devuelve `None` si `config.txt` no existe o no se puede leer. Solo lectura.
    """
    ruta = Path(rutas.config_txt) if rutas.config_txt else None
    if ruta is None or not ruta.is_file():
        return None
    try:
        texto = ruta.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    destinos = []
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        if linea.lower().startswith("include:"):
            destinos.append(linea.split(":", 1)[1].strip().strip('"'))
    return destinos


def config_valido(rutas) -> bool:
    """Chequeo básico de M6 (ESPECIFICACION 7.3): `config.txt` existe, se lee
    y sus `Include:` apuntan a archivos que existen. Solo lectura."""
    destinos = leer_includes(rutas)
    if destinos is None:
        return False
    ruta = Path(rutas.config_txt)
    base = Path(rutas.config_dir) if rutas.config_dir else ruta.parent
    for destino in destinos:
        if not destino:
            return False
        incluida = base / destino.replace("/", "\\")
        if not incluida.is_file():
            return False
    return True


def _respaldos_fechados(rutas) -> list:
    """Respaldos `config_<fecha>.txt` ordenados por nombre (cronológico)."""
    carpeta = Path(rutas.backups_dir)
    if not carpeta.is_dir():
        return []
    salida = [p for p in carpeta.iterdir() if p.is_file() and _RE_RESPALDO.match(p.name)]
    salida.sort(key=lambda p: p.name)
    return salida


def contar_respaldos(rutas) -> int:
    """Cantidad de respaldos fechados disponibles (para habilitar deshacer)."""
    return len(_respaldos_fechados(rutas))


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


def _perfil_valido(ruta, archivo: str) -> tuple[bool, str | None]:
    """`(True, None)` si `archivo` es un perfil de APO usable; `(False, motivo)` si no.

    Valida siempre el contenido en disco (también los perfiles incluidos): debe
    parsearse, no tener directivas desconocidas y (salvo Plano) tener al menos
    un filtro activo válido (ESPECIFICACION 3.4/5.1).
    """
    try:
        perfil = parsear_archivo(ruta)
    except (OSError, ValueError):
        return False, f"El perfil {archivo} no se pudo leer como texto de APO."
    if perfil.directivas_desconocidas:
        mensaje_canal = mensaje_channel_no_soportado(perfil.directivas_desconocidas)
        if mensaje_canal:
            return False, mensaje_canal
        mensaje_coma = mensaje_preamp_con_coma(perfil.directivas_desconocidas)
        if mensaje_coma:
            return False, mensaje_coma
        return False, f"El perfil {archivo} tiene líneas que no son de Equalizer APO."
    if archivo != _PLANO and not any(f.activo for f in perfil.filtros):
        return False, (
            f"El perfil {archivo} no tiene ningún filtro activo válido."
        )
    return True, None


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


def _preamp_del_respaldo(texto: str) -> tuple[str, float | None]:
    """Clasifica el `Preamp:` de un `config.txt` restaurado (ESPECIFICACION 5.3).

    Devuelve `(clase, valor)`:

    - `("ausente", None)`: el respaldo no trae ninguna línea `Preamp:`.
    - `("propio", valor)`: el valor está en el rango que escribe la app
      (+0,5 a +6 en pasos de 0,5); la perilla se restaura con ese valor.
    - `("externo", None)`: el `Preamp:` no es de la app (fuera de rango, paso
      distinto de 0,5, formato no reconocido o varias líneas): la perilla va a
      0 y el estado se marca como configuración ajena.
    """
    lineas = [
        linea.split("#", 1)[0]
        for linea in texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ]
    preamps = [ln for ln in lineas if _RE_PREAMP_CUALQUIERA.match(ln)]
    if not preamps:
        return "ausente", None
    if len(preamps) > 1:
        return "externo", None
    m = _RE_PREAMP_ESTRICTO.match(preamps[0])
    if m is None:
        return "externo", None
    valor = float(m.group(1))
    doble = valor * 2
    if 0.5 <= valor <= 6.0 and abs(doble - round(doble)) < 1e-9:
        return "propio", valor
    return "externo", None


def _aviso_externo(rutas, estado: dict, forzar: bool):
    """Resultado de confirmación si el config cambió por fuera; None si no."""
    if forzar:
        return None
    hash_actual = hash_config(rutas)
    base = estado.get("hash_config")
    if base and hash_actual and hash_actual != base:
        return resultado_confirmacion(
            "Otro programa modificó config.txt (por ejemplo, Peace o el Editor de "
            "APO). Si continuás, se guarda una copia y se reemplaza.",
            {"motivo": "config_modificado"},
        )
    return None


def _guid_salida(estado: dict) -> str | None:
    """GUID de la salida elegida, con llaves `{…}`, o None si no hay salida válida.

    `estado["salida"]` puede ser una cadena GUID (lo que la app guarda hoy) o un
    objeto con clave `guid` (ESPECIFICACION 5.2). Un GUID mal formado nunca
    casaría con ningún dispositivo de APO, así que no se escribe la línea y el
    EQ queda global (ESPECIFICACION 5.1).
    """
    salida = estado.get("salida")
    if isinstance(salida, dict):
        salida = salida.get("guid")
    if not isinstance(salida, str):
        return None
    guid = salida.strip()
    if not _RE_GUID.match(guid):
        return None
    if not guid.startswith("{"):
        guid = "{" + guid + "}"
    return guid


def _contenido_config(estado: dict, archivo: str) -> str:
    """Contenido exacto a escribir en `config.txt` (ESPECIFICACION 5.1).

    Orden: `Device:` (solo si hay salida elegida con GUID válido), `Preamp:`
    (solo si hay volumen extra > 0) e `Include:`. Nada más, sin comentarios y
    con saltos de línea `\n`.
    """
    lineas = []
    guid = _guid_salida(estado)
    if guid is not None:
        lineas.append(f"Device: {guid}")
    volumen = estado.get("volumen_extra_db")
    if (
        isinstance(volumen, (int, float))
        and not isinstance(volumen, bool)
        and volumen > 0
    ):
        lineas.append(f"Preamp: +{float(volumen):.1f} dB")
    lineas.append(f"Include: wzswitch\\{archivo}")
    return "\n".join(lineas) + "\n"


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
    valido, motivo = _perfil_valido(perfil_ruta, archivo)
    if not valido:
        return resultado_error(
            motivo or f"El perfil {archivo} no es un perfil de Equalizer APO válido.",
            "validacion",
        )

    config = Path(rutas.config_txt)
    if not config.exists():
        return resultado_error(
            f"No se encontró config.txt de Equalizer APO en {config}."
        )

    contenido = _contenido_config(estado, archivo)
    try:
        contenido_actual = config.read_bytes()
    except OSError as exc:
        return resultado_error(f"No se pudo leer config.txt: {exc}")

    # Sin cambio (no-op): el perfil ya está aplicado. No se reescribe ni se crea
    # respaldo (ESPECIFICACION 5.1); solo se sincroniza el estado.
    if contenido_actual == contenido.encode("utf-8"):
        estado["hash_config"] = sha256_bytes(contenido_actual)
        estado["perfil_activo"] = archivo
        estado["eq_encendido"] = archivo != _PLANO
        if archivo != _PLANO:
            estado["ultimo_perfil"] = archivo
        guardar_estado(rutas, estado)
        return resultado_ok(
            f"El perfil {archivo} ya está aplicado.",
            {"perfil": archivo, "cambio": False},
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

    return resultado_ok(f"Perfil {archivo} aplicado.", {"perfil": archivo, "cambio": True})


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

    respaldos = _respaldos_fechados(rutas)  # cronológico: el más viejo primero
    if not respaldos:
        return resultado_ok("No hay cambios para deshacer.", {"deshizo": False})

    # Elegir el respaldo más reciente restaurable sin tocar archivos todavía:
    # se saltean los que incluyan un perfil que ya no existe (ESPECIFICACION 5.3).
    perfiles_dir = Path(rutas.perfiles_dir) if rutas.perfiles_dir is not None else None
    huerfanos = []
    elegido = None
    for respaldo in reversed(respaldos):
        try:
            texto_resp = respaldo.read_bytes().decode("utf-8", errors="replace")
        except OSError:
            texto_resp = ""
        archivo_inc = _archivo_desde_include(texto_resp)
        es_huerfano = (
            archivo_inc is not None
            and perfiles_dir is not None
            and not (perfiles_dir / archivo_inc).exists()
        )
        if es_huerfano:
            huerfanos.append(respaldo)
        else:
            elegido = respaldo
            break

    def _mover_huerfanos() -> int:
        movidos = 0
        for huerfano in huerfanos:
            try:
                Path(rutas.usados_dir).mkdir(parents=True, exist_ok=True)
                os.replace(huerfano, Path(rutas.usados_dir) / huerfano.name)
                movidos += 1
            except OSError:
                pass  # si no se pudo mover, seguimos con el siguiente
        return movidos

    if elegido is None:
        _mover_huerfanos()
        return resultado_ok("No hay cambios para deshacer.", {"deshizo": False})

    aviso = _aviso_externo(rutas, estado, forzar)
    if aviso is not None:
        return aviso  # sin efectos: no se movió ni restauró nada

    omitidos = _mover_huerfanos()

    try:
        Path(rutas.usados_dir).mkdir(parents=True, exist_ok=True)
        destino_usado = Path(rutas.usados_dir) / elegido.name
        os.replace(elegido, destino_usado)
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
    clase_preamp, valor_preamp = _preamp_del_respaldo(texto)
    externo = clase_preamp == "externo"
    if externo:
        # Un `Preamp:` que la app no escribiría indica una configuración ajena:
        # el archivo se restaura tal cual, la perilla va a 0 y el estado queda
        # como "no nuestro" (ESPECIFICACION 5.3).
        estado["perfil_activo"] = None
        estado["eq_encendido"] = False
        estado["volumen_extra_db"] = 0.0
    else:
        estado["volumen_extra_db"] = valor_preamp if valor_preamp is not None else 0.0
        if archivo:
            estado["perfil_activo"] = archivo
            estado["eq_encendido"] = archivo != _PLANO
            if archivo != _PLANO:
                estado["ultimo_perfil"] = archivo
        else:
            estado["perfil_activo"] = None
            estado["eq_encendido"] = False
    guardar_estado(rutas, estado)

    if externo:
        mensaje = "Configuración anterior restaurada."
    else:
        mensaje = "Cambio deshecho."
    if omitidos:
        mensaje += (
            f" Se omitieron {omitidos} respaldo(s) que apuntaban a perfiles "
            "inexistentes."
        )
    return resultado_ok(
        mensaje,
        {"deshizo": True, "perfil": archivo, "omitidos": omitidos, "externo": externo},
    )