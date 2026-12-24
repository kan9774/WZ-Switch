"""Instalación y configuración inicial (T6, ruta A).

ESPECIFICACION 7.3: la app instala Equalizer APO en silencio con el instalador
vendorizado y el usuario marca la salida en el Device Selector oficial. Esta
app **nunca** escribe `FxProperties` ni `Child APOs`, no adapta código del
selector y no reinicia `audiosrv`.

Este módulo separa dos capas:

- Funciones **puras**: buscar y verificar el instalador, la guardia de Call
  of Duty abierto (M4), los comandos de `icacls`, los argumentos del helper
  elevado, la lectura del `setup_resultado.json` y el valor de `RunOnce`.
- Efectos de sistema (elevar, ejecutar, escribir el `RunOnce`, modo helper
  elevado): separados y con puntas de monkeypatch (`_ejecutar`,
  `_shell_execute`, `_es_admin_nativo`) para que las pruebas nunca ejecuten
  el instalador ni toquen el registro real.

Las pruebas nunca ejecutan el instalador real ni tocan el registro o el audio
real (ESPECIFICACION S12).
"""

import hashlib
import json
import os
import subprocess
import sys
import time
import winreg
from pathlib import Path

from . import util
from .rutas import directorio_recursos

# Patrón del instalador vendorizado (D3: el archivo puede llamarse
# `EqualizerAPO-x64-1.4.2.exe` o `EqualizerAPO64-1.4.2.exe`).
PATRON_INSTALADOR = "EqualizerAPO*.exe"
ENLACE_OFICIAL = "https://sourceforge.net/projects/equalizerapo/"
TAMANO_MINIMO_INSTALADOR = 1024 * 1024  # más de 1 MB

# M4: procesos del juego o del launcher que conviene cerrar antes de instalar.
NOMBRES_JUEGO = ("call of duty", "warzone", "battle.net", "blizzard")
CARPETA_JUEGO = "\\call of duty\\"

# RunOnce: única escritura propia en el registro de la app (ESPECIFICACION 7.3).
NOMBRE_RUNONCE = "WZSwitch"

_CLAVES_RESULTADO = ("ok", "paso", "mensaje")


# ------------------------------------------------------------------ instalador


def buscar_instalador(vendor_dir) -> Path | None:
    """Busca el instalador vendorizado con el patrón `EqualizerAPO*.exe`.

    Determinista: si hay varios, toma el primero por nombre. `None` si no
    hay ninguno o la carpeta no existe (la app nunca descarga el instalador).
    """
    carpeta = Path(vendor_dir)
    if not carpeta.is_dir():
        return None
    candidatos = sorted(carpeta.glob(PATRON_INSTALADOR))
    return candidatos[0] if candidatos else None


def mensaje_instalador_faltante() -> str:
    """Texto exacto de ESPECIFICACION 7.3 cuando falta el instalador."""
    return (
        "Falta el instalador de Equalizer APO en la app. Descargalo del "
        f"sitio oficial y colocarlo en la carpeta vendor: {ENLACE_OFICIAL}"
    )


def _sha256_de(ruta: Path) -> str:
    digest = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for trozo in iter(lambda: archivo.read(1024 * 1024), b""):
            digest.update(trozo)
    return digest.hexdigest()


def verificar_instalador(ruta_instalador) -> tuple[bool, str | None]:
    """Verifica que el instalador exista, pese más de 1 MB y, si existe un
    `SHA256SUMS.txt` al lado, que su hash coincida. Devuelve `(ok, mensaje)`."""
    ruta = Path(ruta_instalador)
    if not ruta.is_file():
        return False, "No se encontró el instalador de Equalizer APO."
    try:
        tamano = ruta.stat().st_size
    except OSError as error:
        return False, f"No se puede leer el instalador: {error}"
    if tamano <= TAMANO_MINIMO_INSTALADOR:
        return False, "El instalador de Equalizer APO parece incompleto (peso mínimo 1 MB)."

    sums = ruta.parent / "SHA256SUMS.txt"
    if sums.is_file():
        nombre = ruta.name.lower()
        esperado = None
        try:
            lineas = sums.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            lineas = []
        for linea in lineas:
            partes = linea.split()
            if len(partes) >= 2 and partes[-1].lower() == nombre:
                esperado = partes[0].lower()
                break
        if esperado is not None and _sha256_de(ruta) != esperado:
            return False, (
                "El instalador de Equalizer APO no pasó la verificación SHA-256 "
                "(archivo dañado o no oficial)."
            )
    return True, None


