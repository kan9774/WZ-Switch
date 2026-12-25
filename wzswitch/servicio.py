"""Capa de servicio: orquesta la lógica de negocio para la UI y la CLI (S10).

Cada operación de escritura devuelve un `Resultado`. Las operaciones de lectura
devuelven datos planos (`dict`/`list`). El estado se carga de `estado.json` y se
guarda de forma atómica; `config_apo`, `importar` y `eliminar` ya guardan el
estado cuando la operación tiene éxito.

Los incluidos se siembran "best effort" antes de listar o aplicar: en una
instalación real con `C:\\Program Files` eso puede fallar por permisos (lo resuelve
el asistente de primer uso del Paso 4); en pruebas con `--config-dir` temporal la
siembra funciona y los incluidos aparecen.
"""

import shutil
import subprocess
from pathlib import Path

from . import config_apo, eliminar as eliminar_mod, importar as importar_mod
from . import instalacion as instalacion_mod
from . import registro_apo as registro_apo_mod
from .catalogo import listar_perfiles as _listar_crudo
from .dispositivos import listar_salidas as _listar_salidas_crudo
from .dispositivos import aplicar_salida as _aplicar_salida
from .estado import cargar_estado, guardar_estado, volumen_es_valido
from .modelos import Resultado, resultado_confirmacion, resultado_error, resultado_ok
from .perfiles import (
    es_incluido_conocido,
    parsear_archivo,
    sembrar_incluidos,
)
from .rutas import detectar_apo, resolver_rutas

_PLANO = "Plano.txt"


def _resolver_estado(rutas, estado):
    return estado if estado is not None else cargar_estado(rutas)


def _asegurar_incluidos(rutas) -> None:
    """Siembra los incluidos si se puede; nunca lanza."""
    if rutas.perfiles_dir is None:
        return
    try:
        sembrar_incluidos(rutas)
    except (ValueError, PermissionError, OSError):
        pass


def _perfil_existe(rutas, archivo: str) -> bool:
    if rutas.perfiles_dir is None or not archivo:
        return False
    return (Path(rutas.perfiles_dir) / archivo).is_file()


def _tiene_filtros(rutas, archivo: str) -> bool:
    if not _perfil_existe(rutas, archivo):
        return False
    try:
        perfil = parsear_archivo(Path(rutas.perfiles_dir) / archivo)
    except (OSError, ValueError):
        return False
    return any(filtro.activo for filtro in perfil.filtros)


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def obtener_estado(rutas, estado=None) -> dict:
    """Devuelve el estado actual como `dict`."""
    return _resolver_estado(rutas, estado)


def obtener_info_apo() -> dict:
    """Información de instalación de Equalizer APO (solo lectura del registro).

    Devuelve `{"instalado", "install_dir", "config_dir", "version"}`. La UI la
    usa para el estado general y las acciones de configuración; no escribe nada.
    """
    return detectar_apo()


def listar_perfiles(rutas, estado=None) -> list:
    """Lista de perfiles ordenada, marcando `activo` y `es_ultimo`."""
    _asegurar_incluidos(rutas)
    estado = _resolver_estado(rutas, estado)
    perfiles = _listar_crudo(rutas)
    activo = estado.get("perfil_activo")
    ultimo = estado.get("ultimo_perfil")
    for perfil in perfiles:
        perfil["activo"] = perfil["archivo"] == activo
        perfil["es_ultimo"] = perfil["archivo"] == ultimo
    return perfiles


def listar_salidas(rutas) -> list:
    """Lista de salidas de audio activas (`Salida`)."""
    return _listar_salidas_crudo(rutas)


def perfil_existe(rutas, archivo: str) -> bool:
    """True si el perfil `archivo` existe en `perfiles_dir` (solo lectura)."""
    return _perfil_existe(rutas, archivo)


def contar_respaldos(rutas) -> int:
    """Cantidad de respaldos fechados de config.txt (para habilitar deshacer)."""
    return config_apo.contar_respaldos(rutas)


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------

def aplicar_perfil(rutas, archivo: str, forzar: bool = False, estado=None, salidas=None):
    estado = _resolver_estado(rutas, estado)
    problema = _validar_salida(rutas, estado, salidas)
    if problema is not None:
        return problema
    _asegurar_incluidos(rutas)
    return config_apo.aplicar_perfil_a_config(rutas, estado, archivo, forzar=forzar)


