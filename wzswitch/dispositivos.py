"""Enumeración de salidas de audio (endpoints Render) y salida predeterminada.

ESPECIFICACION 3.8. Lee el registro (vista 64 bits) para enumerar los endpoints
Render activos, armar el nombre visible y detectar si Equalizer APO está activo en
cada uno. La salida predeterminada se obtiene por COM
(`IMMDeviceEnumerator::GetDefaultAudioEndpoint` + `PKEY_AudioEndpoint_GUID`); si
COM falla, `es_predeterminada` queda en `False`.

Las llamadas COM que podrían escribir (`aplicar_salida`) corren en un subproceso
aislado para que un fallo no tumbe la app. Aquí no se toca el audio real en las
pruebas: los tests sustituyen los lectores de registro y COM.
"""

import base64
import subprocess
import sys

from .modelos import Salida, resultado_error, resultado_ok

_RENDER_BASE = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"

# Claves de propiedades verificadas en esta build (vista 64 bits).
_PKEY_NOMBRE_VISIBLE = "{a45c254e-df1c-4efd-8020-67d146a850e0},2"
_PKEY_NOMBRE_DISPOSITIVO = "{b3f8fa53-0004-438e-9003-51a46e139bfc},6"

# Detección de Equalizer APO en FxProperties: el fmtid agrupa los efectos por
# slot; los pids 1, 2, 5, 6 y 7 pueden alojar el efecto PRE o POST de APO.
_FX_FMTID = "{d04e05a6-594b-4fb6-a80d-01af5eed7d1d}"
_FX_PIDS = (1, 2, 5, 6, 7)
_APO_PRE = "{eacd2258-fcac-4ff4-b36d-419e924a6d79}"
_APO_POST = "{ec1cc9ce-faed-4822-828a-82a81a6f018f}"

# GUID de endpoint por propiedad (PKEY_AudioEndpoint_GUID, pid 4).
_PKEY_ENDPOINT_GUID_FMTID = "1DA5D803-D492-4EDD-8C23-E0C0FFEE7F0E"
_PKEY_ENDPOINT_GUID_PID = 4

_CLSID_MMDE_NUMERADOR = "BCDE0395-E52F-467C-8E3D-C4579291692E"
_CLSID_POLICY_CONFIG = "870AF99C-171D-4F9E-AF0D-E63DF40C2BC9"
_IID_POLICY_CONFIG = "F8679F50-850A-41CF-9C72-430F290290C8"

_TIMEOUT_POWERSHELL = 30


# ---------------------------------------------------------------------------
# Helpers puros (testeables sin registro ni COM)
# ---------------------------------------------------------------------------

def _minisculas(diccionario: dict) -> dict:
    return {str(clave).lower(): valor for clave, valor in diccionario.items()}


def _nombre_desde_properties(props: dict) -> str:
    """Nombre visible combinando `Properties` con fallbacks."""
    p = _minisculas(props)
    visible = p.get(_PKEY_NOMBRE_VISIBLE.lower())
    dispositivo = p.get(_PKEY_NOMBRE_DISPOSITIVO.lower())
    visible = str(visible).strip() if visible not in (None, "") else ""
    dispositivo = str(dispositivo).strip() if dispositivo not in (None, "") else ""
    if visible and dispositivo:
        return f"{visible} ({dispositivo})"
    return visible or dispositivo or "Dispositivo sin nombre"


def _apo_activo_desde_fx(fx: dict) -> bool:
    """True si `FxProperties` referencia el efecto PRE o POST de Equalizer APO."""
    f = _minisculas(fx)
    for pid in _FX_PIDS:
        valor = f.get(f"{_FX_FMTID.lower()},{pid}")
        if valor is None:
            continue
        texto = str(valor).lower()
        if _APO_PRE in texto or _APO_POST in texto:
            return True
    return False


# ---------------------------------------------------------------------------
# Lectura del registro (solo lectura)
# ---------------------------------------------------------------------------

def _vista64():
    import winreg

    return winreg.KEY_READ | winreg.KEY_WOW64_64KEY


def _leer_subvalores(ruta: str) -> dict:
    import winreg

    valores = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ruta, 0, _vista64()) as clave:
            indice = 0
            while True:
                try:
                    nombre, valor, _tipo = winreg.EnumValue(clave, indice)
                    indice += 1
                except OSError:
                    break
                valores[nombre] = valor
    except OSError:
        pass
    return valores