# ------------------------------------------------------------------------- M4


def juegos_abiertos(procesos) -> list:
    """Devuelve los nombres de los procesos de COD/launcher que estén abiertos.

    `procesos` es una lista de pares `(nombre, ruta_o_None)`. Función pura:
    las pruebas le inyectan la lista de procesos (M4). Un proceso cuenta si su
    nombre contiene uno de `NOMBRES_JUEGO` o su ruta contiene
    `\\Call of Duty\\`.
    """
    detectados = []
    for nombre, ruta in procesos:
        nombre_txt = str(nombre or "").lower()
        ruta_txt = str(ruta or "").lower()
        if any(fragmento in nombre_txt for fragmento in NOMBRES_JUEGO) or (
            CARPETA_JUEGO in ruta_txt
        ):
            original = str(nombre)
            if original not in detectados:
                detectados.append(original)
    return detectados


# ------------------------------------------------------------------- comandos


def comando_instalacion(instalador) -> list:
    """Argumentos de instalación silenciosa: el instalador con `/S` (elevado)."""
    return [str(instalador), "/S"]


def comandos_icacls(config_txt, perfiles_dir, usuario: str) -> list:
    """Comandos `icacls` que otorgan Modificar al usuario actual.

    ESPECIFICACION 7.3: permiso Modificar sobre `config.txt` y sobre
    `config\\wzswitch` (con herencia en la subcarpeta). No se cambian dueño
    ni permisos de toda la carpeta `config`. El usuario se obtuvo con `whoami`
    **antes** de elevar y se pasa al helper.
    """
    return [
        ["icacls", str(config_txt), "/grant", f"{usuario}:(M)"],
        ["icacls", str(perfiles_dir), "/grant", f"{usuario}:(OI)(CI)M"],
    ]


def argumentos_helper(usuario: str, data_dir) -> list:
    """Argumentos internos del helper elevado: `--configurar --usuario … --data-dir …`."""
    return [
        "--configurar",
        "--usuario",
        str(usuario),
        "--data-dir",
        str(data_dir),
    ]


# ------------------------------------------------------- setup_resultado.json


def ruta_setup_resultado(data_dir) -> Path:
    return Path(data_dir) / "setup_resultado.json"


def leer_setup_resultado(data_dir) -> dict | None:
    """Lee el `setup_resultado.json` que escribe el helper elevado.

    Devuelve `{"ok": bool, "paso": str, "mensaje": str}` o `None` si no
    existe, está corrupto o le faltan claves. Solo esas tres claves (la
    versión con `requiere_reinicio` fue descartada).
    """
    ruta = ruta_setup_resultado(data_dir)
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(datos, dict):
        return None
    if not all(clave in datos for clave in _CLAVES_RESULTADO):
        return None
    if not isinstance(datos["ok"], bool):
        return None
    return {clave: datos[clave] for clave in _CLAVES_RESULTADO}


def borrar_setup_resultado(data_dir) -> None:
    """Borra el resultado de una configuración anterior; nunca lanza."""
    try:
        ruta_setup_resultado(data_dir).unlink(missing_ok=True)
    except OSError:
        pass


# -------------------------------------------------------------------- RunOnce


def valor_runonce(app_path) -> str:
    """Valor de la entrada `RunOnce` que relanza la app una sola vez tras el reinicio."""
    return f'"{app_path}"'


