"""Eliminación de perfiles importados (ESPECIFICACION 3.7).

Solo biblioteca estándar. Los perfiles incluidos no se eliminan. Antes de borrar
un perfil activo (o que sea el último) se aplica `Plano.txt`. El archivo se mueve
a la papelera de la app, nunca se borra de forma irreversible.
"""

import shutil
from pathlib import Path

from .catalogo import cargar_catalogo, guardar_catalogo
from .config_apo import aplicar_perfil_a_config
from .estado import guardar_estado
from .modelos import resultado_error, resultado_ok
from .perfiles import es_incluido_conocido
from .util import sello_tiempo, validar_nombre_perfil

_PLANO = "Plano.txt"


def eliminar_perfil(rutas, estado: dict, archivo: str, forzar: bool = False):
    """Elimina el perfil importado `archivo`.

    Lo mueve a `papelera\\<sello>_<archivo>` y lo quita del catálogo. Si estaba
    activo o era el último, aplica `Plano.txt` primero. Si el archivo ya no está
    en disco, limpia el catálogo y devuelve éxito. El estado solo se toca cuando
    la operación tuvo éxito.
    """
    if rutas.perfiles_dir is None:
        return resultado_error(
            "Equalizer APO no está instalado o no se encontró su carpeta de "
            "configuración."
        )
    if not validar_nombre_perfil(archivo):
        return resultado_error(f"Nombre de perfil no válido: {archivo}", "validacion")

    catalogo = cargar_catalogo(rutas)
    meta = catalogo["perfiles"].get(archivo)
    if meta is None:
        # Catálogo posiblemente desactualizado: un incluido conocido nunca se elimina.
        if es_incluido_conocido(archivo):
            return resultado_error("Los perfiles incluidos no se eliminan.")
        return resultado_error(f"No se encontró el perfil {archivo}.", "no_encontrado")
    if meta.get("origen") != "importado":
        return resultado_error("Los perfiles incluidos no se eliminan.")

    estaba_activo = (
        estado.get("perfil_activo") == archivo
        or estado.get("ultimo_perfil") == archivo
    )

    if estaba_activo:
        resultado_plano = aplicar_perfil_a_config(
            rutas, estado, _PLANO, forzar=forzar
        )
        if not resultado_plano.ok:
            return resultado_plano

    papelera = None
    perfil_ruta = Path(rutas.perfiles_dir) / archivo
    if perfil_ruta.is_file():
        try:
            Path(rutas.papelera_dir).mkdir(parents=True, exist_ok=True)
            destino = Path(rutas.papelera_dir) / f"{sello_tiempo()}_{archivo}"
            shutil.move(str(perfil_ruta), str(destino))
            papelera = str(destino)
        except PermissionError:
            return resultado_error(
                "Windows no deja mover el perfil a la papelera de WZ Switch."
            )
        except OSError as exc:
            return resultado_error(f"No se pudo mover el perfil: {exc}")

    del catalogo["perfiles"][archivo]
    guardar_catalogo(rutas, catalogo)

    if estado.get("ultimo_perfil") == archivo:
        estado["ultimo_perfil"] = _PLANO
    guardar_estado(rutas, estado)

    return resultado_ok(
        f"Perfil {archivo} eliminado.",
        {"archivo": archivo, "estaba_activo": estaba_activo, "papelera": papelera},
    )