def deshacer(rutas, forzar: bool = False, estado=None, salidas=None):
    estado = _resolver_estado(rutas, estado)
    problema = _validar_salida(rutas, estado, salidas)
    if problema is not None:
        return problema
    return config_apo.deshacer(rutas, estado, forzar=forzar)


def volumen(rutas, valor, forzar: bool = False, estado=None, salidas=None):
    """Fija el volumen extra global (M9) y lo aplica por el flujo normal de 5.1.

    `valor` debe estar entre 0 y +6 dB en pasos de 0,5; si no, `validacion` y no
    se toca nada. Sin perfil activo solo guarda el valor en `estado.json` (se
    aplicará en el próximo perfil). Con perfil activo reescribe `config.txt`
    (respaldo, aviso externo y no-op incluidos).
    """
    if not volumen_es_valido(valor):
        return resultado_error(
            "El volumen extra debe estar entre 0 y +6 dB, en pasos de 0,5.",
            "validacion",
        )
    valor = float(valor)
    estado = _resolver_estado(rutas, estado)
    archivo = estado.get("perfil_activo")
    if archivo:
        problema = _validar_salida(rutas, estado, salidas)
        if problema is not None:
            return problema
        anterior = estado.get("volumen_extra_db")
        estado["volumen_extra_db"] = valor
        resultado = config_apo.aplicar_perfil_a_config(
            rutas, estado, archivo, forzar=forzar
        )
        if not resultado.ok and resultado.codigo != "ok":
            # Si la escritura no se hizo, no se deja el valor cambiado en memoria.
            estado["volumen_extra_db"] = anterior
        return resultado
    estado["volumen_extra_db"] = valor
    guardar_estado(rutas, estado)
    return resultado_ok(
        f"Volumen extra: +{valor:.1f} dB (se aplicará al próximo perfil).",
        {"volumen_extra_db": valor, "aplicado": False},
    )


def previsualizar_importacion(rutas, origen):
    """Valida un perfil externo y devuelve la propuesta de preamp, sin escribir.

    Fachada de `importar.previsualizar_importacion` (S10): la UI la usa para
    armar el diálogo de importación antes de copiar nada.
    """
    return importar_mod.previsualizar_importacion(rutas, origen)


def importar_perfil(
    rutas,
    origen,
    nombre=None,
    modelo=None,
    preamp: str = "preguntar",
    aplicar: bool = False,
    forzar: bool = False,
    estado=None,
):
    """Importa un perfil y, si `aplicar`, lo aplica de inmediato.

    Si la aplicación pide confirmación (config modificado por fuera), informa que
    quedó importado pero no aplicado con `codigo="requiere_confirmacion"` y
    `datos["importado"]=True`.
    """
    _asegurar_incluidos(rutas)
    estado = _resolver_estado(rutas, estado)
    resultado = importar_mod.importar_perfil(
        rutas, origen, nombre=nombre, modelo=modelo, preamp=preamp
    )
    if not resultado.ok:
        return resultado

    archivo = (resultado.datos or {}).get("archivo")
    if not aplicar:
        avisos = (resultado.datos or {}).get("advertencias") or []
        datos = {"importado": True, "archivo": archivo}
        if avisos:
            datos["advertencias"] = avisos
        mensaje = f"Perfil {archivo} importado."
        if avisos:
            mensaje += " " + " ".join(avisos)
        return resultado_ok(mensaje, datos)

    problema = _validar_salida(rutas, estado)
    if problema is not None:
        datos = dict(problema.datos or {})
        datos["importado"] = True
        datos["archivo"] = archivo
        return resultado_confirmacion(
            f"Perfil {archivo} importado pero no aplicado. {problema.mensaje}", datos
        )

    aplicacion = config_apo.aplicar_perfil_a_config(rutas, estado, archivo, forzar=forzar)
    if aplicacion.ok:
        return resultado_ok(
            f"Perfil {archivo} importado y aplicado.",
            {"importado": True, "aplicado": True, "archivo": archivo},
        )
    if aplicacion.codigo == "requiere_confirmacion":
        datos = dict(aplicacion.datos or {})
        datos["importado"] = True
        datos["archivo"] = archivo
        return resultado_confirmacion(
            f"Perfil {archivo} importado pero no aplicado. {aplicacion.mensaje}", datos
        )
    return resultado_error(
        f"Perfil {archivo} importado pero no aplicado. {aplicacion.mensaje}",
        aplicacion.codigo,
        {"importado": True, "archivo": archivo},
    )


