"""Parser de perfiles Equalizer APO, cálculo de preamp y perfiles incluidos.

El cálculo de preamp implementa las magnitudes de biquads RBJ que usa
Equalizer APO (fórmulas documentadas en ESPECIFICACION.md 3.2). La
semántica de los shelves (S = 0.9 sin Q; esquina→centro en LS/HS con Q)
está verificada contra el fuente de APO. Solo biblioteca estándar.
"""

import math
import re
from pathlib import Path

from .modelos import Filtro, PerfilParseado, ResultadoPreamp

FS_CALCULO = 48000.0
PUNTOS_GRILLA = 4096
FREC_MIN = 20.0
FREC_MAX = 20000.0
# Sin Q ni pendiente, Equalizer APO usa S = 0.9 en los shelves
# (filters/BiQuadFilterFactory.cpp), no Q = 0.707.
S_DEFECTO_SHELF = 0.9

TIPOS_PREAMP = ("PK", "LS", "HS", "LSC", "HSC")
TIPOS_SOLO_FC = ("LP", "LPQ", "HP", "HPQ", "BP", "NO")
TIPOS_CONOCIDOS = TIPOS_PREAMP + TIPOS_SOLO_FC

FRECUENCIAS_INCLUIDOS = [31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]

# Definición de los 6 perfiles incluidos (ESPECIFICACION 3.3). Los nombres de
# archivo van sin acentos; los nombres visibles sí llevan.
INCLUIDOS = [
    {
        "archivo": "Juego.txt",
        "nombre": "Juego",
        "categoria": "Juego",
        "ganancias": [-5, -2.5, 0, 2, -2, 0.5, 3.5, 3, 0.5, 1],
    },
    {
        "archivo": "Musica.txt",
        "nombre": "Música",
        "categoria": "Música",
        "ganancias": [2.5, 2, 0.5, -0.5, -1, 0, 1, 1.5, 2, 2.5],
    },
    {
        "archivo": "Musica - Mas graves.txt",
        "nombre": "Música · Más graves",
        "categoria": "Música",
        "ganancias": [4.5, 4, 2.5, 1, 0, 0, 0, 0.5, 1.5, 1.5],
    },
    {
        "archivo": "Musica - Voz y acustico.txt",
        "nombre": "Música · Voz y acústico",
        "categoria": "Música",
        "ganancias": [-1.5, -1, 0, 1, 2.5, 3, 2, 1, 0.5, 0],
    },
    {
        "archivo": "Musica - Electronica.txt",
        "nombre": "Música · Electrónica",
        "categoria": "Música",
        "ganancias": [4, 3, 1, -0.5, -0.5, 0.5, 1.5, 2, 2.5, 2],
    },
    {
        "archivo": "Plano.txt",
        "nombre": "Plano",
        "categoria": "Plano",
        "ganancias": [],
    },
]

# El separador decimal del Preamp es punto (ESPECIFICACION 3.1): una coma se
# rechaza con mensaje claro, no se acepta ni se normaliza en silencio.
_RE_PREAMP = re.compile(r"^\s*Preamp\s*:\s*([+-]?\d+(?:\.\d+)?)\s*dB\s*$", re.IGNORECASE)
_RE_FILTER = re.compile(r"^\s*Filter\s*(\d+)?\s*:\s*(.*)$", re.IGNORECASE)
# `Channel: all` es neutro; otro canal se rechaza al importar (ESPECIFICACION 3.1).
_RE_CHANNEL = re.compile(r"^\s*Channel\s*:\s*(.*)$", re.IGNORECASE)
_RE_ON_OFF = re.compile(r"^(ON|OFF)\b", re.IGNORECASE)
_RE_FC = re.compile(r"\bFc\s*([+-]?\d+(?:[.,]\d+)?)\s*Hz\b", re.IGNORECASE)
_RE_GAIN = re.compile(r"\bGain\s*([+-]?\d+(?:[.,]\d+)?)\s*dB\b", re.IGNORECASE)
_RE_Q = re.compile(r"\bQ\s*([+-]?\d+(?:[.,]\d+)?)\b", re.IGNORECASE)
# Detección de un `Preamp:` con coma decimal, para el mensaje claro de rechazo.
_RE_PREAMP_INICIO = re.compile(r"^\s*Preamp\s*:", re.IGNORECASE)
_RE_COMA_DECIMAL = re.compile(r"\d\s*,\s*\d")
# Pendiente en dB/octava al inicio de LSC/HSC (forma no soportada para preamp).
_RE_PENDIENTE_SHELF = re.compile(r"^\s*[+-]?\d+(?:[.,]\d+)?\s*dB\b", re.IGNORECASE)


