"""Importación de perfiles desde un archivo externo (ESPECIFICACION 3.6).

Solo biblioteca estándar. Escribe el perfil en `perfiles_dir` y lo registra en
el catálogo. Nunca pisa un perfil existente: ante colisión agrega ` (2)`,
` (3)`, ...
"""

from pathlib import Path
import re

from .catalogo import cargar_catalogo, guardar_catalogo
from .modelos import resultado_confirmacion, resultado_error, resultado_ok
from .perfiles import (
    aplicar_preamp_al_texto,
    evaluar_preamp,
    leer_texto,
    mensaje_channel_no_soportado,
    mensaje_preamp_con_coma,
    parsear_texto,
)
from .util import nombre_seguro, sello_tiempo_iso

TAMANIO_MAXIMO = 2 * 1024 * 1024  # 2 MB

MODOS_PREAMP = ("preguntar", "aceptar", "mantener")

# `Device:` fija una salida de audio concreta: al importar se quita (un GUID
# de otra PC dejaría el perfil mudo) con aviso al usuario (ESPECIFICACION 4).
_RE_DEVICE = re.compile(r"^\s*Device\s*:", re.IGNORECASE)


def _nombre_unico(perfiles_dir: Path, base: str) -> str:
    """Nombre único a partir de `base`, agregando ` (2)`, ` (3)`, ... si colisiona."""
    candidato = base
    cabeza = base[:-4] if base.lower().endswith(".txt") else base
    numero = 2
    while (perfiles_dir / candidato).exists():
        candidato = f"{cabeza} ({numero}).txt"
        numero += 1
    return candidato


def _normalizar_salto(texto: str) -> str:
    return texto.replace("\r\n", "\n").replace("\r", "\n")


def _quitar_device(texto: str) -> tuple[str, list]:
    """Quita las líneas `Device:` y devuelve `(texto, numeros_de_linea)`.

    Un `Device:` con el GUID de otra PC haría que APO ignore el perfil entero
    en silencio; el archivo original no se toca, solo el texto a importar.
    """
    conservadas = []
    quitadas = []
    for numero, linea in enumerate(texto.split("\n"), 1):
        if _RE_DEVICE.match(linea.split("#", 1)[0]):
            quitadas.append(numero)
            continue
        conservadas.append(linea)
    return "\n".join(conservadas), quitadas


def _aviso_device(numeros: list) -> str | None:
    """Aviso para el usuario sobre las líneas `Device:` quitadas, o None."""
    if not numeros:
        return None
    if len(numeros) == 1:
        detalle = f"la línea {numeros[0]}"
        inicio = "Se quitó la línea «Device:»"
    else:
        detalle = "las líneas " + ", ".join(str(n) for n in numeros)
        inicio = f"Se quitaron {len(numeros)} líneas «Device:»"
    return (
        f"{inicio} ({detalle}) al importar: un perfil no debe apuntar a la "
        "salida de otra PC. El archivo original no se modificó."
    )


def _validar_origen(rutas, origen):
    """Valida el archivo `origen` y calcula la propuesta de preamp.

    Si todo es correcto devuelve `(texto, perfil, evaluacion, avisos)`; si algo
    falla, un `Resultado` de error con el mismo mensaje que usaría
    `importar_perfil`. No copia ni escribe nada.
    """
    if rutas.perfiles_dir is None:
        return resultado_error(
            "Equalizer APO no está instalado o no se encontró su carpeta de "
            "configuración."
        )

    origen = Path(origen)
    if not origen.is_file():
        return resultado_error(f"No se encontró el archivo {origen}.")

    try:
        tamano = origen.stat().st_size
    except OSError as exc:
        return resultado_error(f"No se puede leer {origen}: {exc}")
    if tamano > TAMANIO_MAXIMO:
        return resultado_error("El archivo es demasiado grande (máximo 2 MB).")

    try:
        texto = _normalizar_salto(leer_texto(origen))
    except (OSError, UnicodeDecodeError) as exc:
        return resultado_error(f"No se pudo leer el archivo: {exc}")

    texto, lineas_device = _quitar_device(texto)
    avisos = []
    aviso_device = _aviso_device(lineas_device)
    if aviso_device:
        avisos.append(aviso_device)

    perfil = parsear_texto(texto)
    if perfil.directivas_desconocidas:
        mensaje_canal = mensaje_channel_no_soportado(perfil.directivas_desconocidas)
        if mensaje_canal:
            return resultado_error(mensaje_canal, "validacion")
        mensaje_coma = mensaje_preamp_con_coma(perfil.directivas_desconocidas)
        if mensaje_coma:
            return resultado_error(mensaje_coma)
        numero, contenido = perfil.directivas_desconocidas[0]
        return resultado_error(
            f"No parece un perfil de Equalizer APO o AutoEq "
            f"(línea {numero}: {contenido})"
        )

    if not any(filtro.activo for filtro in perfil.filtros):
        return resultado_error(
            "El perfil no tiene ningún filtro activo válido; no hay nada que "
            "importar."
        )

    return texto, perfil, evaluar_preamp(perfil), avisos