def eliminar_perfil(rutas, archivo: str, forzar: bool = False, estado=None, salidas=None):
    estado = _resolver_estado(rutas, estado)
    problema = _validar_salida(rutas, estado, salidas)
    if problema is not None:
        return problema
    return eliminar_mod.eliminar_perfil(rutas, estado, archivo, forzar=forzar)


def elegir_salida(rutas, guid: str, estado=None):
    """Cambia la salida predeterminada y, si tiene éxito, guarda `estado.salida`."""
    estado = _resolver_estado(rutas, estado)
    resultado = _aplicar_salida(guid, rutas)
    if not resultado.ok:
        return resultado  # no se toca el estado
    estado["salida"] = guid
    guardar_estado(rutas, estado)
    return resultado


# ---------------------------------------------------------------------------
# Validación de la salida guardada y operaciones de salida (M1, ESPECIFICACION 5.1)
# ---------------------------------------------------------------------------

def _validar_salida(rutas, estado: dict, salidas=None):
    """None o `Resultado` `requiere_confirmacion` con `motivo="salida_invalida"`.

    Si `estado["salida"]` tiene un GUID válido pero la lista de salidas (la
    inyectada en `salidas` o la enumerada) no lo contiene, la salida guardada
    desapareció (desconectada o GUID cambiado). Un fallo de enumeración no
    bloquea la escritura.
    """
    guid = config_apo._guid_salida(estado)
    if guid is None:
        return None
    if salidas is None:
        try:
            salidas = listar_salidas(rutas)
        except Exception:
            return None
    if salidas is None:
        return None
    for salida in salidas:
        if getattr(salida, "guid", None) == guid:
            return None
    return resultado_confirmacion(
        f"La salida guardada (GUID {guid}) ya no está conectada.",
        {"motivo": "salida_invalida", "guid": guid},
    )


def reapuntar_salida(rutas, estado=None, salidas=None) -> Resultado:
    """Re-apunta la salida: usa la predeterminada o la primera disponible.

    Aplica la salida elegida como predeterminada de Windows (`_aplicar_salida`)
    y guarda el GUID en `estado["salida"]`.
    """
    if salidas is None:
        try:
            salidas = listar_salidas(rutas)
        except Exception:
            salidas = []
    if not salidas:
        return resultado_error("No hay salidas de audio activas.")
    salida = next((s for s in salidas if s.es_predeterminada), salidas[0])
    resultado = _aplicar_salida(salida.guid, rutas)
    if not resultado.ok:
        return resultado
    estado = _resolver_estado(rutas, estado)
    estado["salida"] = salida.guid
    guardar_estado(rutas, estado)
    return resultado_ok(
        f"Salida re-apuntada a {salida.nombre}.",
        {"salida": salida.guid, "nombre": salida.nombre},
    )


def olvidar_salida(rutas, estado=None) -> Resultado:
    """Aplica global: `estado["salida"]` pasa a None (sin línea `Device:`)."""
    estado = _resolver_estado(rutas, estado)
    estado["salida"] = None
    guardar_estado(rutas, estado)
    return resultado_ok(
        "Salida global: no se escribe ninguna línea Device.",
        {"salida": None},
    )


def encender_eq(rutas, forzar: bool = False, estado=None, salidas=None):
    """Activa el EQ con el último perfil válido, si no `Juego.txt`, si no el primero con filtros."""
    estado = _resolver_estado(rutas, estado)
    problema = _validar_salida(rutas, estado, salidas)
    if problema is not None:
        return problema
    _asegurar_incluidos(rutas)

    ultimo = estado.get("ultimo_perfil")
    objetivo = None
    if ultimo and ultimo != _PLANO and _tiene_filtros(rutas, ultimo):
        objetivo = ultimo
    elif _perfil_existe(rutas, "Juego.txt"):
        objetivo = "Juego.txt"
    else:
        for perfil in _listar_crudo(rutas):
            if perfil["archivo"] == _PLANO:
                continue
            if _tiene_filtros(rutas, perfil["archivo"]):
                objetivo = perfil["archivo"]
                break

    if objetivo is None:
        return resultado_error("No hay ningún perfil con filtros para activar.")

    return config_apo.aplicar_perfil_a_config(rutas, estado, objetivo, forzar=forzar)


