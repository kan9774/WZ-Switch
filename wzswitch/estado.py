"""Estado de la app (`estado.json`), con valores por defecto."""

from .util import json_atomico_escribir, json_atomico_leer

ESTADO_DEFECTOS = {
    "version": 1,
    "perfil_activo": None,
    "ultimo_perfil": "Juego.txt",
    "eq_encendido": False,
    "salida": None,
    "hash_config": None,
    "primer_uso_completo": False,
    "version_apo_configurada": None,
    "reinicio_pendiente": False,
}


def cargar_estado(rutas) -> dict:
    """Carga `estado.json`; si falta o está corrupto, devuelve los defectos."""
    leido = json_atomico_leer(rutas.estado_path, ESTADO_DEFECTOS)
    estado = dict(ESTADO_DEFECTOS)
    if isinstance(leido, dict):
        for clave in ESTADO_DEFECTOS:
            if clave in leido:
                estado[clave] = leido[clave]
    return estado


def guardar_estado(rutas, estado: dict) -> None:
    """Guarda el estado de forma atómica."""
    json_atomico_escribir(rutas.estado_path, estado)