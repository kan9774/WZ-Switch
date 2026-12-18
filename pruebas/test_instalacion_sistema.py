"""Pruebas de los efectos de sistema de `wzswitch/instalacion.py` (T6, ruta A).

Nada se ejecuta de verdad: `_ejecutar`, `_shell_execute`, `_es_admin_nativo`,
`winreg` y `rutas.detectar_apo` se monkeypatchean; el instalador real nunca se
ejecuta y el registro o el audio real nunca se tocan (ESPECIFICACION S12).
"""

import json
import subprocess
import sys
import winreg

import pytest

from wzswitch import __main__ as main_mod
from wzswitch import instalacion, rutas


class _Proc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


# ---------------------------------------------------------------- admin/usuario


def test_es_admin_usa_la_punta_nativa(monkeypatch):
    monkeypatch.setattr(instalacion, "_es_admin_nativo", lambda: True)
    assert instalacion.es_admin() is True
    monkeypatch.setattr(instalacion, "_es_admin_nativo", lambda: False)
    assert instalacion.es_admin() is False


def test_obtener_usuario_limpio_el_whoami(monkeypatch):
    monkeypatch.setattr(
        instalacion, "_ejecutar", lambda cmd, timeout=30: _Proc(stdout="PC\\CARLOS\r\n")
    )
    assert instalacion.obtener_usuario() == "PC\\CARLOS"


# ----------------------------------------------------------------- instalador


def test_ejecutar_instalacion_acepta_0_y_3010(monkeypatch, tmp_path):
    exe = tmp_path / "EqualizerAPO-x64-1.4.2.exe"
    vistos = []

    def fake(cmd, timeout=30):
        vistos.append(cmd)
        return _Proc(returncode=3010)

    monkeypatch.setattr(instalacion, "_ejecutar", fake)
    ok, mensaje = instalacion.ejecutar_instalacion(exe)
    assert ok is True
    assert mensaje is None
    assert vistos == [[str(exe), "/S"]]

    monkeypatch.setattr(
        instalacion, "_ejecutar", lambda cmd, timeout=30: _Proc(returncode=0)
    )
    assert instalacion.ejecutar_instalacion(exe) == (True, None)


def test_ejecutar_instalacion_error(monkeypatch, tmp_path):
    monkeypatch.setattr(
        instalacion, "_ejecutar", lambda cmd, timeout=30: _Proc(returncode=1603)
    )
    ok, mensaje = instalacion.ejecutar_instalacion(tmp_path / "x.exe")
    assert ok is False
    assert "1603" in mensaje


def test_ejecutar_instalacion_timeout(monkeypatch, tmp_path):
    def estallar(cmd, timeout=30):
        raise subprocess.TimeoutExpired(cmd, timeout)

    monkeypatch.setattr(instalacion, "_ejecutar", estallar)
    ok, mensaje = instalacion.ejecutar_instalacion(tmp_path / "x.exe")
    assert ok is False
    assert "demasiado" in mensaje


def test_ejecutar_icacls_en_orden(monkeypatch):
    llamados = []

    def fake(cmd, timeout=30):
        llamados.append(cmd)
        return _Proc(returncode=0)

    monkeypatch.setattr(instalacion, "_ejecutar", fake)
    cmds = [
        ["icacls", "a", "/grant", "U:(M)"],
        ["icacls", "b", "/grant", "U:(OI)(CI)M"],
    ]
    assert instalacion.ejecutar_icacls(cmds) == (True, None)
    assert llamados == cmds


def test_ejecutar_icacls_falla_con_detalle(monkeypatch):
    monkeypatch.setattr(
        instalacion,
        "_ejecutar",
        lambda cmd, timeout=30: _Proc(returncode=5, stderr="Acceso denegado"),
    )
    ok, mensaje = instalacion.ejecutar_icacls([["icacls", "a"]])
    assert ok is False
    assert "Acceso denegado" in mensaje


# ------------------------------------------------------------------- helper