def apagar_eq(rutas, forzar: bool = False, estado=None, salidas=None):
    """Apaga el EQ aplicando `Plano.txt`; si ya está apagado, no escribe nada."""
    estado = _resolver_estado(rutas, estado)
    if not estado.get("eq_encendido"):
        return resultado_ok("El EQ ya está apagado.", {"encendido": False})
    problema = _validar_salida(rutas, estado, salidas)
    if problema is not None:
        return problema
    _asegurar_incluidos(rutas)
    return config_apo.aplicar_perfil_a_config(rutas, estado, _PLANO, forzar=forzar)


def alternar_eq(rutas, forzar: bool = False, estado=None, salidas=None):
    estado = _resolver_estado(rutas, estado)
    if estado.get("eq_encendido"):
        return apagar_eq(rutas, forzar=forzar, estado=estado, salidas=salidas)
    return encender_eq(rutas, forzar=forzar, estado=estado, salidas=salidas)


def siguiente_perfil(rutas, forzar: bool = False, estado=None, salidas=None):
    """Cicla al siguiente perfil de la lista (con vuelta al inicio) y lo aplica."""
    estado = _resolver_estado(rutas, estado)
    problema = _validar_salida(rutas, estado, salidas)
    if problema is not None:
        return problema
    _asegurar_incluidos(rutas)
    perfiles = _listar_crudo(rutas)

    # ESPECIFICACION 5.4: cicla solo entre perfiles con filtros (excluye Plano).
    nombres = [
        p["archivo"] for p in perfiles if _tiene_filtros(rutas, p["archivo"])
    ]
    if not nombres:
        return resultado_error("No hay perfiles con filtros para ciclar.")

    actual = estado.get("perfil_activo")
    if actual == _PLANO:
        indice = -1  # el actual es Plano: va al primero con filtros
    elif actual in nombres:
        indice = nombres.index(actual)
    elif estado.get("ultimo_perfil") in nombres:
        indice = nombres.index(estado.get("ultimo_perfil"))
    else:
        indice = -1
    siguiente = nombres[(indice + 1) % len(nombres)]
    return config_apo.aplicar_perfil_a_config(rutas, estado, siguiente, forzar=forzar)


# ---------------------------------------------------------------------------
# Configuración del equipo (Paso 4, ruta A)
# ---------------------------------------------------------------------------

def marcar_reinicio_pendiente(rutas, pendiente: bool = True):
    """Guarda si falta un reinicio («Más tarde», ESPECIFICACION 7.3/8.3) para
    que la app retome la comprobación cuando se abra a mano."""
    estado = _resolver_estado(rutas, None)
    estado["reinicio_pendiente"] = bool(pendiente)
    guardar_estado(rutas, estado)
    return estado["reinicio_pendiente"]


