"""Modelos de datos simples (dataclasses), sin lógica de archivos."""

from dataclasses import dataclass, field


@dataclass
class Filtro:
    """Una línea `Filter:` parseada."""

    indice: int
    activo: bool
    tipo: str
    fc: float | None
    gain: float | None
    q: float | None
    linea: str
    numero_linea: int


@dataclass
class PerfilParseado:
    """Resultado de parsear un archivo de perfil."""

    preamp: float | None
    filtros: list
    lineas_invalidas: list  # lista de (numero_linea, texto)
    directivas_desconocidas: list  # lista de (numero_linea, texto)


@dataclass
class ResultadoPreamp:
    """Evaluación del preamp de un perfil."""

    pico_db: float
    necesario: float | None
    preamp_actual: float | None
    propuesta: float | None
    motivo: str | None  # "falta", "insuficiente" o None
    advertencias: list = field(default_factory=list)


@dataclass
class Salida:
    """Una salida de audio de Windows."""

    guid: str
    nombre: str
    es_predeterminada: bool = False
    tiene_apo: bool = False


@dataclass
class Resultado:
    """Resultado de una operación del servicio.

    `codigo` ∈ {"ok", "requiere_confirmacion", "no_encontrado", "validacion",
    "error"}.
    """

    ok: bool
    codigo: str
    mensaje: str
    datos: dict = field(default_factory=dict)


def resultado_ok(mensaje: str = "", datos: dict | None = None) -> Resultado:
    return Resultado(True, "ok", mensaje, datos or {})


def resultado_error(mensaje: str, codigo: str = "error", datos: dict | None = None) -> Resultado:
    return Resultado(False, codigo, mensaje, datos or {})


def resultado_confirmacion(mensaje: str, datos: dict | None = None) -> Resultado:
    """Resultado intermedio: la operación necesita confirmación del usuario."""
    return Resultado(False, "requiere_confirmacion", mensaje, datos or {})