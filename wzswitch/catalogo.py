"""Catálogo de perfiles (`catalogo.json`) y orden de la lista."""

from pathlib import Path

from .perfiles import INCLUIDOS, datos_incluido, sembrar_incluidos
from .util import json_atomico_escribir, json_atomico_leer

CATALOGO_DEFECTOS = {"version": 1, "perfiles": {}}


def cargar_catalogo(rutas) -> dict:
    """Carga `catalogo.json` con forma garantizada."""
    leido = json_atomico_leer(rutas.catalogo_path, CATALOGO_DEFECTOS)
    if not isinstance(leido, dict) or not isinstance(leido.get("perfiles"), dict):
        leido = CATALOGO_DEFECTOS
    leido.setdefault("version", 1)
    return leido


def guardar_catalogo(rutas, catalogo: dict) -> None:
    json_atomico_escribir(rutas.catalogo_path, catalogo)


def _archivos_en_disco(rutas) -> set:
    """Nombres de `*.txt` directamente dentro de `perfiles_dir` (sin subcarpetas)."""
    if rutas.perfiles_dir is None:
        return set()
    carpeta = Path(rutas.perfiles_dir)
    if not carpeta.is_dir():
        return set()
    return {
        entrada.name
        for entrada in carpeta.iterdir()
        if entrada.is_file() and entrada.suffix.lower() == ".txt"
    }


def sincronizar_catalogo(rutas) -> dict:
    """Quita entradas sin archivo, agrega archivos desconocidos y guarda."""
    catalogo = cargar_catalogo(rutas)
    existentes = _archivos_en_disco(rutas)
    cambios = False

    for archivo in list(catalogo["perfiles"].keys()):
        if archivo not in existentes:
            del catalogo["perfiles"][archivo]
            cambios = True

    for archivo in sorted(existentes):
        if archivo in catalogo["perfiles"]:
            continue
        incluido = datos_incluido(archivo)
        if incluido:
            catalogo["perfiles"][archivo] = {
                "nombre": incluido["nombre"],
                "categoria": incluido["categoria"],
                "origen": "incluido",
                "modelo": None,
                "importado_en": None,
            }
        else:
            catalogo["perfiles"][archivo] = {
                "nombre": Path(archivo).stem,
                "categoria": "Importado",
                "origen": "importado",
                "modelo": None,
                "importado_en": None,
            }
        cambios = True

    if cambios:
        guardar_catalogo(rutas, catalogo)
    return catalogo


def _clave_orden(item: dict):
    if item["origen"] == "incluido":
        posicion = next(
            (i for i, inc in enumerate(INCLUIDOS) if inc["archivo"] == item["archivo"]),
            len(INCLUIDOS),
        )
        return (0, posicion, "", "")
    return (1, 0, item.get("importado_en") or "", item.get("nombre") or "")


def listar_perfiles(rutas) -> list:
    """Sincroniza y devuelve la lista ordenada de perfiles.

    Orden: incluidos en el orden de la tabla; después importados por fecha de
    importación ascendente y luego por nombre. No siembra incluidos ni marca
    el perfil activo (eso lo hace el servicio).
    """
    catalogo = sincronizar_catalogo(rutas)
    lista = []
    for archivo, meta in catalogo["perfiles"].items():
        if not isinstance(meta, dict):
            meta = {}
        nombre = meta.get("nombre") or Path(archivo).stem
        modelo = meta.get("modelo")
        if meta.get("origen") == "incluido":
            descripcion = "Genérico · sin corrección por modelo"
        elif modelo:
            descripcion = f"Para: {modelo}"
        else:
            descripcion = "Perfil importado"
        lista.append(
            {
                "archivo": archivo,
                "nombre": nombre,
                "categoria": meta.get("categoria") or "Importado",
                "origen": meta.get("origen") or "importado",
                "modelo": modelo,
                "importado_en": meta.get("importado_en"),
                "descripcion": descripcion,
            }
        )
    lista.sort(key=_clave_orden)
    return lista