def configurar_equipo(rutas, estado=None, procesos=None):
    """Configuración de primer uso (T6, ruta A — ESPECIFICACION 7.3/8.3).

    Proceso normal: guardia M4 (si COD/launcher está abierto, pedir cerrarlo)
    → detección M3 (clave **y** archivos reales) → helper elevado (un solo
    UAC: instala en silencio si falta y concede permisos `icacls`; con APO ya
    instalado no reinstala) → sembrar incluidos → aplicar `Juego` → marcar
    `primer_uso_completo`. Nunca escribe `FxProperties` ni activa endpoints:
    la salida la marca el usuario en el selector oficial. Si la clave de
    registro quedó huérfana, solo avisa (M3): nunca borra nada del registro.

    `procesos` es inyectable para pruebas (pares `(nombre, ruta)`).
    """
    estado = _resolver_estado(rutas, estado)
    if estado.get("primer_uso_completo"):
        return resultado_ok("El equipo ya está configurado.", {"ya_configurado": True})

    # M4: el juego o el launcher deben estar cerrados antes de instalar.
    if procesos is None:
        procesos = instalacion_mod.listar_procesos()
    abiertos = instalacion_mod.juegos_abiertos(procesos)
    if abiertos:
        return resultado_error(
            "Cerrá el juego antes de continuar: " + ", ".join(abiertos) + ".",
            datos={"procesos": abiertos},
        )

    # M3: instalación real. Clave huérfana: solo aviso, nunca se borra.
    info = registro_apo_mod.estado_instalacion()
    if info.get("huerfana"):
        return resultado_error(
            info.get("mensaje")
            or "La clave de registro de Equalizer APO quedó huérfana.",
            datos={"huerfana": True},
        )

    aviso_limitado = ""
    if info.get("version_soportada") is False:
        # Modo limitado (ESPECIFICACION 2.1): se avisa, no se instala nada.
        aviso_limitado = (info.get("mensaje") or "").strip() + " "

    # Un solo UAC: el helper elevado instala APO si falta y concede permisos
    # de escritura (si APO ya está instalado, solo hace los permisos: no
    # reinstala ni toca la activación). El usuario se obtiene con whoami
    # ANTES de elevar (7.3).
    try:
        usuario = instalacion_mod.obtener_usuario()
    except (OSError, subprocess.TimeoutExpired) as error:
        return resultado_error(f"No se pudo obtener el usuario de Windows: {error}")
    if not usuario:
        return resultado_error("No se pudo obtener el usuario de Windows.")

    instalacion_mod.borrar_setup_resultado(rutas.data_dir)
    lanzado, mensaje = instalacion_mod.lanzar_helper(usuario, rutas.data_dir)
    if not lanzado:
        return resultado_error(
            mensaje or "No se pudo lanzar el asistente de configuración."
        )
    resultado_helper = instalacion_mod.esperar_resultado_helper(rutas.data_dir)
    if resultado_helper is None:
        return resultado_error(
            "El asistente de configuración no respondió. Reintentá desde la app."
        )
    if not resultado_helper.get("ok"):
        return resultado_error(
            resultado_helper.get("mensaje") or "La configuración falló.",
            datos={"paso": resultado_helper.get("paso")},
        )
    if not info.get("instalado"):
        # APO recién instalado: volver a resolver rutas (la carpeta de
        # configuración pudo aparecer con la instalación).
        rutas = resolver_rutas(data_dir=rutas.data_dir)
        info = registro_apo_mod.estado_instalacion()

    # Primer uso (7.3): el aplicado conserva el config.txt original en
    # `backups\config_original.txt` y deja `Juego` activo.
    if rutas.perfiles_dir is None:
        return resultado_error("No hay carpeta de perfiles disponible.")
    try:
        sembrar_incluidos(rutas)
    except (ValueError, PermissionError, OSError) as error:
        return resultado_error(
            f"No se pudieron crear los perfiles incluidos: {error}",
            datos={"paso": "perfiles"},
        )

    aplicacion = config_apo.aplicar_perfil_a_config(rutas, estado, "Juego.txt")
    if not aplicacion.ok:
        return aplicacion  # incluye requiere_confirmacion (config modificado por fuera)

    estado["primer_uso_completo"] = True
    estado["version_apo_configurada"] = info.get("version")
    guardar_estado(rutas, estado)

    mensaje = aviso_limitado + "Equipo configurado. Marcá tu salida en el selector de Equalizer APO."
    return resultado_ok(
        mensaje,
        {
            "requiere_selector": True,
            "install_dir": info.get("install_dir"),
            "config_dir": info.get("config_dir") or str(rutas.config_dir),
            "version": info.get("version"),
            "juego_aplicado": True,
        },
    )


def desinstalar_equipo(rutas, borrar_datos: bool = False):
    """Desinstalación segura verificada de Equalizer APO (M7).

    Restaura `config_original.txt` en `config.txt`, ejecuta el desinstalador
    oficial en silencio mediante el helper elevado (`--desinstalar`) y verifica
    que no queden dispositivos con APO ni claves huérfanas. Conserva SIEMPRE la
    carpeta de datos `%LocalAppData%\\WZSwitch` (respaldos, papelera, catálogo)
    salvo que el usuario pida borrarla explícitamente con `borrar_datos=True`.
    """
    instalacion_mod.borrar_setup_resultado(rutas.data_dir)
    lanzado, mensaje = instalacion_mod.lanzar_helper_desinstalacion(rutas.data_dir)
    if not lanzado:
        texto = mensaje or "No se pudo lanzar el asistente de desinstalación."
        _registrar_error_m7(rutas, texto)
        return resultado_error(texto)
    resultado_helper = instalacion_mod.esperar_resultado_helper(rutas.data_dir)
    if resultado_helper is None:
        texto = "El asistente de desinstalación no respondió. Reintentá desde la app."
        _registrar_error_m7(rutas, texto)
        return resultado_error(texto)
    if not resultado_helper.get("ok"):
        texto = resultado_helper.get("mensaje") or "La desinstalación falló."
        _registrar_error_m7(
            rutas, f"[{resultado_helper.get('paso')}] {texto}"
        )
        return resultado_error(
            texto,
            datos={"paso": resultado_helper.get("paso")},
        )
    datos = {"datos_conservados": not borrar_datos}
    mensaje_final = resultado_helper.get("mensaje") or "Equalizer APO se desinstaló."
    if borrar_datos:
        ok, error = _borrar_carpeta_datos(rutas)
        if not ok:
            texto = (
                "Equalizer APO se desinstaló, pero no se pudieron borrar los datos "
                f"de WZ Switch: {error}"
            )
            _registrar_error_m7(rutas, texto)
            return resultado_error(texto, datos=datos)
        mensaje_final += " Se borraron los datos y respaldos de WZ Switch."
    else:
        mensaje_final += (
            " Se conservaron los datos y respaldos de WZ Switch en "
            f"{rutas.data_dir}."
        )
    return resultado_ok(mensaje_final, datos)


