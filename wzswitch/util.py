"""Utilidades comunes: JSON atómico, sellos de tiempo, hashes y nombres seguros.

Solo biblioteca estándar.
"""

import copy
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

# Caracteres que Windows no acepta en nombres de archivo.
_CHARACTERS_INVALIDOS = set('<>:"/\\|?*')


def sha256_bytes(datos: bytes) -> str:
    """SHA-256 en hexadecimal de los bytes dados."""
    return hashlib.sha256(datos).hexdigest()


def sello_tiempo() -> str:
    """Sello local `AAAAMMDD_HHMMSS_mmm` (hora local, milisegundos)."""
    ahora = datetime.now()
    return ahora.strftime("%Y%m%d_%H%M%S_") + f"{ahora.microsecond // 1000:03d}"


def sello_tiempo_iso() -> str:
    """ISO local sin zona, p.ej. `2026-12-16T15:30:45`."""
    return datetime.now().replace(microsecond=0).isoformat()


def json_atomico_leer(ruta, por_defecto):
    """Lee un JSON atómicamente.

    Si no existe devuelve `por_defecto` (copia). Si está corrupto, lo renombra
    a `.roto` (si se puede) y devuelve `por_defecto`.
    """
    ruta = Path(ruta)
    if not ruta.exists():
        return copy.deepcopy(por_defecto)
    try:
        texto = ruta.read_text(encoding="utf-8")
        return json.loads(texto)
    except (OSError, ValueError):
        try:
            os.replace(ruta, ruta.with_name(ruta.name + ".roto"))
        except OSError:
            pass
        return copy.deepcopy(por_defecto)


def json_atomico_escribir(ruta, datos) -> None:
    """Escribe JSON de forma atómica: `.tmp` en la misma carpeta + `os.replace`."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.parent / (ruta.name + ".tmp")
    texto = json.dumps(datos, ensure_ascii=False, indent=2)
    temporal.write_text(texto, encoding="utf-8")
    os.replace(temporal, ruta)


def nombre_seguro(nombre: str) -> str:
    """Sanea un nombre para usarlo como archivo `.txt` de perfil.

    Deja solo el nombre base, reemplaza `<>:"/\\|?*` y caracteres de control
    por `_`, recorta espacios y puntos, limita a 80 caracteres conservando
    `.txt`; si queda vacío usa `Perfil importado.txt`.
    """
    base = Path(str(nombre)).name
    base = "".join(
        "_" if (ch in _CHARACTERS_INVALIDOS or ord(ch) < 32 or ord(ch) == 127) else ch
        for ch in base
    )
    base = base.strip().strip(".").strip()
    if base.lower().endswith(".txt"):
        cabeza = base[:-4]
    else:
        cabeza = base
    if len(cabeza) > 76:
        cabeza = cabeza.rstrip(" .")[:76]
    resultado = (cabeza + ".txt").strip()
    if not resultado or resultado == ".txt":
        return "Perfil importado.txt"
    return resultado


def validar_nombre_perfil(nombre: str) -> bool:
    """True solo para `<algo>.txt` simple: sin separadores, sin `..`, sin rutas."""
    if not isinstance(nombre, str) or not nombre:
        return False
    if not nombre.lower().endswith(".txt"):
        return False
    if "\\" in nombre or "/" in nombre or ":" in nombre:
        return False
    if ".." in nombre or nombre in (".", ".."):
        return False
    if any(ch in _CHARACTERS_INVALIDOS for ch in nombre):
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in nombre):
        return False
    if nombre != nombre.strip(" ."):
        return False
    if Path(nombre).name != nombre:
        return False
    return True


def resolver_dentro(directorio, nombre: str) -> Path:
    """Une `directorio/nombre` y verifica que quede dentro de `directorio`."""
    base = Path(directorio)
    destino = base / nombre
    try:
        destino.resolve().relative_to(base.resolve())
    except ValueError as exc:
        raise ValueError(f"La ruta sale del directorio permitido: {nombre}") from exc
    return destino