def _listar_render_desde_registro() -> list:
    """Lista cruda de endpoints Render: `{guid, state, props, fx}`."""
    if sys.platform != "win32":
        return []
    import winreg

    dispositivos = []
    try:
        base = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _RENDER_BASE, 0, _vista64())
    except OSError:
        return dispositivos
    try:
        indice = 0
        while True:
            try:
                guid = winreg.EnumKey(base, indice)
                indice += 1
            except OSError:
                break
            info = {"guid": guid, "state": None, "props": {}, "fx": {}}
            try:
                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    _RENDER_BASE + "\\" + guid,
                    0,
                    _vista64(),
                ) as clave:
                    try:
                        info["state"] = winreg.QueryValueEx(clave, "DeviceState")[0]
                    except OSError:
                        info["state"] = None
            except OSError:
                continue
            info["props"] = _leer_subvalores(_RENDER_BASE + "\\" + guid + "\\Properties")
            info["fx"] = _leer_subvalores(_RENDER_BASE + "\\" + guid + "\\FxProperties")
            dispositivos.append(info)
    finally:
        winreg.CloseKey(base)
    return dispositivos


# ---------------------------------------------------------------------------
# COM en subproceso aislado (PowerShell + C# embebido)
# ---------------------------------------------------------------------------

def _ejecutar_powershell(script: str) -> str:
    """Corre un script PowerShell aislado y devuelve su stdout (sin saltos)."""
    codificado = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        proceso = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-EncodedCommand",
                codificado,
            ],
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_POWERSHELL,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return (proceso.stdout or "").strip()


_CABECERA_COM = """
using System;
using System.Runtime.InteropServices;

[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
public class MMDEnum { }

[ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IEnumD {
    [PreserveSig] int EnumAudioEndpoints(int a, int b, out IntPtr c);
    [PreserveSig] int GetDefaultAudioEndpoint(int dataFlow, int role, out IntPtr ppDevice);
}

[ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IDevD {
    [PreserveSig] int Activate(ref Guid iid, int ctx, IntPtr p, out IntPtr pp);
    [PreserveSig] int OpenPropertyStore(int mode, out IntPtr ppStore);
}

[ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IStoreD {
    [PreserveSig] int GetCount(out uint c);
    [PreserveSig] int GetAt(uint i, out PROPERTYKEY k);
    [PreserveSig] int GetValue(ref PROPERTYKEY k, out PROPVAR v);
}

[StructLayout(LayoutKind.Sequential)]
public struct PROPERTYKEY { public Guid fmtid; public uint pid; }

[StructLayout(LayoutKind.Sequential)]
public struct PROPVAR { public ushort vt; public ushort r1; public ushort r2; public ushort r3; public ulong data; }

public static class DefaultOut {
    static string GuidPredeterminada() {
        try {
            var e = (IEnumD)new MMDEnum();
            IntPtr dev;
            if (e.GetDefaultAudioEndpoint(0, 0, out dev) != 0) return "";
            var d = (IDevD)Marshal.GetObjectForIUnknown(dev);
            IntPtr store;
            if (d.OpenPropertyStore(0, out store) != 0) { Marshal.Release(dev); return ""; }
            var s = (IStoreD)Marshal.GetObjectForIUnknown(store);
            var key = new PROPERTYKEY();
            key.fmtid = new Guid("%(fmtid)s");
            key.pid = %(pid)d;
            PROPVAR pv;
            if (s.GetValue(ref key, out pv) != 0) { Marshal.Release(store); Marshal.Release(dev); return ""; }
            if (pv.vt != 8 && pv.vt != 30 && pv.vt != 31) { Marshal.Release(store); Marshal.Release(dev); return ""; }
            IntPtr p = (IntPtr)pv.data;
            string g = (pv.vt == 8)
                ? Marshal.PtrToStringUni(p + 4, Marshal.ReadInt32(p) / 2)
                : Marshal.PtrToStringUni(p);
            Marshal.Release(store); Marshal.Release(dev);
            return g ?? "";
        } catch { return ""; }
    }
    public static string Run() { return GuidPredeterminada(); }
}
"""