def test_lanzar_helper_pide_runas(monkeypatch):
    vistos = {}

    def fake_shell(verb, archivo, params, cwd):
        vistos.update(verb=verb, archivo=archivo, params=params, cwd=cwd)
        return 42

    ok, mensaje = instalacion.lanzar_helper(
        "PC\\Carlos", r"C:\datos", _shell=fake_shell
    )
    assert ok is True
    assert mensaje is None
    assert vistos["verb"] == "runas"
    assert "-m wzswitch" in vistos["params"]
    assert "--configurar" in vistos["params"]
    assert "--usuario" in vistos["params"]
    assert "PC\\Carlos" in vistos["params"]


def test_lanzar_helper_congelado_sin_modulo(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    vistos = {}

    def fake_shell(verb, archivo, params, cwd):
        vistos.update(archivo=archivo, params=params, cwd=cwd)
        return 42

    ok, _ = instalacion.lanzar_helper("PC\\Carlos", r"C:\datos", _shell=fake_shell)
    assert ok is True
    assert vistos["archivo"] == sys.executable
    assert not vistos["params"].startswith("-m")
    assert vistos["cwd"] is None


def test_lanzar_helper_cancelar_uac():
    ok, mensaje = instalacion.lanzar_helper(
        "U", r"C:\d", _shell=lambda *a: 5, _ultimo_error=lambda: 1223
    )
    assert ok is False
    assert mensaje == "No se hizo ningún cambio. Podés intentarlo de nuevo."


def test_lanzar_helper_otro_error():
    ok, mensaje = instalacion.lanzar_helper(
        "U", r"C:\d", _shell=lambda *a: 2, _ultimo_error=lambda: 2
    )
    assert ok is False
    assert "permiso de administrador" in mensaje


# ------------------------------------------------------------------- RunOnce


def test_programar_reinicio_escribe_runonce(monkeypatch):
    escritos = {}

    def fake_create(root, sub, reserved, access):
        assert root == winreg.HKEY_CURRENT_USER
        assert sub == instalacion.RUTA_RUNONCE
        assert access == winreg.KEY_SET_VALUE
        return "clave-falsa"

    def fake_setvalue(clave, nombre, reserved, tipo, valor):
        escritos.update(clave=clave, nombre=nombre, tipo=tipo, valor=valor)

    monkeypatch.setattr(winreg, "CreateKeyEx", fake_create)
    monkeypatch.setattr(winreg, "SetValueEx", fake_setvalue)
    monkeypatch.setattr(winreg, "CloseKey", lambda clave: None)

    assert instalacion.programar_reinicio() is True
    assert escritos["nombre"] == "WZSwitch"
    assert escritos["tipo"] == winreg.REG_SZ
    assert escritos["valor"] == instalacion.comando_relanzamiento_app()


def test_programar_reinicio_falla_sin_tocar_nada(monkeypatch):
    def estallar(*args, **kwargs):
        raise OSError("sin registro")

    monkeypatch.setattr(winreg, "CreateKeyEx", estallar)
    assert instalacion.programar_reinicio() is False


def test_comando_relanzamiento_app_en_dev():
    valor = instalacion.comando_relanzamiento_app()
    assert str(sys.executable) in valor
    assert "-m" in valor and "wzswitch" in valor


# -------------------------------------------------------- espera del resultado


def test_esperar_resultado_inmediato(tmp_path):
    (tmp_path / "setup_resultado.json").write_text(
        json.dumps({"ok": True, "paso": "listo", "mensaje": "x"}), encoding="utf-8"
    )
    datos = instalacion.esperar_resultado_helper(tmp_path, timeout=1, intervalo=0.01)
    assert datos == {"ok": True, "paso": "listo", "mensaje": "x"}


def test_esperar_resultado_timeout(tmp_path):
    assert (
        instalacion.esperar_resultado_helper(tmp_path, timeout=0.05, intervalo=0.01)
        is None
    )


# ------------------------------------------------- procesos y selector (M4)


class _ProcPS:
    def __init__(self, stdout="", returncode=0):
        self.stdout = stdout
        self.returncode = returncode


def test_listar_procesos_parsea_nombre_y_ruta(monkeypatch):
    salida = (
        "Calculator.exe\t\r\n"
        "Warzone.exe\tD:\\Juegos\\Call of Duty\\Warzone.exe\r\n"
        "svchost.exe\t\r\n"
    )
    monkeypatch.setattr(
        instalacion, "_ejecutar_powershell", lambda script, timeout=30: _ProcPS(salida)
    )
    procesos = instalacion.listar_procesos()
    assert procesos == [
        ("Calculator.exe", None),
        ("Warzone.exe", "D:\\Juegos\\Call of Duty\\Warzone.exe"),
        ("svchost.exe", None),
    ]


def test_listar_procesos_si_falla_da_vacio(monkeypatch):
    def estallar(script, timeout=30):
        raise subprocess.TimeoutExpired(script, timeout)

    monkeypatch.setattr(instalacion, "_ejecutar_powershell", estallar)
    assert instalacion.listar_procesos() == []


def test_listar_procesos_code_no_cero_da_vacio(monkeypatch):
    monkeypatch.setattr(
        instalacion, "_ejecutar_powershell", lambda script, timeout=30: _ProcPS("", returncode=1)
    )
    assert instalacion.listar_procesos() == []


def test_abrir_selector_official_usa_cwd_de_instalacion(tmp_path, monkeypatch):
    install = tmp_path / "APO"
    install.mkdir()
    (install / "DeviceSelector.exe").write_bytes(b"\0")
    vistos = {}

    def fake_popen(cmd, cwd=None, **kwargs):
        vistos.update(cmd=cmd, cwd=cwd)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)

    assert instalacion.abrir_selector_official(install) is True
    assert vistos["cmd"] == [str(install / "DeviceSelector.exe")]
    assert vistos["cwd"] == str(install)