# -------------------------------------------------------------- M7 desinstalación

NOMBRE_DESINSTALADOR = "Uninstall.exe"


def _parsear_comando_registro(texto) -> str | None:
    """Extrae la ruta del ejecutable de un `UninstallString` del registro."""
    limpio = str(texto or "").strip()
    if not limpio:
        return None
    if limpio.startswith('"'):
        fin = limpio.find('"', 1)
        return limpio[1:fin] if fin != -1 else limpio[1:]
    indice = limpio.lower().find(".exe")
    if indice != -1:
        return limpio[: indice + 4].strip()
    return limpio.split()[0]


def ruta_desinstalador(info_registro, existe_archivo=None) -> Path | None:
    """Localiza el desinstalador oficial de Equalizer APO (solo lectura).

    Usa `UninstallString` del registro si está en `info_registro` y, si no,
    `Uninstall.exe` dentro de `install_dir`. `existe_archivo` es inyectable
    para pruebas (nunca se ejecuta ni se toca el registro acá).
    """
    if existe_archivo is None:
        existe_archivo = os.path.isfile
    info = info_registro or {}
    candidatos = []
    ruta_registro = _parsear_comando_registro(info.get("uninstall_string"))
    if ruta_registro:
        candidatos.append(ruta_registro)
    install_dir = info.get("install_dir")
    if install_dir:
        base = str(install_dir).rstrip("\\/")
        if base:
            candidatos.append(os.path.join(base, NOMBRE_DESINSTALADOR))
            candidatos.append(os.path.join(base, NOMBRE_DESINSTALADOR.lower()))
    vistos = set()
    for candidato in candidatos:
        if candidato in vistos:
            continue
        vistos.add(candidato)
        if existe_archivo(candidato):
            return Path(candidato)
    return None


def comando_desinstalacion(desinstalador, install_dir) -> list:
    """Argumentos silenciosos del desinstalador oficial (NSIS `_?=`/`/S`)."""
    comando = [str(desinstalador), "/S"]
    if install_dir:
        comando.append(f"_?={install_dir}")
    return comando


def ejecutar_desinstalacion(desinstalador, install_dir, timeout=300) -> tuple[bool, str | None]:
    """Ejecuta el desinstalador oficial en silencio y espera el resultado."""
    try:
        proc = _ejecutar(
            comando_desinstalacion(desinstalador, install_dir), timeout=timeout
        )
    except subprocess.TimeoutExpired:
        return False, (
            "La desinstalación de Equalizer APO tardó demasiado. Cerrá el "
            "desinstalador si quedó abierto y reintentá."
        )
    except OSError as error:
        return False, f"No se pudo ejecutar el desinstalador: {error}"
    if proc.returncode in (0, 3010):
        return True, None
    return False, (
        "El desinstalador de Equalizer APO terminó con código "
        f"{proc.returncode}."
    )


def restaurar_config_original(data_dir, config_dir) -> tuple[bool, str | None]:
    """Restaura `backups\\config_original.txt` sobre `config.txt` (M7).

    Devuelve `(ok, aviso)`: si no hay original o carpeta de configuración,
    devuelve `ok=True` con un aviso y no toca `config.txt`. Nunca modifica el
    respaldo original ni otros archivos de la carpeta `config`.
    """
    original = Path(data_dir) / "backups" / "config_original.txt"
    if not config_dir:
        return True, "No hay carpeta de configuración de Equalizer APO; no se restauró config.txt."
    if not original.is_file():
        return True, "No se encontró config_original.txt; config.txt no se modificó."
    try:
        datos = original.read_bytes()
        from . import config_apo

        config_apo._escribir_bytes_atomico(Path(config_dir) / "config.txt", datos)
    except OSError as error:
        return False, f"No se pudo restaurar config.txt: {error}"
    return True, None