def mensaje_channel_no_soportado(directivas) -> str | None:
    """Si una directiva es un `Channel:` distinto de `all`, devuelve el
    mensaje claro con el número de línea; si no, `None` (ESPECIFICACION 3.1/4).
    """
    for numero, texto in directivas:
        m = _RE_CHANNEL.match(texto)
        if m and m.group(1).strip().lower() != "all":
            return (
                f"Canal no soportado en la línea {numero}: «{texto.strip()}». "
                "WZ Switch solo acepta «Channel: all»; un perfil por canal "
                "haría mal el cálculo del preamp."
            )
    return None


def mensaje_preamp_con_coma(directivas) -> str | None:
    """Si una directiva es un `Preamp:` con coma decimal, devuelve un mensaje
    claro pidiendo punto; si ninguna lo es, `None` (ESPECIFICACION 3.1).
    """
    for numero, texto in directivas:
        if _RE_PREAMP_INICIO.match(texto) and _RE_COMA_DECIMAL.search(texto):
            return (
                f"El Preamp de la línea {numero} usa coma como separador decimal. "
                "WZ Switch solo acepta punto: escribí «Preamp: -6.2 dB»."
            )
    return None


# ---------------------------------------------------------------------------
# Lectura y parseo
# ---------------------------------------------------------------------------

def leer_texto(ruta) -> str:
    """Lee un archivo de perfil: UTF-8 (con o sin BOM) y, si falla, cp1252."""
    datos = Path(ruta).read_bytes()
    try:
        return datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    try:
        return datos.decode("cp1252")
    except UnicodeDecodeError:
        return datos.decode("cp1252", errors="replace")


def _numero_a_float(texto: str) -> float | None:
    """Convierte un número con punto o coma decimal; None si no es numérico."""
    try:
        return float(texto.replace(",", "."))
    except ValueError:
        return None


def _formatear_db(valor: float) -> str:
    """Un decimal; `-0.0` se normaliza a `0.0`."""
    texto = f"{valor:.1f}"
    if texto == "-0.0":
        texto = "0.0"
    return texto


def _parsear_cuerpo_filtro(cuerpo: str, numero_linea: int, linea_original: str):
    """Devuelve `(filtro|None, motivo_invalido|None)` para el cuerpo de `Filter:`."""
    cuerpo = cuerpo.strip()
    activo = True
    m = _RE_ON_OFF.match(cuerpo)
    if m:
        activo = m.group(1).upper() == "ON"
        cuerpo = cuerpo[m.end():].strip()
    partes = cuerpo.split(None, 1)
    if not partes:
        return None, "filtro vacío"
    tipo = partes[0].upper()
    params = partes[1] if len(partes) > 1 else ""
    if tipo not in TIPOS_CONOCIDOS:
        return None, f"tipo desconocido '{partes[0]}'"
    if tipo in ("LS", "HS", "LSC", "HSC") and _RE_PENDIENTE_SHELF.match(params):
        return None, (
            f"{tipo} con pendiente en dB/octava no es compatible con el cálculo "
            "de preamp; use la forma con Fc, Gain y Q"
        )

    fc = gain = q = None
    m = _RE_FC.search(params)
    if m:
        fc = _numero_a_float(m.group(1))
    m = _RE_GAIN.search(params)
    if m:
        gain = _numero_a_float(m.group(1))
    m = _RE_Q.search(params)
    if m:
        q = _numero_a_float(m.group(1))

    if fc is None or not math.isfinite(fc):
        return None, "falta Fc numérico"
    if not (0 < fc <= 24000):
        return None, f"Fc fuera de rango ({fc})"

    if tipo == "PK":
        if gain is None or not math.isfinite(gain):
            return None, "PK requiere Gain"
        if q is None or not math.isfinite(q):
            return None, "PK requiere Q"
    elif tipo in ("LS", "HS", "LSC", "HSC"):
        if gain is None or not math.isfinite(gain):
            return None, f"{tipo} requiere Gain"
        # Sin Q, `q` queda en None: APO usa S = 0.9 (ver _coeficientes_biquad).
    else:
        # LP, LPQ, HP, HPQ, BP, NO: bast con Fc numérico.
        if gain is not None and not math.isfinite(gain):
            gain = None
        if q is not None and not math.isfinite(q):
            q = None

    if gain is not None and abs(gain) > 24:
        return None, f"Gain fuera de rango ({gain})"
    if q is not None and not (0 < q <= 100):
        return None, f"Q fuera de rango ({q})"

    filtro = Filtro(
        indice=0,
        activo=activo,
        tipo=tipo,
        fc=fc,
        gain=gain,
        q=q,
        linea=linea_original,
        numero_linea=numero_linea,
    )
    return filtro, None