def _borrar_carpeta_datos(rutas) -> tuple[bool, str | None]:
    """Borra la carpeta de datos de WZ Switch solo si existe; nunca eleva."""
    try:
        carpeta_datos = Path(rutas.data_dir)
        if carpeta_datos.exists():
            shutil.rmtree(carpeta_datos)
    except OSError as error:
        return False, str(error)
    return True, None


def borrar_datos_wzswitch(rutas):
    """Borra los datos y respaldos de WZ Switch tras un pedido explícito.

    No toca Equalizer APO ni su desinstalador; se ofrece por separado al
    terminar la desinstalación (M7) para que conservar respaldos sea el
    comportamiento por defecto.
    """
    ok, error = _borrar_carpeta_datos(rutas)
    if not ok:
        texto = f"No se pudieron borrar los datos de WZ Switch: {error}"
        _registrar_error_m7(rutas, texto)
        return resultado_error(texto)
    return resultado_ok("Se borraron los datos y respaldos de WZ Switch.")


def _registrar_error_m7(rutas, texto: str) -> None:
    """Agrega el detalle de un fallo de desinstalación a `registro.log`."""
    try:
        from .rutas import registrar_error

        registrar_error(rutas, f"M7 desinstalar: {texto}")
    except Exception:
        pass


def comprobar_reinicio_pendiente(rutas, salidas=None):
    """Retoma la comprobación al abrir la app con un reinicio pendiente (7.3).

    Solo lectura: si `reinicio_pendiente` está marcado, verifica si APO quedó
    activo en la salida guardada. Devuelve `{"pendiente": False}` si no hace
    falta; si falta, incluye además `"salida"` (objeto `Salida` o `None`) y
    `"activo"` (bool). `salidas` es inyectable para pruebas.
    """
    estado = _resolver_estado(rutas, None)
    if not estado.get("reinicio_pendiente"):
        return {"pendiente": False}
    if salidas is None:
        salidas = listar_salidas(rutas)
    guia = estado.get("salida")
    salida = None
    for candidato in salidas:
        if guia is not None and candidato.guid == guia:
            salida = candidato
            break
    if salida is None and salidas:
        # La salida guardada ya no existe: se usa la predeterminada como referencia.
        salida = next((s for s in salidas if s.es_predeterminada), salidas[0])
    return {
        "pendiente": True,
        "salida": salida,
        "activo": salida is not None and salida.tiene_apo,
    }


def comprobacion_basica(rutas, salidas=None):
    """Chequeo básico de M6 (ESPECIFICACION 7.3; el diagnóstico completo es M6).

    Solo lectura: APO instalado, activo en la salida elegida y `config.txt`
    válido. `salidas` es inyectable para pruebas; si no se pasa, se enumeran.
    Devuelve un `dict` con `instalado`, `version`, `salida`, `activo` y
    `config_valido`.
    """
    info = obtener_info_apo()
    estado = _resolver_estado(rutas, None)
    guia = estado.get("salida")
    if salidas is None:
        try:
            salidas = listar_salidas(rutas)
        except Exception:
            salidas = []
    salida = None
    for candidato in salidas:
        if guia is not None and candidato.guid == guia:
            salida = candidato
            break
    if salida is None and salidas:
        salida = next((s for s in salidas if s.es_predeterminada), salidas[0])
    return {
        "instalado": bool(info.get("instalado")),
        "version": info.get("version"),
        "salida": salida.nombre if salida is not None else None,
        "activo": salida is not None and salida.tiene_apo,
        "config_valido": config_apo.config_valido(rutas),
    }


