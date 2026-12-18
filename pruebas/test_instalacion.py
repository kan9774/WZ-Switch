"""Pruebas puras de `wzswitch/instalacion.py` (T6, ruta A).

Nunca tocan el registro real, el audio real ni ejecutan el instalador real:
las funciones reciben rutas y listas de procesos inyectadas; los efectos de
sistema se prueban por separado con monkeypatch.
"""

import hashlib
import json

from wzswitch import instalacion


# ---------------------------------------------------------------- buscador


def test_buscar_instalador_encuentra_el_vendorizado(tmp_path):
    (tmp_path / "EqualizerAPO-x64-1.4.2.exe").write_bytes(b"x")
    (tmp_path / "otro.exe").write_bytes(b"x")
    encontrado = instalacion.buscar_instalador(tmp_path)
    assert encontrado is not None
    assert encontrado.name == "EqualizerAPO-x64-1.4.2.exe"


def test_buscar_instalador_sin_instalador(tmp_path):
    (tmp_path / "LEEME.txt").write_text("poner el instalador acá", encoding="utf-8")
    assert instalacion.buscar_instalador(tmp_path) is None


def test_buscar_instalador_carpeta_inexistente(tmp_path):
    assert instalacion.buscar_instalador(tmp_path / "no-existe") is None


def test_mensaje_instalador_faltante():
    mensaje = instalacion.mensaje_instalador_faltante()
    assert "Falta el instalador de Equalizer APO en la app" in mensaje
    assert "https://sourceforge.net/projects/equalizerapo/" in mensaje


# ------------------------------------------------------------ verificador


def test_verificar_instalador_falta(tmp_path):
    ok, mensaje = instalacion.verificar_instalador(tmp_path / "nada.exe")
    assert ok is False
    assert mensaje


def _exe_de_1mb(ruta):
    ruta.write_bytes(b"\0" * (1024 * 1024 + 1))
    return ruta


def test_verificar_instalador_muy_chico(tmp_path):
    chiquito = tmp_path / "EqualizerAPO-x64-1.4.2.exe"
    chiquito.write_bytes(b"\0" * 10)
    ok, mensaje = instalacion.verificar_instalador(chiquito)
    assert ok is False
    assert mensaje


def test_verificar_instalador_ok(tmp_path):
    exe = _exe_de_1mb(tmp_path / "EqualizerAPO-x64-1.4.2.exe")
    ok, mensaje = instalacion.verificar_instalador(exe)
    assert ok is True
    assert mensaje is None


def test_verificar_instalador_sha256_correcto(tmp_path):
    exe = _exe_de_1mb(tmp_path / "EqualizerAPO-x64-1.4.2.exe")
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    (tmp_path / "SHA256SUMS.txt").write_text(
        f"{digest}  EqualizerAPO-x64-1.4.2.exe\n", encoding="utf-8"
    )
    ok, mensaje = instalacion.verificar_instalador(exe)
    assert ok is True
    assert mensaje is None


def test_verificar_instalador_sha256_incorrecto(tmp_path):
    exe = _exe_de_1mb(tmp_path / "EqualizerAPO-x64-1.4.2.exe")
    (tmp_path / "SHA256SUMS.txt").write_text(
        "0" * 64 + "  EqualizerAPO-x64-1.4.2.exe\n", encoding="utf-8"
    )
    ok, mensaje = instalacion.verificar_instalador(exe)
    assert ok is False
    assert "sha" in mensaje.lower() or "verific" in mensaje.lower()


# -------------------------------------------------------------------- M4


def test_juegos_abiertos_ninguno():
    procesos = [("Calculator.exe", None), ("explorer.exe", r"C:\Windows\explorer.exe")]
    assert instalacion.juegos_abiertos(procesos) == []


def test_juegos_abiertos_por_nombre():
    procesos = [("Call of Duty.exe", None)]
    detectados = instalacion.juegos_abiertos(procesos)
    assert detectados == ["Call of Duty.exe"]


def test_juegos_abiertos_warzone():
    detectados = instalacion.juegos_abiertos([("Warzone.exe", None)])
    assert detectados == ["Warzone.exe"]


def test_juegos_abiertos_por_ruta_call_of_duty():
    procesos = [
        (
            "CODEX.exe",
            r"D:\Juegos\Call of Duty\Modern Warfare III\CODEX.exe",
        )
    ]
    detectados = instalacion.juegos_abiertos(procesos)
    assert detectados == ["CODEX.exe"]


def test_juegos_abiertos_launcher():
    detectados = instalacion.juegos_abiertos([("Battle.net.exe", None)])
    assert detectados == ["Battle.net.exe"]


def test_juegos_abiertos_vacio():
    assert instalacion.juegos_abiertos([]) == []


# -------------------------------------------------------------- comandos


def test_comando_instalacion_silencioso(tmp_path):
    exe = tmp_path / "EqualizerAPO-x64-1.4.2.exe"
    assert instalacion.comando_instalacion(exe) == [str(exe), "/S"]


def test_comandos_icacls(tmp_path):
    config_dir = tmp_path / "config"
    config_txt = config_dir / "config.txt"
    perfiles = config_dir / "wzswitch"
    comandos = instalacion.comandos_icacls(config_txt, perfiles, r"PC\Carlos")
    assert comandos == [
        ["icacls", str(config_txt), "/grant", r"PC\Carlos:(M)"],
        ["icacls", str(perfiles), "/grant", r"PC\Carlos:(OI)(CI)M"],
    ]


def test_argumentos_helper():
    args = instalacion.argumentos_helper(r"PC\Carlos", r"C:\datos")
    assert args == ["--configurar", "--usuario", r"PC\Carlos", "--data-dir", r"C:\datos"]


# ---------------------------------------------------- setup_resultado.json


def test_ruta_setup_resultado(tmp_path):
    assert instalacion.ruta_setup_resultado(tmp_path) == tmp_path / "setup_resultado.json"


def test_leer_setup_resultado_valido(tmp_path):
    ruta = tmp_path / "setup_resultado.json"
    ruta.write_text(
        json.dumps({"ok": True, "paso": "listo", "mensaje": "Todo listo"}),
        encoding="utf-8",
    )
    datos = instalacion.leer_setup_resultado(tmp_path)
    assert datos == {"ok": True, "paso": "listo", "mensaje": "Todo listo"}


def test_leer_setup_resultado_inexistente(tmp_path):
    assert instalacion.leer_setup_resultado(tmp_path) is None


def test_leer_setup_resultado_corrupto(tmp_path):
    (tmp_path / "setup_resultado.json").write_text("{no-json", encoding="utf-8")
    assert instalacion.leer_setup_resultado(tmp_path) is None


def test_leer_setup_resultado_claves_incompletas(tmp_path):
    (tmp_path / "setup_resultado.json").write_text(
        json.dumps({"ok": True}), encoding="utf-8"
    )
    assert instalacion.leer_setup_resultado(tmp_path) is None


def test_borrar_setup_resultado(tmp_path):
    ruta = tmp_path / "setup_resultado.json"
    ruta.write_text("{}", encoding="utf-8")
    instalacion.borrar_setup_resultado(tmp_path)
    assert not ruta.exists()
    # Si no existe, no lanza.
    instalacion.borrar_setup_resultado(tmp_path)


# ---------------------------------------------------------------- RunOnce


def test_valor_runonce(tmp_path):
    app = tmp_path / "WZ Switch.exe"
    valor = instalacion.valor_runonce(app)
    assert valor == f'"{app}"'


def test_nombre_runonce_es_fijo():
    assert instalacion.NOMBRE_RUNONCE == "WZSwitch"