def verificar_desinstalacion(info_evaluado=None, salidas=None) -> dict:
    """Verifica en solo lectura que no queden restos de APO (M7).

    Comprueba que no siga instalado, que no quede una clave de registro
    huérfana y que ninguna salida activa conserve Equalizer APO. `info_evaluado`
    (salida de `registro_apo.estado_instalacion`) y `salidas` son inyectables
    para pruebas; nunca se borra ni modifica el registro.
    """
    if info_evaluado is None:
        from . import registro_apo

        info_evaluado = registro_apo.estado_instalacion()
    if salidas is None:
        from . import dispositivos

        try:
            salidas = dispositivos.listar_salidas()
        except Exception:
            salidas = []
    info = info_evaluado or {}
    activos = []
    for salida in salidas or []:
        if getattr(salida, "tiene_apo", False):
            activos.append(getattr(salida, "nombre", None) or getattr(salida, "guid", "?"))
    sigue_instalado = bool(info.get("instalado"))
    clave_huerfana = bool(info.get("huerfana")) or (
        bool(info.get("clave")) and not sigue_instalado
    )
    problemas = []
    if sigue_instalado:
        problemas.append("Equalizer APO sigue instalado.")
    if clave_huerfana:
        problemas.append(
            "Quedó una clave de registro de Equalizer APO sin archivos (huérfana)."
        )
    if activos:
        problemas.append(
            "Quedaron salidas con Equalizer APO activo: " + ", ".join(activos) + "."
        )
    return {
        "ok": not problemas,
        "problemas": problemas,
        "salidas_con_apo": activos,
        "clave_huerfana": clave_huerfana,
        "sigue_instalado": sigue_instalado,
    }


def argumentos_desinstalador(data_dir) -> list:
    """Argumentos internos del helper elevado de desinstalación (M7)."""
    return ["--desinstalar", "--data-dir", str(data_dir)]


def lanzar_helper_desinstalacion(
    data_dir, _shell=None, _ultimo_error=None
) -> tuple[bool, str | None]:
    """Relanza la app elevada para desinstalar de forma segura (M7)."""
    shell = _shell or _shell_execute
    errores = _ultimo_error or _ultimo_error_nativo
    args = argumentos_desinstalador(data_dir)
    if getattr(sys, "frozen", False):
        archivo = sys.executable
        cwd = None
        params = _params_relanzamiento(args)
    else:
        archivo = sys.executable
        cwd = str(Path(__file__).resolve().parent.parent)
        params = _params_relanzamiento(["-m", "wzswitch", *args])
    ret = shell("runas", archivo, params, cwd)
    if ret is not None and ret > 32:
        return True, None
    if errores() == 1223:
        return False, "No se hizo ningún cambio. Podés intentarlo de nuevo."
    return False, "Windows no pudo pedir el permiso de administrador."


# ------------------------------------------------------- efectos de sistema

RUTA_RUNONCE = r"Software\Microsoft\Windows\CurrentVersion\RunOnce"


def _es_admin_nativo() -> bool:
    """`IsUserAnAdmin` vía ctypes; punta de monkeypatch para pruebas."""
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (OSError, AttributeError):
        return False


def es_admin() -> bool:
    """True si el proceso actual está elevado (UAC)."""
    return _es_admin_nativo()


def _ejecutar(cmd, timeout=30):
    """Punta de monkeypatch para pruebas: nunca se ejecuta nada real desde allí."""
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def obtener_usuario() -> str:
    """Usuario Windows actual vía `whoami`; se obtiene ANTES de elevar (7.3)."""
    proc = _ejecutar(["whoami"])
    return proc.stdout.strip()