def parsear_texto(texto: str) -> PerfilParseado:
    """Parsea el contenido de un perfil según ESPECIFICACION 3.1."""
    preamp: float | None = None
    filtros: list = []
    lineas_invalidas: list = []
    directivas_desconocidas: list = []

    for numero_linea, cruda in enumerate(texto.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
        if not cruda.strip():
            continue
        if cruda.lstrip().startswith("#"):
            continue
        # Permitir comentarios al final de la línea: cortar en el primer `#`.
        linea = cruda.split("#", 1)[0].rstrip()
        if not linea.strip():
            continue

        m = _RE_PREAMP.match(linea)
        if m:
            if preamp is None:  # el primer Preamp gana
                preamp = _numero_a_float(m.group(1))
            continue

        m = _RE_CHANNEL.match(linea)
        if m:
            if m.group(1).strip().lower() == "all":
                continue  # directiva neutra: ni preamp ni filtro
            directivas_desconocidas.append((numero_linea, cruda.strip()))
            continue

        m = _RE_FILTER.match(linea)
        if m:
            filtro, motivo = _parsear_cuerpo_filtro(m.group(2), numero_linea, cruda)
            if filtro is None:
                lineas_invalidas.append((numero_linea, cruda.strip()))
            else:
                filtro.indice = len(filtros) + 1
                filtros.append(filtro)
            continue

        directivas_desconocidas.append((numero_linea, cruda.strip()))

    return PerfilParseado(
        preamp=preamp,
        filtros=filtros,
        lineas_invalidas=lineas_invalidas,
        directivas_desconocidas=directivas_desconocidas,
    )


def parsear_archivo(ruta) -> PerfilParseado:
    """Lee y parsea un archivo de perfil."""
    return parsear_texto(leer_texto(ruta))


# ---------------------------------------------------------------------------
# Preamp (ESPECIFICACION 3.2)
# ---------------------------------------------------------------------------

_GRILLA: tuple = tuple(
    FREC_MIN * (FREC_MAX / FREC_MIN) ** (i / (PUNTOS_GRILLA - 1)) for i in range(PUNTOS_GRILLA)
)


def grilla_frecuencias() -> tuple:
    """4096 frecuencias logarítmicas entre 20 Hz y 20000 Hz."""
    return _GRILLA


def _coeficientes_biquad(tipo: str, fc: float, gain_db: float, q: float | None, fs: float = FS_CALCULO):
    """Coeficientes RBJ de un biquad; devuelve `(a, b)` normalizados por a0=1.

    Semántica de shelves verificada contra el fuente de Equalizer APO
    (`filters/BiQuadFilterFactory.cpp`, `filters/BiQuadFilter.cpp`,
    `filters/BiQuad.cpp`):
      * sin Q ni pendiente: APO usa `S = 0.9` y la `Fc` directa como centro;
      * con Q: `LS`/`HS` tratan la `Fc` como frecuencia de esquina y la
        desplazan al centro (ajuste «DCX2496»); `LSC`/`HSC` la usan directa.
    """
    a_coef = 10 ** (gain_db / 40.0)
    if tipo in ("LS", "HS", "LSC", "HSC"):
        if q is None:
            # Sin Q (y sin pendiente): S = 0.9 y Fc directa, como en APO.
            w0 = 2 * math.pi * fc / fs
            alpha = math.sin(w0) / 2.0 * math.sqrt(
                (a_coef + 1.0 / a_coef) * (1.0 / S_DEFECTO_SHELF - 1.0) + 2.0
            )
        else:
            fc_centro = fc
            if tipo in ("LS", "HS"):
                # La Fc es frecuencia de esquina: desplazar al centro como APO.
                s_eq = 1.0 / ((1.0 / (q * q) - 2.0) / (a_coef + 1.0 / a_coef) + 1.0)
                expo = abs(gain_db) / 80.0 / s_eq if s_eq > 0 else math.inf
                factor = 10.0 ** min(expo, 300.0)  # acotado para no desbordar float
                fc_centro = fc * factor if tipo == "LS" else fc / factor
            w0 = 2 * math.pi * fc_centro / fs
            alpha = math.sin(w0) / (2.0 * q)
    else:
        # PK: el parser exige Q.
        w0 = 2 * math.pi * fc / fs
        alpha = math.sin(w0) / (2 * q)
    beta = 2 * math.sqrt(a_coef) * alpha
    cs = math.cos(w0)
    if tipo == "PK":
        b = (1 + alpha * a_coef, -2 * cs, 1 - alpha * a_coef)
        a = (1 + alpha / a_coef, -2 * cs, 1 - alpha / a_coef)
    elif tipo in ("LS", "LSC"):
        b = (
            a_coef * ((a_coef + 1) - (a_coef - 1) * cs + beta),
            2 * a_coef * ((a_coef - 1) - (a_coef + 1) * cs),
            a_coef * ((a_coef + 1) - (a_coef - 1) * cs - beta),
        )
        a = (
            (a_coef + 1) + (a_coef - 1) * cs + beta,
            -2 * ((a_coef - 1) + (a_coef + 1) * cs),
            (a_coef + 1) + (a_coef - 1) * cs - beta,
        )
    elif tipo in ("HS", "HSC"):
        b = (
            a_coef * ((a_coef + 1) + (a_coef - 1) * cs + beta),
            -2 * a_coef * ((a_coef - 1) + (a_coef + 1) * cs),
            a_coef * ((a_coef + 1) + (a_coef - 1) * cs - beta),
        )
        a = (
            (a_coef + 1) - (a_coef - 1) * cs + beta,
            2 * ((a_coef - 1) - (a_coef + 1) * cs),
            (a_coef + 1) - (a_coef - 1) * cs - beta,
        )
    else:
        raise ValueError(f"Tipo de filtro sin biquad de preamp: {tipo}")
    a0 = a[0]
    return (a[0] / a0, a[1] / a0, a[2] / a0), (b[0] / a0, b[1] / a0, b[2] / a0)


def _magnitud_db(a, b, frec: float, fs: float = FS_CALCULO) -> float:
    """Magnitud en dB de la respuesta del biquad en `frec`."""
    angulo = -2 * math.pi * frec / fs
    z = complex(math.cos(angulo), math.sin(angulo))  # z^-1
    z2 = z * z
    num = b[0] + b[1] * z + b[2] * z2
    den = a[0] + a[1] * z + a[2] * z2
    if abs(den) < 1e-300:
        return -300.0
    return 20 * math.log10(abs(num) / abs(den))


def _filtros_para_preamp(filtros) -> list:
    """Filtros activos PK/LS/HS/LSC/HSC; los shelves aceptan `q` ausente
    (APO usa S = 0.9), PK exige Q."""
    return [
        f
        for f in filtros
        if f.activo and f.tipo in TIPOS_PREAMP and f.fc and f.gain is not None
        and (f.q is not None or f.tipo != "PK")
    ]


def respuesta_combinada_db(filtros) -> list:
    """Suma de los dB de cada filtro activo PK/LS/HS en la grilla de 4096 puntos."""
    total = [0.0] * PUNTOS_GRILLA
    for filtro in _filtros_para_preamp(filtros):
        a, b = _coeficientes_biquad(filtro.tipo, filtro.fc, filtro.gain, filtro.q)
        for i, frec in enumerate(_GRILLA):
            total[i] += _magnitud_db(a, b, frec)
    return total


def calcular_pico_db(filtros) -> float:
    """Pico (máximo) de la respuesta combinada, en dB."""
    return max(respuesta_combinada_db(filtros))


def evaluar_preamp(perfil: PerfilParseado) -> ResultadoPreamp:
    """Calcula pico, preamp necesario y propuesta según ESPECIFICACION 3.2."""
    advertencias = []
    for filtro in perfil.filtros:
        if filtro.activo and filtro.tipo in TIPOS_SOLO_FC:
            advertencias.append(
                f"Filtro {filtro.tipo} de la línea {filtro.numero_linea}: "
                "no entra en el cálculo del preamp."
            )
    for numero, texto in perfil.lineas_invalidas:
        advertencias.append(f"Línea {numero} no válida: {texto}")

    pico_db = calcular_pico_db(perfil.filtros)
    if pico_db <= 0.05:
        necesario = None
    else:
        necesario = math.floor(-pico_db * 10 - 1e-9) / 10

    actual = perfil.preamp
    propuesta = None
    motivo = None
    if necesario is not None:
        if actual is None:
            propuesta, motivo = necesario, "falta"
        elif actual > necesario + 0.05:
            propuesta, motivo = necesario, "insuficiente"

    return ResultadoPreamp(
        pico_db=pico_db,
        necesario=necesario,
        preamp_actual=actual,
        propuesta=propuesta,
        motivo=motivo,
        advertencias=advertencias,
    )


def aplicar_preamp_al_texto(texto: str, valor: float) -> str:
    """Reemplaza la primera línea `Preamp:` o la inserta al inicio."""
    lineas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    nueva = f"Preamp: {_formatear_db(valor)} dB"
    for i, linea in enumerate(lineas):
        if _RE_PREAMP.match(linea.split("#", 1)[0]):
            lineas[i] = nueva
            return "\n".join(lineas)
    lineas.insert(0, nueva)
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Perfiles incluidos (ESPECIFICACION 3.3)
# ---------------------------------------------------------------------------

def _formatear_fc(fc: float) -> str:
    return str(int(fc)) if float(fc).is_integer() else f"{fc:.1f}"


def generar_perfil_incluido(ganancias: list, nombre: str | None = None) -> str:
    """Arma el texto de un perfil incluido de 10 bandas con preamp calculado."""
    if len(ganancias) != len(FRECUENCIAS_INCLUIDOS):
        raise ValueError("Un perfil incluido debe tener 10 ganancias")
    etiqueta = nombre if nombre else "perfil incluido"
    lineas = [f"# WZ Switch - {etiqueta} - generico, Q 1.41, 10 bandas"]
    for i, (fc, ganancia) in enumerate(zip(FRECUENCIAS_INCLUIDOS, ganancias), 1):
        lineas.append(
            f"Filter {i}: ON PK Fc {_formatear_fc(fc)} Hz "
            f"Gain {_formatear_db(ganancia)} dB Q 1.41"
        )
    texto = "\n".join(lineas) + "\n"
    evaluacion = evaluar_preamp(parsear_texto(texto))
    if evaluacion.necesario is not None:
        lineas.insert(1, f"Preamp: {_formatear_db(evaluacion.necesario)} dB")
        texto = "\n".join(lineas) + "\n"
    return texto


def generar_plano() -> str:
    """Texto del perfil Plano (sin filtros)."""
    return "# WZ Switch - Plano (sin filtros)\n"


def es_incluido_conocido(nombre: str) -> bool:
    return any(inc["archivo"] == nombre for inc in INCLUIDOS)


def datos_incluido(nombre: str) -> dict | None:
    """Datos del incluido (archivo, nombre, categoria, ganancias) o None."""
    for inc in INCLUIDOS:
        if inc["archivo"] == nombre:
            return inc
    return None


def sembrar_incluidos(rutas) -> list:
    """Crea en `perfiles_dir` los incluidos que falten; nunca sobrescribe.

    Lanza `PermissionError` (u otro `OSError`) si no puede escribir, para que
    el servicio lo traduzca. Devuelve la lista de archivos creados.
    """
    if rutas.perfiles_dir is None:
        raise ValueError(
            "Equalizer APO no está instalado o no se encontró su carpeta de configuración."
        )
    carpeta = Path(rutas.perfiles_dir)
    carpeta.mkdir(parents=True, exist_ok=True)
    creados = []
    for inc in INCLUIDOS:
        destino = carpeta / inc["archivo"]
        if destino.exists():
            continue
        if inc["ganancias"]:
            # Comentario en ASCII (el nombre de archivo no lleva acentos).
            texto = generar_perfil_incluido(inc["ganancias"], Path(inc["archivo"]).stem)
        else:
            texto = generar_plano()
        destino.write_text(texto, encoding="ascii")
        creados.append(inc["archivo"])
    return creados