def test_abrir_selector_official_sin_ejecutable_o_sin_carpeta(tmp_path):
    assert instalacion.abrir_selector_official(tmp_path) is False
    assert instalacion.abrir_selector_official(None) is False


# ------------------------------------------------------------- modo helper


def _apo_simulada(tmp_path, instalado: bool):
    """Crea una APO simulada en tmp y devuelve `(estado, detectar_apo_falso)`."""
    config_dir = tmp_path / "config"
    config_dir.mkdir(exist_ok=True)
    (config_dir / "config.txt").write_text("Preamp: 0 dB\n", encoding="utf-8")
    install_dir = tmp_path / "APO"
    install_dir.mkdir(exist_ok=True)
    (install_dir / "EqualizerAPO.dll").write_bytes(b"\0")
    estado = {"instalado": instalado}

    def fake_detectar():
        if estado["instalado"]:
            return {
                "instalado": True,
                "install_dir": str(install_dir),
                "config_dir": str(config_dir),
                "version": "1.4.2",
            }
        return {
            "instalado": False,
            "install_dir": None,
            "config_dir": None,
            "version": None,
        }

    return estado, fake_detectar


def test_modo_helper_sin_admin(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setattr(instalacion, "es_admin", lambda: False)
    rc = instalacion.ejecutar_modo_helper("PC\\X", data)
    assert rc == 1
    datos = instalacion.leer_setup_resultado(data)
    assert datos["ok"] is False
    assert datos["paso"] == "permiso"


def test_modo_helper_ya_instalado_da_permisos(tmp_path, monkeypatch):
    data = tmp_path / "data"
    _estado, fake_detectar = _apo_simulada(tmp_path, instalado=True)
    monkeypatch.setattr(instalacion, "es_admin", lambda: True)
    monkeypatch.setattr(rutas, "detectar_apo", fake_detectar)
    icacls_vistos = []

    def fake(cmd, timeout=30):
        icacls_vistos.append(cmd)
        return _Proc(returncode=0)

    monkeypatch.setattr(instalacion, "_ejecutar", fake)

    rc = instalacion.ejecutar_modo_helper("PC\\Carlos", data)
    assert rc == 0
    assert icacls_vistos == [
        ["icacls", str(tmp_path / "config" / "config.txt"), "/grant", "PC\\Carlos:(M)"],
        [
            "icacls",
            str(tmp_path / "config" / "wzswitch"),
            "/grant",
            "PC\\Carlos:(OI)(CI)M",
        ],
    ]
    assert (tmp_path / "config" / "wzswitch").is_dir()
    datos = instalacion.leer_setup_resultado(data)
    assert datos["ok"] is True
    assert datos["paso"] == "listo"
    # Nunca toca config.txt ni escribe estado.json:
    assert (tmp_path / "config" / "config.txt").read_text(encoding="utf-8") == "Preamp: 0 dB\n"
    assert sorted(p.name for p in data.iterdir()) == ["setup_resultado.json"]


def test_modo_helper_instala_si_falta(tmp_path, monkeypatch):
    data = tmp_path / "data"
    estado, fake_detectar = _apo_simulada(tmp_path, instalado=False)
    vendor = tmp_path / "vendor"
    vendor.mkdir()
    exe = vendor / "EqualizerAPO-x64-1.4.2.exe"
    exe.write_bytes(b"\0" * (1024 * 1024 + 1))
    monkeypatch.setattr(instalacion, "_directorio_vendor", lambda: vendor)
    monkeypatch.setattr(instalacion, "es_admin", lambda: True)
    monkeypatch.setattr(rutas, "detectar_apo", fake_detectar)

    instalados = []

    def fake_instalar(instalador, timeout=300):
        instalados.append(instalador)
        estado["instalado"] = True
        return True, None

    monkeypatch.setattr(instalacion, "ejecutar_instalacion", fake_instalar)
    monkeypatch.setattr(
        instalacion, "_ejecutar", lambda cmd, timeout=30: _Proc(returncode=0)
    )

    rc = instalacion.ejecutar_modo_helper("PC\\Carlos", data)
    assert rc == 0
    assert instalados == [exe]
    assert instalacion.leer_setup_resultado(data)["ok"] is True


def test_modo_helper_sin_instalador(tmp_path, monkeypatch):
    data = tmp_path / "data"
    _estado, fake_detectar = _apo_simulada(tmp_path, instalado=False)
    vendor = tmp_path / "vendor"
    vendor.mkdir()
    monkeypatch.setattr(instalacion, "_directorio_vendor", lambda: vendor)
    monkeypatch.setattr(instalacion, "es_admin", lambda: True)
    monkeypatch.setattr(rutas, "detectar_apo", fake_detectar)

    rc = instalacion.ejecutar_modo_helper("PC\\Carlos", data)
    assert rc == 1
    datos = instalacion.leer_setup_resultado(data)
    assert datos["ok"] is False
    assert datos["paso"] == "instalador"
    assert "Falta el instalador de Equalizer APO en la app" in datos["mensaje"]


def test_modo_helper_falla_icacls(tmp_path, monkeypatch):
    data = tmp_path / "data"
    _estado, fake_detectar = _apo_simulada(tmp_path, instalado=True)
    monkeypatch.setattr(instalacion, "es_admin", lambda: True)
    monkeypatch.setattr(rutas, "detectar_apo", fake_detectar)
    monkeypatch.setattr(
        instalacion,
        "_ejecutar",
        lambda cmd, timeout=30: _Proc(returncode=5, stderr="Acceso denegado"),
    )

    rc = instalacion.ejecutar_modo_helper("PC\\Carlos", data)
    assert rc == 1
    datos = instalacion.leer_setup_resultado(data)
    assert datos["ok"] is False
    assert datos["paso"] == "permisos"


# ------------------------------------------------------- entrada __main__


def test_main_modo_helper(monkeypatch, tmp_path):
    vistos = {}

    def fake_modo(usuario, data_dir):
        vistos.update(usuario=usuario, data_dir=data_dir)
        return 0

    monkeypatch.setattr(instalacion, "ejecutar_modo_helper", fake_modo)
    rc = main_mod.main(
        ["--configurar", "--usuario", "PC\\X", "--data-dir", str(tmp_path)]
    )
    assert rc == 0
    assert vistos == {"usuario": "PC\\X", "data_dir": str(tmp_path)}


def test_main_configurar_sin_usuario_es_error():
    with pytest.raises(SystemExit):
        main_mod.main(["--configurar"])