_CUERPO_POLICY = """
using System;
using System.Runtime.InteropServices;

[ComImport, Guid("%(clsid)s")]
public class PolicyClient { }

[ComImport, Guid("%(iid)s"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IPolicyConfigD {
    // Ranuras 3-10 de la vtable: reservadas. Sólo existen para que
    // SetDefaultEndpoint quede en la ranura 13 (base 0), verificado contra la
    // definición de IPolicyConfig de pycaw (api/policyconfig/__init__.py).
    [PreserveSig] int UnusedN0();
    [PreserveSig] int UnusedN1();
    [PreserveSig] int UnusedN2();
    [PreserveSig] int UnusedN3();
    [PreserveSig] int UnusedN4();
    [PreserveSig] int UnusedN5();
    [PreserveSig] int UnusedN6();
    [PreserveSig] int UnusedN7();
    // Ranuras 11-12.
    [PreserveSig] int GetPropertyValue(IntPtr pKey, IntPtr pPropertyStore);
    [PreserveSig] int SetPropertyValue(IntPtr pKey, IntPtr pPropertyStore);
    // Ranura 13: HRESULT SetDefaultEndpoint(LPCWSTR pwstrDeviceId, DWORD role);
    // role 0 = eConsole, 1 = eMultimedia (el 2 = eCommunications nunca se usa).
    [PreserveSig] int SetDefaultEndpoint([MarshalAs(UnmanagedType.LPWStr)] string pwstrDeviceId, int role);
}

public static class SetDefault {
    public static string Run(string deviceId) {
        try {
            var clsid = new Guid("%(clsid)s");
            var iid = new Guid("%(iid)s");
            object obj = Activator.CreateInstance(Type.GetTypeFromCLSID(clsid));
            IntPtr unk = Marshal.GetIUnknownForObject(obj);
            IntPtr q;
            if (Marshal.QueryInterface(unk, ref iid, out q) != 0) return "QI_FAIL";
            var pol = (IPolicyConfigD)Marshal.GetObjectForIUnknown(q);
            int hr0 = pol.SetDefaultEndpoint(deviceId, 0);
            int hr1 = pol.SetDefaultEndpoint(deviceId, 1);
            if (hr0 == 0 && hr1 == 0) return "OK";
            return "HR " + hr0.ToString("X8") + "/" + hr1.ToString("X8");
        } catch (Exception ex) { return "EX " + ex.GetType().Name; }
    }
}
"""


def _salida_predeterminada_com():
    """GUID de la salida de render predeterminada por COM, o `None`."""
    if sys.platform != "win32":
        return None
    script_csharp = _CABECERA_COM % {
        "fmtid": _PKEY_ENDPOINT_GUID_FMTID,
        "pid": _PKEY_ENDPOINT_GUID_PID,
    }
    script = (
        "$src = @'\n" + script_csharp + "\n'@\n"
        "Add-Type -TypeDefinition $src -Language CSharp\n"
        "[DefaultOut]::Run()\n"
    )
    salida = _ejecutar_powershell(script)
    return salida if salida else None


def listar_salidas(rutas) -> list:
    """Devuelve la lista de salidas de audio activas (`Salida`).

    Solo endpoints Render con `DeviceState == 1`. Marca la salida predeterminada
    (si COM la resuelve) y si Equalizer APO está activo en cada una.
    """
    crudos = _listar_render_desde_registro()
    predeterminada = _salida_predeterminada_com()
    predeterminada_norm = predeterminada.lower() if predeterminada else None

    salidas = []
    for info in crudos:
        if info.get("state") != 1:
            continue
        guid = info["guid"]
        nombre = _nombre_desde_properties(info.get("props", {}))
        tiene_apo = _apo_activo_desde_fx(info.get("fx", {}))
        es_predeterminada = bool(predeterminada_norm) and guid.lower() == predeterminada_norm
        salidas.append(
            Salida(
                guid=guid,
                nombre=nombre,
                es_predeterminada=es_predeterminada,
                tiene_apo=tiene_apo,
            )
        )
    return salidas


def aplicar_salida(guid: str, rutas=None):
    """Pone `guid` como salida predeterminada de consola (0) y multimedia (1).

    Usa `IPolicyConfig::SetDefaultEndpoint` (ranura 13 de la vtable, verificada
    contra la definición de pycaw) en un subproceso aislado; nunca toca
    el rol de comunicaciones (2). Si falla, devuelve un `Resultado` de error sin
    cambiar el estado (el llamador decide).
    """
    if sys.platform != "win32":
        return resultado_error("El cambio de salida solo está disponible en Windows.")
    if not guid:
        return resultado_error("No se indicó una salida de audio válida.", "validacion")

    script_csharp = _CUERPO_POLICY % {
        "clsid": _CLSID_POLICY_CONFIG,
        "iid": _IID_POLICY_CONFIG,
    }
    script = (
        "$src = @'\n" + script_csharp + "\n'@\n"
        "Add-Type -TypeDefinition $src -Language CSharp\n"
        "[SetDefault]::Run('" + guid.replace("'", "") + "')\n"
    )
    salida = _ejecutar_powershell(script)

    if salida == "OK":
        return resultado_ok(f"Salida cambiada a {guid}.", {"guid": guid})
    detalle = salida or "sin respuesta del helper"
    return resultado_error(
        f"No se pudo cambiar la salida predeterminada ({detalle}). "
        "No se modificó la configuración.",
        datos={"guid": guid, "detalle": detalle},
    )