def ejecutar_instalacion(instalador, timeout=300) -> tuple[bool, str | None]:
    """Ejecuta el instalador en silencio (`/S`), elevado por el helper.

    Acepta los códigos de salida `0` (éxito) y `3010` (éxito con reinicio
    pendiente). Espera hasta 5 minutos.
    """
    try:
        proc = _ejecutar(comando_instalacion(instalador), timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, (
            "La instalación de Equalizer APO tardó demasiado. Cerrá el "
            "instalador si quedó abierto y reintentá."
        )
    except OSError as error:
        return False, f"No se pudo ejecutar el instalador: {error}"
    if proc.returncode in (0, 3010):
        return True, None
    return False, (
        "El instalador de Equalizer APO terminó con código "
        f"{proc.returncode}."
    )


def ejecutar_icacls(comandos, timeout=60) -> tuple[bool, str | None]:
    """Ejecuta los comandos `icacls` en orden; `None` si todos salen bien."""
    for cmd in comandos:
        try:
            proc = _ejecutar(cmd, timeout=timeout)
        except (subprocess.TimeoutExpired, OSError) as error:
            return False, f"No se pudieron aplicar los permisos: {error}"
        if proc.returncode != 0:
            detalle = (proc.stderr or proc.stdout or "").strip()
            return False, (
                "Windows no concedió el permiso de escritura "
                f"({detalle or 'código ' + str(proc.returncode)})."
            )
    return True, None


def _shell_execute(verb, archivo, params, cwd):
    """Punta de monkeypatch para pruebas de `lanzar_helper`."""
    import ctypes

    return ctypes.windll.shell32.ShellExecuteW(None, verb, str(archivo), str(params), cwd, 1)


def _ultimo_error_nativo():
    import ctypes

    return ctypes.windll.kernel32.GetLastError()


def _params_relanzamiento(args) -> str:
    return subprocess.list2cmdline([str(a) for a in args])


def lanzar_helper(usuario, data_dir, _shell=None, _ultimo_error=None) -> tuple[bool, str | None]:
    """Relanza la app elevada (un solo UAC) con el modo `--configurar`.

    El usuario viene de `whoami` antes de elevar. Si el usuario cancela el
    UAC (error 1223), devuelve el texto exacto de ESPECIFICACION 7.3. Este
    helper nunca escribe `config.txt` ni `estado.json`.
    """
    shell = _shell or _shell_execute
    errores = _ultimo_error or _ultimo_error_nativo
    args = argumentos_helper(usuario, data_dir)
    if getattr(sys, "frozen", False):
        archivo = sys.executable
        cwd = None
        params = _params_relanzamiento(args)
    else:
        archivo = sys.executable
        cwd = str(Path(__file__).resolve().parent.parent)
        params = _params_relanzamiento(["-m", "wzswitch", *args])
    ret = shell("runas", archivo, params, cwd)
    if ret is not None and ret > 32:
        return True, None
    if errores() == 1223:
        return False, "No se hizo ningún cambio. Podés intentarlo de nuevo."
    return False, "Windows no pudo pedir el permiso de administrador."


def comando_relanzamiento_app() -> str:
    """Comando que `RunOnce` usa para relanzar la app una sola vez."""
    if getattr(sys, "frozen", False):
        return valor_runonce(sys.executable)
    return f'"{sys.executable}" "-m" "wzswitch"'


def programar_reinicio() -> bool:
    """Escribe la entrada `RunOnce` en `HKCU` — la única escritura propia en el
    registro de la app (ESPECIFICACION 7.3); no es autoarranque."""
    try:
        clave = winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, RUTA_RUNONCE, 0, winreg.KEY_SET_VALUE
        )
        try:
            winreg.SetValueEx(
                clave, NOMBRE_RUNONCE, 0, winreg.REG_SZ, comando_relanzamiento_app()
            )
        finally:
            winreg.CloseKey(clave)
        return True
    except OSError:
        return False


