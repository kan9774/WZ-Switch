"""Estado de la app (`estado.json`), con valores por defecto."""

from .util import json_atomico_escribir, json_atomico_leer

ESTADO_DEFECTOS = {
    "version": 1,
    "perfil_activo": None,
    "ultimo_perfil": "Juego.txt",
    "eq_encendido": False,
    "salida": None,
    "volumen_extra_db": 0.0,
    "hash_config": None,
    "primer_uso_completo": False,
    "version_apo_configurada": None,
    "reinicio_pendiente": False,
    # Opción «Al cerrar la ventana»: "bandeja" (ocultar) o "salir" (terminar).
    "al_cerrar": "bandeja",
}

# M9 (ESPEC. 5.2 / 15): volumen extra global, 0..+6 dB en pasos de 0,5.
VOLUMEN_MAX_DB = 6.0
VOLUMEN_PASO_DB = 0.5


def volumen_es_valido(valor) -> bool:
    """True si `valor` es un volumen extra usable (0..6, múltiplo de 0,5)."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return False
    if not (0 <= valor <= VOLUMEN_MAX_DB):
        return False
    doble = valor * 2
    return abs(doble - round(doble)) < 1e-9


def cargar_estado(rutas) -> dict:
    """Carga `estado.json`; si falta o está corrupto, devuelve los defectos."""
    leido = json_atomico_leer(rutas.estado_path, ESTADO_DEFECTOS)
    estado = dict(ESTADO_DEFECTOS)
    if isinstance(leido, dict):
        for clave in ESTADO_DEFECTOS:
            if clave in leido:
                estado[clave] = leido[clave]
    # M9: clave ausente o inválida en un estado viejo -> 0; no se corrompe el
    # estado por una clave nueva o dañada (ESPEC. 5.2).
    if not volumen_es_valido(estado.get("volumen_extra_db")):
        estado["volumen_extra_db"] = 0.0
    # Ajuste «Al cerrar la ventana»: valor inválido -> "bandeja" (por defecto).
    if estado.get("al_cerrar") not in ("bandeja", "salir"):
        estado["al_cerrar"] = "bandeja"
    return estado


def guardar_estado(rutas, estado: dict) -> None:
    """Guarda el estado de forma atómica."""
    json_atomico_escribir(rutas.estado_path, estado)