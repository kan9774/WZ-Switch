"""Pruebas de la desinstalación segura verificada (M7).

Todo es simulado con `tmp_path`, monkeypatch y dobles: nunca se ejecuta el
desinstalador real, ni se toca el registro, el audio ni archivos fuera de las
carpetas temporales de la prueba.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from wzswitch import __main__ as main_mod
from wzswitch import cli, dispositivos, instalacion, registro_apo, rutas, servicio
from wzswitch.modelos import Salida, resultado_error, resultado_ok


class _Proc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _rutas_tmp(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir(exist_ok=True)
    data_dir = tmp_path / "datos"
    data_dir.mkdir(exist_ok=True)
    return rutas.resolver_rutas(
        config_dir=str(config_dir), data_dir=str(data_dir), detectar=False
    )


def _info_instalado(install_dir=False, config_dir=False, huerfana=False, uninstall_string=None):
    return {
        "instalado": not huerfana,
        "clave": True,
        "huerfana": huerfana,
        "install_dir": str(install_dir) if install_dir else None,
        "config_dir": str(config_dir) if config_dir else None,
        "version": "1.4.2",
        "uninstall_string": uninstall_string,
    }


# ------------------------------------------------------- parseo y localización


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ('"C:\\Program Files\\EqualizerAPO\\Uninstall.exe"', r"C:\Program Files\EqualizerAPO\Uninstall.exe"),
        ('"C:\\APO\\Uninstall.exe" /S', r"C:\APO\Uninstall.exe"),
        (r"C:\APO\Uninstall.exe /S", r"C:\APO\Uninstall.exe"),
        (r"C:\Program Files\APO\Uninstall.exe", r"C:\Program Files\APO\Uninstall.exe"),
        ("", None),
        (None, None),
    ],
)
def test_parsear_comando_registro(texto, esperado):
    assert instalacion._parsear_comando_registro(texto) == esperado


def test_ruta_desinstalador_prefiere_uninstall_string(tmp_path):
    registro = tmp_path / "registro" / "Uninstall.exe"
    registro.parent.mkdir()
    registro.write_bytes(b"x")
    install_dir = tmp_path / "APO"
    install_dir.mkdir()
    (install_dir / "Uninstall.exe").write_bytes(b"x")
    info = _info_instalado(
        install_dir=install_dir,
        uninstall_string=f'"{registro}" /S',
    )
    assert instalacion.ruta_desinstalador(info) == registro


def test_ruta_desinstalador_usa_install_dir_si_registro_no_existe(tmp_path):
    install_dir = tmp_path / "APO"
    install_dir.mkdir()
    uninstall = install_dir / "Uninstall.exe"
    uninstall.write_bytes(b"x")
    info = _info_instalado(
        install_dir=install_dir,
        uninstall_string=f'"{tmp_path / "otro" / "Uninstall.exe"}"',
    )
    assert instalacion.ruta_desinstalador(info) == uninstall


def test_ruta_desinstalador_sin_archivo_devuelve_none(tmp_path):
    info = _info_instalado(install_dir=tmp_path / "APO")
    assert instalacion.ruta_desinstalador(info) is None
    assert instalacion.ruta_desinstalador({}) is None


def test_comando_desinstalacion_silencioso_con_y_sin_carpeta():
    comando = instalacion.comando_desinstalacion(r"C:\APO\Uninstall.exe", r"C:\APO")
    assert comando == [r"C:\APO\Uninstall.exe", "/S", r"_?=C:\APO"]
    assert instalacion.comando_desinstalacion("Uninstall.exe", None) == [
        "Uninstall.exe",
        "/S",
    ]


@pytest.mark.parametrize("codigo, ok", [(0, True), (3010, True), (1, False), (5, False)])
def test_ejecutar_desinstalacion_codigos(monkeypatch, codigo, ok):
    vistos = {}

    def fake_ejecutar(cmd, timeout=30):
        vistos["cmd"] = cmd
        vistos["timeout"] = timeout
        return _Proc(returncode=codigo)

    monkeypatch.setattr(instalacion, "_ejecutar", fake_ejecutar)
    resultado, mensaje = instalacion.ejecutar_desinstalacion(
        "Uninstall.exe", r"C:\APO", timeout=12
    )
    assert resultado is ok
    assert vistos == {
        "cmd": ["Uninstall.exe", "/S", r"_?=C:\APO"],
        "timeout": 12,
    }
    if ok:
        assert mensaje is None
    else:
        assert f"código {codigo}" in mensaje


def test_ejecutar_desinstalacion_timeout_y_error_de_sistema(monkeypatch):
    def lento(cmd, timeout=30):
        raise subprocess.TimeoutExpired(cmd, timeout)

    monkeypatch.setattr(instalacion, "_ejecutar", lento)
    ok, mensaje = instalacion.ejecutar_desinstalacion("Uninstall.exe", None)
    assert ok is False
    assert "tardó demasiado" in mensaje

    def falla(cmd, timeout=30):
        raise OSError("sin acceso")

    monkeypatch.setattr(instalacion, "_ejecutar", falla)
    ok, mensaje = instalacion.ejecutar_desinstalacion("Uninstall.exe", None)
    assert ok is False
    assert "sin acceso" in mensaje


# ------------------------------------------------------------- restauración


def test_restaurar_config_original_copia_bytes_exactos(tmp_path):
    data = tmp_path / "datos"
    backups = data / "backups"
    backups.mkdir(parents=True)
    original = backups / "config_original.txt"
    original.write_bytes(b"Preamp: -6.0 dB\r\nInclude: original.txt\r\n")
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "config.txt").write_text("Preamp: 0 dB\n", encoding="utf-8")
    (config_dir / "otro.txt").write_text("no tocar\n", encoding="utf-8")

    ok, aviso = instalacion.restaurar_config_original(data, str(config_dir))

    assert ok is True
    assert aviso is None
    assert (config_dir / "config.txt").read_bytes() == original.read_bytes()
    assert original.read_bytes() == (
        b"Preamp: -6.0 dB\r\nInclude: original.txt\r\n"
    )
    assert (config_dir / "otro.txt").read_text(encoding="utf-8") == "no tocar\n"


def test_restaurar_config_original_sin_respaldo_no_toca_config(tmp_path):
    data = tmp_path / "datos"
    data.mkdir()
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    config = config_dir / "config.txt"
    config.write_text("actual\n", encoding="utf-8")

    ok, aviso = instalacion.restaurar_config_original(data, str(config_dir))

    assert ok is True
    assert "config_original.txt" in aviso
    assert config.read_text(encoding="utf-8") == "actual\n"


def test_restaurar_config_original_sin_carpeta_config_avisa(tmp_path):
    data = tmp_path / "datos"
    backups = data / "backups"
    backups.mkdir(parents=True)
    (backups / "config_original.txt").write_text("original\n", encoding="utf-8")

    ok, aviso = instalacion.restaurar_config_original(data, None)

    assert ok is True
    assert "no se restauró config.txt" in aviso


def test_restaurar_config_original_error_de_escritura(tmp_path, monkeypatch):
    data = tmp_path / "datos"
    backups = data / "backups"
    backups.mkdir(parents=True)
    (backups / "config_original.txt").write_text("original\n", encoding="utf-8")
    config_dir = tmp_path / "config"
    config_dir.mkdir()

    from wzswitch import config_apo

    def falla(ruta, datos, *args, **kwargs):
        raise OSError("disco lleno")

    monkeypatch.setattr(config_apo, "_escribir_bytes_atomico", falla)
    ok, aviso = instalacion.restaurar_config_original(data, str(config_dir))

    assert ok is False
    assert "disco lleno" in aviso


# ------------------------------------------------------------- verificación


def test_verificar_desinstalacion_limpia():
    resultado = instalacion.verificar_desinstalacion(
        {"instalado": False, "clave": False, "huerfana": False}, []
    )
    assert resultado == {
        "ok": True,
        "problemas": [],
        "salidas_con_apo": [],
        "clave_huerfana": False,
        "sigue_instalado": False,
    }


def test_verificar_desinstalacion_detecta_restos(tmp_path):
    salidas = [
        Salida(guid="{1}", nombre="Auriculares", es_predeterminada=True, tiene_apo=True),
        Salida(guid="{2}", nombre="Parlantes", es_predeterminada=False, tiene_apo=False),
    ]
    resultado = instalacion.verificar_desinstalacion(
        _info_instalado(huerfana=True), salidas
    )
    assert resultado["ok"] is False
    assert resultado["clave_huerfana"] is True
    assert resultado["sigue_instalado"] is False
    assert resultado["salidas_con_apo"] == ["Auriculares"]
    assert any("huérfana" in p for p in resultado["problemas"])
    assert any("Auriculares" in p for p in resultado["problemas"])

    sigue = instalacion.verificar_desinstalacion(
        _info_instalado(), []
    )
    assert sigue["ok"] is False
    assert sigue["sigue_instalado"] is True
    assert any("sigue instalado" in p for p in sigue["problemas"])

    clave = instalacion.verificar_desinstalacion(
        {"instalado": False, "clave": True, "huerfana": False}, []
    )
    assert clave["ok"] is False
    assert clave["clave_huerfana"] is True


def test_verificar_desinstalacion_usa_lectores_inyectados(monkeypatch):
    llamadas = []

    monkeypatch.setattr(
        registro_apo,
        "estado_instalacion",
        lambda: {"instalado": False, "clave": False, "huerfana": False},
    )

    def listar():
        llamadas.append(True)
        return []

    monkeypatch.setattr(dispositivos, "listar_salidas", listar)
    resultado = instalacion.verificar_desinstalacion()

    assert resultado["ok"] is True
    assert llamadas == [True]


# --------------------------------------------------------- helper elevado M7


def test_modo_desinstalador_sin_admin(tmp_path, monkeypatch):
    data = tmp_path / "datos"
    monkeypatch.setattr(instalacion, "es_admin", lambda: False)

    rc = instalacion.ejecutar_modo_desinstalador(data)

    assert rc == 1
    datos = instalacion.leer_setup_resultado(data)
    assert datos["ok"] is False
    assert datos["paso"] == "permiso"


def test_modo_desinstalador_ya_no_instalado(tmp_path, monkeypatch):
    data = tmp_path / "datos"
    monkeypatch.setattr(instalacion, "es_admin", lambda: True)
    monkeypatch.setattr(
        registro_apo,
        "estado_instalacion",
        lambda: {"instalado": False, "clave": False, "huerfana": False},
    )
    ejecutados = []
    monkeypatch.setattr(
        instalacion, "_ejecutar", lambda *a, **k: ejecutados.append(a) or _Proc()
    )

    rc = instalacion.ejecutar_modo_desinstalador(data)

    assert rc == 0
    assert ejecutados == []
    datos = instalacion.leer_setup_resultado(data)
    assert datos["ok"] is True
    assert datos["paso"] == "listo"
    assert "ya no estaba instalado" in datos["mensaje"]


def test_modo_desinstalador_exito_restaura_y_verifica(tmp_path, monkeypatch):
    data = tmp_path / "datos"
    backups = data / "backups"
    backups.mkdir(parents=True)
    original = backups / "config_original.txt"
    original.write_bytes(b"Preamp: -3.0 dB\n")
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "config.txt").write_text("Include: wzswitch\\Juego.txt\n", encoding="utf-8")
    install_dir = tmp_path / "APO"
    install_dir.mkdir()
    uninstall = install_dir / "Uninstall.exe"
    uninstall.write_bytes(b"x")
    info = _info_instalado(install_dir=install_dir, config_dir=config_dir)
    monkeypatch.setattr(instalacion, "es_admin", lambda: True)
    monkeypatch.setattr(registro_apo, "estado_instalacion", lambda: info)
    llamadas = []

    def fake_desinstalar(desinstalador, directorio):
        llamadas.append((desinstalador, directorio))
        return True, None

    monkeypatch.setattr(instalacion, "ejecutar_desinstalacion", fake_desinstalar)
    verificaciones = []
    monkeypatch.setattr(
        instalacion,
        "verificar_desinstalacion",
        lambda: verificaciones.append(True)
        or {"ok": True, "problemas": [], "salidas_con_apo": [], "clave_huerfana": False, "sigue_instalado": False},
    )

    rc = instalacion.ejecutar_modo_desinstalador(data)

    assert rc == 0
    assert llamadas == [(uninstall, str(install_dir))]
    assert verificaciones == [True]
    assert (config_dir / "config.txt").read_bytes() == b"Preamp: -3.0 dB\n"
    assert original.exists()
    assert data.exists()  # el helper nunca borra los datos
    datos = instalacion.leer_setup_resultado(data)
    assert datos["ok"] is True
    assert datos["paso"] == "listo"
    assert "desinstaló" in datos["mensaje"]


def test_modo_desinstalador_sin_desinstalador(tmp_path, monkeypatch):
    data = tmp_path / "datos"
    install_dir = tmp_path / "APO"
    install_dir.mkdir()
    info = _info_instalado(install_dir=install_dir)
    monkeypatch.setattr(instalacion, "es_admin", lambda: True)
    monkeypatch.setattr(registro_apo, "estado_instalacion", lambda: info)
    ejecutados = []
    monkeypatch.setattr(
        instalacion, "_ejecutar", lambda *a, **k: ejecutados.append(a) or _Proc()
    )

    rc = instalacion.ejecutar_modo_desinstalador(data)

    assert rc == 1
    assert ejecutados == []
    datos = instalacion.leer_setup_resultado(data)
    assert datos["ok"] is False
    assert datos["paso"] == "desinstalador"
    assert "Uninstall.exe" in datos["mensaje"]


def test_modo_desinstalador_huerfana_sin_desinstalador_no_borra_registro(tmp_path, monkeypatch):
    data = tmp_path / "datos"
    info = _info_instalado(huerfana=True, install_dir=tmp_path / "APO")
    monkeypatch.setattr(instalacion, "es_admin", lambda: True)
    monkeypatch.setattr(registro_apo, "estado_instalacion", lambda: info)

    rc = instalacion.ejecutar_modo_desinstalador(data)

    assert rc == 1
    datos = instalacion.leer_setup_resultado(data)
    assert datos["paso"] == "desinstalador"
    assert "huérfana" in datos["mensaje"]


def test_modo_desinstalador_falla_restaurar(tmp_path, monkeypatch):
    data = tmp_path / "datos"
    monkeypatch.setattr(instalacion, "es_admin", lambda: True)
    monkeypatch.setattr(
        registro_apo,
        "estado_instalacion",
        lambda: _info_instalado(config_dir=tmp_path / "config"),
    )
    monkeypatch.setattr(
        instalacion,
        "restaurar_config_original",
        lambda *a: (False, "no se pudo escribir"),
    )
    ejecutados = []
    monkeypatch.setattr(
        instalacion, "_ejecutar", lambda *a, **k: ejecutados.append(a) or _Proc()
    )

    rc = instalacion.ejecutar_modo_desinstalador(data)

    assert rc == 1
    assert ejecutados == []
    datos = instalacion.leer_setup_resultado(data)
    assert datos["paso"] == "restaurar"
    assert "no se pudo escribir" in datos["mensaje"]


def test_modo_desinstalador_falla_ejecucion_y_verificacion(tmp_path, monkeypatch):
    data = tmp_path / "datos"
    install_dir = tmp_path / "APO"
    install_dir.mkdir()
    (install_dir / "Uninstall.exe").write_bytes(b"x")
    info = _info_instalado(install_dir=install_dir)
    monkeypatch.setattr(instalacion, "es_admin", lambda: True)
    monkeypatch.setattr(registro_apo, "estado_instalacion", lambda: info)
    monkeypatch.setattr(
        instalacion, "ejecutar_desinstalacion", lambda *a: (False, "código 5")
    )

    rc = instalacion.ejecutar_modo_desinstalador(data)
    assert rc == 1
    datos = instalacion.leer_setup_resultado(data)
    assert datos["paso"] == "desinstalacion"
    assert "código 5" in datos["mensaje"]

    monkeypatch.setattr(
        instalacion, "ejecutar_desinstalacion", lambda *a: (True, None)
    )
    monkeypatch.setattr(
        instalacion,
        "verificar_desinstalacion",
        lambda: {
            "ok": False,
            "problemas": ["Quedó una clave de registro huérfana."],
            "salidas_con_apo": [],
            "clave_huerfana": True,
            "sigue_instalado": False,
        },
    )

    rc = instalacion.ejecutar_modo_desinstalador(data)
    assert rc == 1
    datos = instalacion.leer_setup_resultado(data)
    assert datos["paso"] == "verificacion"
    assert "huérfana" in datos["mensaje"]


# ------------------------------------------------ lanzamiento del helper M7


def _fake_shell(retorno=42, errores=None):
    llamadas = []

    def shell(verbo, archivo, params, cwd):
        llamadas.append((verbo, archivo, params, cwd))
        return retorno

    return shell, llamadas, (lambda: 0 if errores is None else errores)


def test_lanzar_helper_desinstalacion_frozen(monkeypatch, tmp_path):
    shell, llamadas, errores = _fake_shell()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "WZSwitch.exe"))
    monkeypatch.setattr(instalacion, "_shell_execute", lambda *a: None)

    ok, mensaje = instalacion.lanzar_helper_desinstalacion(
        tmp_path / "datos", _shell=shell, _ultimo_error=errores
    )

    assert (ok, mensaje) == (True, None)
    verbo, archivo, params, cwd = llamadas[0]
    assert verbo == "runas"
    assert archivo == str(tmp_path / "WZSwitch.exe")
    assert cwd is None
    assert "--desinstalar" in params
    assert str(tmp_path / "datos") in params
    assert "-m wzswitch" not in params


def test_lanzar_helper_desinstalacion_desarrollo(monkeypatch, tmp_path):
    shell, llamadas, errores = _fake_shell()
    monkeypatch.setattr(sys, "frozen", False, raising=False)

    ok, mensaje = instalacion.lanzar_helper_desinstalacion(
        tmp_path / "datos", _shell=shell, _ultimo_error=errores
    )

    assert (ok, mensaje) == (True, None)
    verbo, archivo, params, cwd = llamadas[0]
    assert verbo == "runas"
    assert archivo == sys.executable
    assert cwd == str(Path(instalacion.__file__).resolve().parent.parent)
    assert "-m wzswitch" in params
    assert "--desinstalar" in params


def test_lanzar_helper_desinstalacion_cancelado_y_error(monkeypatch, tmp_path):
    shell, _, errores = _fake_shell(retorno=5, errores=1223)
    ok, mensaje = instalacion.lanzar_helper_desinstalacion(
        tmp_path / "datos", _shell=shell, _ultimo_error=errores
    )
    assert ok is False
    assert "No se hizo ningún cambio" in mensaje

    shell, _, errores = _fake_shell(retorno=0, errores=5)
    ok, mensaje = instalacion.lanzar_helper_desinstalacion(
        tmp_path / "datos", _shell=shell, _ultimo_error=errores
    )
    assert ok is False
    assert "no pudo pedir el permiso" in mensaje


# ----------------------------------------------------------- servicio M7


def test_servicio_desinstalar_conserva_datos_por_defecto(tmp_path, monkeypatch):
    rutas_obj = _rutas_tmp(tmp_path)
    data = Path(rutas_obj.data_dir)
    (data / "backups").mkdir(parents=True)
    (data / "backups" / "config_original.txt").write_text("orig\n", encoding="utf-8")
    borrado = []
    monkeypatch.setattr(
        instalacion, "borrar_setup_resultado", lambda d: borrado.append(d)
    )
    lanzados = []
    monkeypatch.setattr(
        instalacion,
        "lanzar_helper_desinstalacion",
        lambda d: lanzados.append(d) or (True, None),
    )
    monkeypatch.setattr(
        instalacion,
        "esperar_resultado_helper",
        lambda d: {"ok": True, "paso": "listo", "mensaje": "Equalizer APO se desinstaló."},
    )

    resultado = servicio.desinstalar_equipo(rutas_obj)

    assert resultado.ok is True
    assert resultado.datos == {"datos_conservados": True}
    assert borrado == [data]
    assert lanzados == [data]
    assert data.is_dir()
    assert (data / "backups" / "config_original.txt").exists()
    assert "conservaron" in resultado.mensaje


def test_servicio_desinstalar_borra_datos_solo_si_se_pide(tmp_path, monkeypatch):
    rutas_obj = _rutas_tmp(tmp_path)
    data = Path(rutas_obj.data_dir)
    (data / "estado.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(instalacion, "borrar_setup_resultado", lambda d: None)
    monkeypatch.setattr(
        instalacion, "lanzar_helper_desinstalacion", lambda d: (True, None)
    )
    monkeypatch.setattr(
        instalacion,
        "esperar_resultado_helper",
        lambda d: {"ok": True, "paso": "listo", "mensaje": "Equalizer APO se desinstaló."},
    )

    resultado = servicio.desinstalar_equipo(rutas_obj, borrar_datos=True)

    assert resultado.ok is True
    assert resultado.datos == {"datos_conservados": False}
    assert not data.exists()
    assert "borraron" in resultado.mensaje


def test_servicio_desinstalar_borrar_datos_sin_carpeta_no_falla(tmp_path, monkeypatch):
    rutas_obj = _rutas_tmp(tmp_path)
    # La carpeta de datos no existe: no debe ser un error.
    import shutil

    shutil.rmtree(rutas_obj.data_dir)
    monkeypatch.setattr(instalacion, "borrar_setup_resultado", lambda d: None)
    monkeypatch.setattr(
        instalacion, "lanzar_helper_desinstalacion", lambda d: (True, None)
    )
    monkeypatch.setattr(
        instalacion,
        "esperar_resultado_helper",
        lambda d: {"ok": True, "paso": "listo", "mensaje": "Equalizer APO se desinstaló."},
    )

    resultado = servicio.desinstalar_equipo(rutas_obj, borrar_datos=True)

    assert resultado.ok is True
    assert resultado.datos == {"datos_conservados": False}


def test_servicio_desinstalar_errores_y_log(tmp_path, monkeypatch):
    rutas_obj = _rutas_tmp(tmp_path)
    monkeypatch.setattr(instalacion, "borrar_setup_resultado", lambda d: None)

    monkeypatch.setattr(
        instalacion,
        "lanzar_helper_desinstalacion",
        lambda d: (False, "No se pudo lanzar."),
    )
    r1 = servicio.desinstalar_equipo(rutas_obj)
    assert r1.ok is False
    assert "No se pudo lanzar." in r1.mensaje

    monkeypatch.setattr(
        instalacion, "lanzar_helper_desinstalacion", lambda d: (True, None)
    )
    monkeypatch.setattr(instalacion, "esperar_resultado_helper", lambda d: None)
    r2 = servicio.desinstalar_equipo(rutas_obj)
    assert r2.ok is False
    assert "no respondió" in r2.mensaje

    monkeypatch.setattr(
        instalacion,
        "esperar_resultado_helper",
        lambda d: {"ok": False, "paso": "desinstalacion", "mensaje": "Falló el desinstalador."},
    )
    r3 = servicio.desinstalar_equipo(rutas_obj)
    assert r3.ok is False
    assert r3.datos == {"paso": "desinstalacion"}
    assert "Falló el desinstalador." in r3.mensaje

    log = Path(rutas_obj.log_path).read_text(encoding="utf-8")
    assert "No se pudo lanzar." in log
    assert "no respondió" in log
    assert "[desinstalacion] Falló el desinstalador." in log


def test_servicio_desinstalar_falla_borrar_datos(tmp_path, monkeypatch):
    rutas_obj = _rutas_tmp(tmp_path)
    monkeypatch.setattr(instalacion, "borrar_setup_resultado", lambda d: None)
    monkeypatch.setattr(
        instalacion, "lanzar_helper_desinstalacion", lambda d: (True, None)
    )
    monkeypatch.setattr(
        instalacion,
        "esperar_resultado_helper",
        lambda d: {"ok": True, "paso": "listo", "mensaje": "Equalizer APO se desinstaló."},
    )

    def falla_rmtree(ruta):
        raise OSError("archivo en uso")

    monkeypatch.setattr(servicio.shutil, "rmtree", falla_rmtree)
    resultado = servicio.desinstalar_equipo(rutas_obj, borrar_datos=True)

    assert resultado.ok is False
    assert "archivo en uso" in resultado.mensaje
    assert resultado.datos == {"datos_conservados": False}
    assert Path(rutas_obj.data_dir).exists()


# --------------------------------------------------------------- CLI y main


def test_cli_desinstalar_pasa_borrar_datos(tmp_path, monkeypatch):
    rutas_obj = _rutas_tmp(tmp_path)
    llamadas = []
    monkeypatch.setattr(
        servicio,
        "desinstalar_equipo",
        lambda rutas, borrar_datos=False: llamadas.append(borrar_datos)
        or resultado_ok("Listo."),
    )

    rc = cli.main(
        [
            "--config-dir",
            str(rutas_obj.config_dir),
            "--data-dir",
            str(rutas_obj.data_dir),
            "desinstalar",
        ]
    )
    assert rc == 0
    assert llamadas == [False]

    rc = cli.main(
        [
            "--config-dir",
            str(rutas_obj.config_dir),
            "--data-dir",
            str(rutas_obj.data_dir),
            "desinstalar",
            "--borrar-datos",
        ]
    )
    assert rc == 0
    assert llamadas == [False, True]


def test_main_desinstalar_con_data_dir_llama_al_helper(tmp_path, monkeypatch):
    vistos = {}

    def fake_desinstalador(data_dir):
        vistos["data_dir"] = data_dir
        return 0

    monkeypatch.setattr(instalacion, "ejecutar_modo_desinstalador", fake_desinstalador)
    rc = main_mod.main(["--desinstalar", "--data-dir", str(tmp_path / "datos")])
    assert rc == 0
    assert vistos == {"data_dir": str(tmp_path / "datos")}


def test_desinstalar_como_usuario_pregunta_y_borra_datos(tmp_path, monkeypatch):
    data = tmp_path / "datos"
    data.mkdir()
    (data / "estado.json").write_text("{}", encoding="utf-8")
    rutas_falsas = rutas.resolver_rutas(
        config_dir=str(tmp_path / "config"),
        data_dir=str(data),
        detectar=False,
    )
    monkeypatch.setattr(rutas, "resolver_rutas", lambda **kwargs: rutas_falsas)
    monkeypatch.setattr(
        servicio,
        "desinstalar_equipo",
        lambda rutas_obj, borrar_datos=False: resultado_ok("Equalizer APO se desinstaló."),
    )
    mensajes = []

    def fake_mensaje(texto, si_no=False):
        mensajes.append((texto, si_no))
        return 6 if si_no else 1

    monkeypatch.setattr(main_mod, "_mensaje_windows", fake_mensaje)

    rc = main_mod._desinstalar_como_usuario()

    assert rc == 0
    assert not data.exists()
    assert len(mensajes) == 2
    assert mensajes[0][1] is True
    assert "¿Borrar también" in mensajes[0][0]
    assert "borraron" in mensajes[1][0]


def test_desinstalar_como_usuario_conserva_si_responde_no(tmp_path, monkeypatch):
    data = tmp_path / "datos"
    data.mkdir()
    (data / "estado.json").write_text("{}", encoding="utf-8")
    rutas_falsas = rutas.resolver_rutas(
        config_dir=str(tmp_path / "config"),
        data_dir=str(data),
        detectar=False,
    )
    monkeypatch.setattr(rutas, "resolver_rutas", lambda **kwargs: rutas_falsas)
    monkeypatch.setattr(
        servicio,
        "desinstalar_equipo",
        lambda rutas_obj, borrar_datos=False: resultado_ok("Equalizer APO se desinstaló."),
    )
    mensajes = []
    monkeypatch.setattr(
        main_mod,
        "_mensaje_windows",
        lambda texto, si_no=False: mensajes.append((texto, si_no)) or 7,
    )

    rc = main_mod._desinstalar_como_usuario()

    assert rc == 0
    assert data.is_dir()
    assert (data / "estado.json").exists()
    assert len(mensajes) == 1
    assert mensajes[0][1] is True


def test_desinstalar_como_usuario_informa_error_sin_preguntar(tmp_path, monkeypatch):
    data = tmp_path / "datos"
    rutas_falsas = rutas.resolver_rutas(
        config_dir=str(tmp_path / "config"),
        data_dir=str(data),
        detectar=False,
    )
    monkeypatch.setattr(rutas, "resolver_rutas", lambda **kwargs: rutas_falsas)
    monkeypatch.setattr(
        servicio,
        "desinstalar_equipo",
        lambda rutas_obj, borrar_datos=False: resultado_error("Cancelaste el permiso."),
    )
    mensajes = []
    monkeypatch.setattr(
        main_mod,
        "_mensaje_windows",
        lambda texto, si_no=False: mensajes.append((texto, si_no)) or 1,
    )

    rc = main_mod._desinstalar_como_usuario()

    assert rc == 1
    assert mensajes == [("Cancelaste el permiso.", False)]