def reiniciar_sistema() -> bool:
    """Reinicia Windows (ESPECIFICACION 7.3); solo se llama después de que el
    usuario elige «Reiniciar ahora» explícitamente. Punta de monkeypatch para
    pruebas: nunca se ejecuta en la suite."""
    try:
        proc = subprocess.run(
            ["shutdown", "/r", "/t", "0"], capture_output=True, timeout=30
        )
        return proc.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _ejecutar_powershell(script, timeout=30):
    """Ejecuta PowerShell con `-EncodedCommand`; punta de monkeypatch para pruebas."""
    import base64

    codificado = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", codificado],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def listar_procesos() -> list:
    """`[(nombre, ruta_o_None)]` de los procesos en ejecución, para la guardia M4.

    Si algo falla devuelve lista vacía: sin poder enumerar procesos no se
    bloquea la configuración (la guardia es best effort).
    """
    script = (
        "Get-Process -ErrorAction SilentlyContinue | ForEach-Object { "
        "$ruta = $null; try { $ruta = $_.Path } catch { }; "
        "'{0}\t{1}' -f $_.Name, $ruta }"
    )
    try:
        proc = _ejecutar_powershell(script)
    except (subprocess.TimeoutExpired, OSError):
        return []
    if getattr(proc, "returncode", 1) != 0:
        return []
    procesos = []
    for linea in (proc.stdout or "").splitlines():
        partes = linea.split("\t")
        nombre = partes[0].strip()
        if not nombre:
            continue
        ruta = partes[1].strip() if len(partes) > 1 else ""
        procesos.append((nombre, ruta or None))
    return procesos


def abrir_selector_official(install_dir) -> bool:
    """Abre el Device Selector oficial con cwd = carpeta de instalación (7.3).

    Si `/S` ya abrió su selector, se reutiliza esa ventana; si no, se lanza
    `DeviceSelector.exe` desde la carpeta de instalación. La app nunca escribe
    el registro del selector.
    """
    if not install_dir:
        return False
    carpeta = Path(install_dir)
    selector = carpeta / "DeviceSelector.exe"
    if not selector.is_file():
        return False
    try:
        subprocess.Popen([str(selector)], cwd=str(carpeta))
        return True
    except OSError:
        return False


def _directorio_vendor() -> Path:
    """Carpeta `vendor/`: empaquetada cuando la app está congelada, del repo si no."""
    return directorio_recursos() / "vendor"


def _escribir_resultado(data_dir, ok: bool, paso: str, mensaje: str) -> None:
    util.json_atomico_escribir(
        ruta_setup_resultado(data_dir),
        {"ok": ok, "paso": paso, "mensaje": mensaje},
    )


def esperar_resultado_helper(data_dir, timeout=330, intervalo=0.5) -> dict | None:
    """Espera el `setup_resultado.json` que escribe el helper elevado.

    Devuelve el dict válido o `None` si no aparece dentro del tiempo.
    """
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        datos = leer_setup_resultado(data_dir)
        if datos is not None:
            return datos
        time.sleep(intervalo)
    return None


def ejecutar_modo_helper(usuario, data_dir) -> int:
    """Cuerpo del modo helper elevado (`--configurar`, ESPECIFICACION 7.3).

    Verifica elevación → instala Equalizer APO en silencio si falta → concede
    permisos de escritura con `icacls` → escribe `setup_resultado.json` con
    `{ok, paso, mensaje}`. Nunca escribe `config.txt` ni `estado.json`. No
    activa endpoints ni escribe `FxProperties`. Devuelve 0 o 1.
    """
    data_dir = Path(data_dir)
    if not es_admin():
        _escribir_resultado(
            data_dir,
            False,
            "permiso",
            "El asistente necesita permiso de administrador. No se hizo ningún cambio.",
        )
        return 1

    from . import registro_apo

    info = registro_apo.estado_instalacion()
    if not info["instalado"]:
        instalador = buscar_instalador(_directorio_vendor())
        if instalador is None:
            _escribir_resultado(data_dir, False, "instalador", mensaje_instalador_faltante())
            return 1
        ok, mensaje = verificar_instalador(instalador)
        if not ok:
            _escribir_resultado(data_dir, False, "instalador", mensaje)
            return 1
        ok, mensaje = ejecutar_instalacion(instalador)
        if not ok:
            _escribir_resultado(data_dir, False, "instalacion", mensaje)
            return 1
        info = registro_apo.estado_instalacion()
        if not info["instalado"]:
            _escribir_resultado(
                data_dir,
                False,
                "verificacion",
                "Equalizer APO no quedó instalado correctamente. Reintentá o "
                "instalalo a mano desde el sitio oficial.",
            )
            return 1

    config_dir = info.get("config_dir")
    if not config_dir:
        _escribir_resultado(
            data_dir, False, "config", "No se encontró la carpeta de configuración de Equalizer APO."
        )
        return 1

    config_txt = Path(config_dir) / "config.txt"
    perfiles = Path(config_dir) / "wzswitch"
    try:
        perfiles.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        _escribir_resultado(data_dir, False, "permisos", f"No se pudo crear la carpeta de perfiles: {error}")
        return 1

    ok, mensaje = ejecutar_icacls(comandos_icacls(config_txt, perfiles, usuario))
    if not ok:
        _escribir_resultado(data_dir, False, "permisos", mensaje)
        return 1

    _escribir_resultado(
        data_dir,
        True,
        "listo",
        "Equalizer APO quedó instalado y WZ Switch tiene permiso de escritura.",
    )
    return 0