def previsualizar_importacion(rutas, origen):
    """Valida un perfil externo y propone el preamp, sin copiar ni escribir.

    Reutiliza `_validar_origen`, la misma validación que `importar_perfil`.
    En éxito devuelve `datos` con los campos que necesita el diálogo de
    importación: `nombre_original`, `propuesta`, `preamp_actual`, `pico_db`,
    `necesario`, `motivo`, `filtros_validos`, `lineas_invalidas`,
    `advertencias` y `archivo_sugerido`. Los errores usan `codigo="validacion"`
    con el mismo mensaje que devolvería `importar_perfil`.
    """
    validacion = _validar_origen(rutas, origen)
    if not isinstance(validacion, tuple):
        return resultado_error(validacion.mensaje, "validacion", validacion.datos)

    _texto, perfil, evaluacion, avisos = validacion
    origen = Path(origen)
    return resultado_ok(
        "Perfil válido.",
        {
            "nombre_original": origen.stem,
            "propuesta": evaluacion.propuesta,
            "preamp_actual": evaluacion.preamp_actual,
            "pico_db": evaluacion.pico_db,
            "necesario": evaluacion.necesario,
            "motivo": evaluacion.motivo,
            "filtros_validos": sum(1 for f in perfil.filtros if f.activo),
            "lineas_invalidas": len(perfil.lineas_invalidas),
            "advertencias": list(evaluacion.advertencias) + avisos,
            "archivo_sugerido": nombre_seguro(origen.name),
        },
    )


def importar_perfil(rutas, origen, nombre=None, modelo=None, preamp="preguntar"):
    """Importa el perfil del archivo `origen` a `perfiles_dir`.

    `preamp` ∈ {"preguntar", "aceptar", "mantener"}. Con "preguntar" y una
    propuesta de corrección devuelve `codigo="requiere_confirmacion"` sin
    escribir nada; el llamador decide y reintenta con "aceptar" o "mantener".
    """
    if preamp not in MODOS_PREAMP:
        return resultado_error(
            f"Modo de preamp no válido: {preamp}. Use {'/'.join(MODOS_PREAMP)}.",
            "validacion",
        )

    validacion = _validar_origen(rutas, origen)
    if not isinstance(validacion, tuple):
        return validacion
    texto, perfil, evaluacion, avisos = validacion

    origen = Path(origen)
    base_nombre = nombre if nombre is not None else origen.name
    sugerido = nombre_seguro(base_nombre)

    if preamp == "preguntar" and evaluacion.propuesta is not None:
        return resultado_confirmacion(
            "El perfil necesita corregir el preamp para no distorsionar.",
            {
                "motivo": "preamp",
                "propuesta": evaluacion.propuesta,
                "preamp_actual": evaluacion.preamp_actual,
                "pico_db": evaluacion.pico_db,
                "necesario": evaluacion.necesario,
                "advertencias": list(evaluacion.advertencias) + avisos,
                "archivo_sugerido": sugerido,
            },
        )

    texto_final = texto
    if preamp == "aceptar" and evaluacion.propuesta is not None:
        texto_final = aplicar_preamp_al_texto(texto, evaluacion.propuesta)

    perfiles_dir = Path(rutas.perfiles_dir)
    try:
        perfiles_dir.mkdir(parents=True, exist_ok=True)
        destino = _nombre_unico(perfiles_dir, sugerido)
        (perfiles_dir / destino).write_bytes(texto_final.encode("utf-8"))
    except PermissionError:
        return resultado_error(
            "Windows no deja escribir en la carpeta de perfiles de WZ Switch."
        )
    except OSError as exc:
        return resultado_error(f"No se pudo guardar el perfil: {exc}")

    catalogo = cargar_catalogo(rutas)
    catalogo["perfiles"][destino] = {
        "nombre": Path(destino).stem,
        "categoria": "Importado",
        "origen": "importado",
        "modelo": modelo.strip() if (modelo and modelo.strip()) else None,
        "importado_en": sello_tiempo_iso(),
    }
    guardar_catalogo(rutas, catalogo)

    mensaje = f"Perfil {destino} importado."
    if avisos:
        mensaje += " " + " ".join(avisos)
    return resultado_ok(mensaje, {"archivo": destino, "advertencias": avisos})