def _chequeo(identificador: str, titulo: str, estado: str, detalle: str) -> dict:
    """Un chequeo del diagnóstico M6 (`estado` ∈ ok/aviso/error)."""
    return {
        "id": identificador,
        "titulo": titulo,
        "estado": estado,
        "detalle": detalle,
    }


def _mismo_guid(uno, otro) -> bool:
    """Compara GUID de salida tolerando llaves y mayúsculas (M1)."""
    if not uno or not otro:
        return False
    return str(uno).strip("{}").lower() == str(otro).strip("{}").lower()


def diagnostico(rutas, salidas=None, info_apo=None, existe_archivo=None) -> dict:
    """Diagnóstico completo de M6, chequeo por chequeo y en solo lectura.

    Revisa: APO instalado (binarios + versión, M3), EQ activo en la salida
    elegida (`FxProperties` vía `Salida.tiene_apo`), `config.txt` válido y
    apuntando a un perfil existente, hash guardado vs actual, respaldos
    disponibles y cantidad de perfiles.

    `salidas`, `info_apo` y `existe_archivo` son inyectables para pruebas
    (nunca se toca el registro, el audio ni archivos reales desde acá).
    Devuelve `{"ok", "problemas", "avisos", "chequeos": [...]}`.
    """
    estado = _resolver_estado(rutas, None)
    if info_apo is None:
        info_apo = obtener_info_apo()
    if salidas is None:
        try:
            salidas = listar_salidas(rutas)
        except Exception:
            salidas = []
    chequeos = []

    # 1) APO instalado de verdad (clave + archivos) y versión.
    info = registro_apo_mod.evaluar_instalacion(info_apo, existe_archivo)
    if info["huerfana"]:
        chequeos.append(
            _chequeo("apo", "Equalizer APO instalado", "error", info["mensaje"])
        )
    elif not info["instalado"]:
        chequeos.append(
            _chequeo(
                "apo",
                "Equalizer APO instalado",
                "error",
                "No se encontró Equalizer APO instalado. Configuralo desde la app.",
            )
        )
    elif info["version_soportada"] is False:
        chequeos.append(
            _chequeo(
                "apo",
                "Equalizer APO instalado",
                "aviso",
                f"Instalado (versión {info['version']}), pero WZ Switch está "
                "probado con Equalizer APO 1.4.2.",
            )
        )
    elif info["version_soportada"] is None:
        chequeos.append(
            _chequeo(
                "apo",
                "Equalizer APO instalado",
                "aviso",
                "Instalado, pero no se pudo leer la versión.",
            )
        )
    else:
        chequeos.append(
            _chequeo(
                "apo",
                "Equalizer APO instalado",
                "ok",
                f"Instalado (versión {info['version']}).",
            )
        )

    # 2) EQ activo en la salida elegida; si no hay una guardada, la predeterminada.
    guia = estado.get("salida")
    salida = None
    if guia is not None:
        salida = next(
            (s for s in salidas if _mismo_guid(getattr(s, "guid", None), guia)), None
        )
        if salida is None:
            chequeos.append(
                _chequeo(
                    "salida",
                    "EQ activo en la salida elegida",
                    "error",
                    "La salida guardada no está conectada. Conectá los audífonos "
                    "o elegí otra salida.",
                )
            )
        elif not salida.tiene_apo:
            chequeos.append(
                _chequeo(
                    "salida",
                    "EQ activo en la salida elegida",
                    "error",
                    f"El EQ no está activo en «{salida.nombre}». Marcá la salida "
                    "en el selector de Equalizer APO.",
                )
            )
        else:
            chequeos.append(
                _chequeo(
                    "salida",
                    "EQ activo en la salida elegida",
                    "ok",
                    f"Activo en «{salida.nombre}».",
                )
            )
    else:
        salida = next(
            (s for s in salidas if s.es_predeterminada),
            salidas[0] if salidas else None,
        )
        if salida is None:
            chequeos.append(
                _chequeo(
                    "salida",
                    "EQ activo en la salida elegida",
                    "error",
                    "No se encontraron salidas de audio activas. Revisá que los "
                    "audífonos estén conectados.",
                )
            )
        elif not salida.tiene_apo:
            chequeos.append(
                _chequeo(
                    "salida",
                    "EQ activo en la salida elegida",
                    "error",
                    f"El EQ no está activo en la salida predeterminada "
                    f"«{salida.nombre}». Marcala en el selector de Equalizer APO.",
                )
            )
        else:
            chequeos.append(
                _chequeo(
                    "salida",
                    "EQ activo en la salida elegida",
                    "ok",
                    f"Activo en la salida predeterminada «{salida.nombre}».",
                )
            )

    # 3) config.txt válido y apuntando a un perfil existente.
    destinos = config_apo.leer_includes(rutas)
    if destinos is None:
        chequeos.append(
            _chequeo(
                "config",
                "config.txt válido",
                "error",
                "No se encontró config.txt de Equalizer APO.",
            )
        )
    elif not destinos:
        chequeos.append(
            _chequeo(
                "config",
                "config.txt válido",
                "aviso",
                "config.txt existe pero no tiene ningún Include: no hay perfil aplicado.",
            )
        )
    else:
        ruta_config = Path(rutas.config_txt)
        base = (
            Path(rutas.config_dir) if rutas.config_dir else ruta_config.parent
        )
        faltan = [
            destino
            for destino in destinos
            if not destino or not (base / destino.replace("/", "\\")).is_file()
        ]
        if faltan:
            chequeos.append(
                _chequeo(
                    "config",
                    "config.txt válido",
                    "error",
                    "config.txt apunta a un perfil que no existe: "
                    + ", ".join(faltan),
                )
            )
        else:
            chequeos.append(
                _chequeo(
                    "config",
                    "config.txt válido",
                    "ok",
                    "config.txt válido; incluye " + ", ".join(destinos) + ".",
                )
            )

    # 4) Hash guardado en el estado vs config.txt actual.
    actual = config_apo.hash_config(rutas)
    guardado = estado.get("hash_config")
    if actual is None:
        chequeos.append(
            _chequeo(
                "hash",
                "config.txt sin cambios externos",
                "aviso",
                "No se pudo calcular el hash de config.txt.",
            )
        )
    elif guardado is None:
        chequeos.append(
            _chequeo(
                "hash",
                "config.txt sin cambios externos",
                "aviso",
                "El estado no tiene hash guardado: config.txt nunca se aplicó "
                "desde WZ Switch.",
            )
        )
    elif guardado != actual:
        chequeos.append(
            _chequeo(
                "hash",
                "config.txt sin cambios externos",
                "aviso",
                "config.txt cambió por fuera de WZ Switch (por ejemplo, Peace o "
                "el Editor de APO). Al aplicar o deshacer se pedirá confirmación.",
            )
        )
    else:
        chequeos.append(
            _chequeo(
                "hash",
                "config.txt sin cambios externos",
                "ok",
                "config.txt coincide con el último cambio hecho por WZ Switch.",
            )
        )

    # 5) Respaldos fechados disponibles para Deshacer.
    respaldos = contar_respaldos(rutas)
    if respaldos:
        chequeos.append(
            _chequeo(
                "respaldos",
                "Respaldos disponibles",
                "ok",
                f"{respaldos} respaldo(s) disponible(s) para Deshacer.",
            )
        )
    else:
        chequeos.append(
            _chequeo(
                "respaldos",
                "Respaldos disponibles",
                "aviso",
                "No hay respaldos fechados: Deshacer no tiene nada para restaurar.",
            )
        )

    # 6) Cantidad de perfiles (solo lectura: no siembra ni sincroniza catálogo).
    carpeta = Path(rutas.perfiles_dir) if rutas.perfiles_dir else None
    cantidad = 0
    if carpeta is not None and carpeta.is_dir():
        cantidad = sum(1 for p in carpeta.glob("*.txt") if p.is_file())
    if cantidad == 0:
        chequeos.append(
            _chequeo(
                "perfiles",
                "Perfiles de EQ",
                "error",
                "No hay perfiles de EQ en la carpeta de configuración.",
            )
        )
    else:
        chequeos.append(
            _chequeo(
                "perfiles",
                "Perfiles de EQ",
                "ok",
                f"{cantidad} perfil(es) de EQ disponibles.",
            )
        )

    problemas = sum(1 for c in chequeos if c["estado"] == "error")
    avisos = sum(1 for c in chequeos if c["estado"] == "aviso")
    return {
        "ok": problemas == 0,
        "problemas": problemas,
        "avisos": avisos,
        "chequeos": chequeos,
    }