def ejecutar_modo_desinstalador(data_dir) -> int:
    """Cuerpo del helper elevado de desinstalación segura (`--desinstalar`, M7).

    Verifica elevación → restaura `config_original.txt` sobre `config.txt` →
    ejecuta el desinstalador oficial de APO en silencio (`/S _?=<carpeta>`) →
    verifica en solo lectura que no queden APO activo, dispositivos con APO ni
    claves huérfanas. Nunca borra `%LocalAppData%\\WZSwitch` (los datos se
    conservan salvo pedido explícito aparte) ni escribe el registro.
    """
    data_dir = Path(data_dir)
    if not es_admin():
        _escribir_resultado(
            data_dir,
            False,
            "permiso",
            "El asistente necesita permiso de administrador. No se hizo ningún cambio.",
        )
        return 1

    from . import registro_apo

    info = registro_apo.estado_instalacion()
    ok, aviso = restaurar_config_original(data_dir, info.get("config_dir"))
    if not ok:
        _escribir_resultado(
            data_dir, False, "restaurar", aviso or "No se pudo restaurar config.txt."
        )
        return 1

    if not info.get("instalado") and not info.get("huerfana"):
        mensaje = "Equalizer APO ya no estaba instalado; no había nada para desinstalar."
        if aviso:
            mensaje += " " + aviso
        _escribir_resultado(data_dir, True, "listo", mensaje)
        return 0

    desinstalador = ruta_desinstalador(info)
    if desinstalador is None:
        if info.get("huerfana"):
            mensaje = (
                "No se encontró Uninstall.exe para reparar la clave huérfana de "
                "Equalizer APO. No se borra el registro automáticamente."
            )
        else:
            mensaje = (
                "No se encontró el desinstalador oficial de Equalizer APO "
                "(Uninstall.exe)."
            )
        _escribir_resultado(data_dir, False, "desinstalador", mensaje)
        return 1

    ok, mensaje = ejecutar_desinstalacion(desinstalador, info.get("install_dir"))
    if not ok:
        _escribir_resultado(
            data_dir,
            False,
            "desinstalacion",
            mensaje or "No se pudo desinstalar Equalizer APO.",
        )
        return 1

    verificacion = verificar_desinstalacion()
    if not verificacion["ok"]:
        _escribir_resultado(
            data_dir,
            False,
            "verificacion",
            " ".join(verificacion["problemas"]),
        )
        return 1

    if aviso is None:
        mensaje = "Equalizer APO se desinstaló y config.txt volvió a como estaba."
    else:
        mensaje = "Equalizer APO se desinstaló. " + aviso
    _escribir_resultado(data_dir, True, "listo", mensaje)
    return 0