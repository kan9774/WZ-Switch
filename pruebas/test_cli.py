"""Pruebas de la CLI (S10). Solo carpetas temporales; COM y registro simulados."""

import json
from pathlib import Path

import pytest

from wzswitch import cli


@pytest.fixture
def cfg(tmp_path):
    config_dir = tmp_path / "config"
    data_dir = tmp_path / "data"
    config_dir.mkdir()
    (config_dir / "config.txt").write_bytes(b"# config original\n")
    return str(config_dir), str(data_dir)


def _argv(cfg, *extra):
    config_dir, data_dir = cfg
    return ["--config-dir", config_dir, "--data-dir", data_dir, *extra]


# --- estado ---


def test_estado_json(cfg, capsys):
    codigo = cli.main(_argv(cfg, "--json", "estado"))
    assert codigo == 0
    datos = json.loads(capsys.readouterr().out)
    assert datos["ok"] is True
    assert datos["codigo"] == "ok"
    assert datos["datos"]["version"] == 1


def test_estado_texto(cfg, capsys):
    codigo = cli.main(_argv(cfg, "estado"))
    assert codigo == 0
    assert "EQ encendido" in capsys.readouterr().out


def test_estado_verificar_texto(cfg, capsys, monkeypatch):
    from wzswitch import servicio

    diagnostico = {
        "ok": True,
        "problemas": 0,
        "avisos": 0,
        "chequeos": [
            {
                "id": "apo",
                "titulo": "Equalizer APO instalado",
                "estado": "ok",
                "detalle": "Instalado (versión 1.4.2).",
            }
        ],
    }
    monkeypatch.setattr(servicio, "diagnostico", lambda rutas: diagnostico)
    codigo = cli.main(_argv(cfg, "estado", "--verificar"))
    assert codigo == 0
    salida = capsys.readouterr().out
    assert "Verificación de la instalación" in salida
    assert "[OK] Equalizer APO instalado" in salida
    assert "sin problemas" in salida


def test_estado_verificar_json_con_problemas(cfg, capsys, monkeypatch):
    from wzswitch import servicio

    diagnostico = {
        "ok": False,
        "problemas": 1,
        "avisos": 2,
        "chequeos": [
            {
                "id": "config",
                "titulo": "config.txt válido",
                "estado": "error",
                "detalle": "No se encontró config.txt.",
            },
            {
                "id": "respaldos",
                "titulo": "Respaldos disponibles",
                "estado": "aviso",
                "detalle": "No hay respaldos.",
            },
        ],
    }
    monkeypatch.setattr(servicio, "diagnostico", lambda rutas: diagnostico)
    codigo = cli.main(_argv(cfg, "--json", "estado", "--verificar"))
    assert codigo == 1
    datos = json.loads(capsys.readouterr().out)
    assert datos["ok"] is False
    assert datos["codigo"] == "error"
    assert datos["datos"]["problemas"] == 1
    assert [c["id"] for c in datos["datos"]["chequeos"]] == ["config", "respaldos"]


# --- perfiles ---


def test_perfiles_listar_json(cfg, capsys):
    codigo = cli.main(_argv(cfg, "--json", "perfiles", "listar"))
    assert codigo == 0
    datos = json.loads(capsys.readouterr().out)
    assert datos["ok"] is True
    assert any(p["archivo"] == "Juego.txt" for p in datos["datos"])


def test_perfiles_listar_texto(cfg, capsys):
    codigo = cli.main(_argv(cfg, "perfiles", "listar"))
    assert codigo == 0
    assert "Juego.txt" in capsys.readouterr().out


def test_perfiles_aplicar(cfg, capsys):
    codigo = cli.main(_argv(cfg, "perfiles", "aplicar", "Juego.txt"))
    assert codigo == 0
    config = (Path(cfg[0]) / "config.txt").read_text(encoding="utf-8")
    assert config == "Include: wzswitch\\Juego.txt\n"


def test_perfiles_aplicar_inexistente_devuelve_validacion(cfg, capsys):
    codigo = cli.main(_argv(cfg, "perfiles", "aplicar", "NoExiste.txt"))
    assert codigo == 4


def test_perfiles_eliminar_incluido_devuelve_error(cfg, capsys):
    cli.main(_argv(cfg, "perfiles", "listar"))  # siembra y sincroniza catálogo
    codigo = cli.main(_argv(cfg, "perfiles", "eliminar", "Juego.txt"))
    assert codigo == 1  # error: los incluidos no se eliminan
    assert "incluidos" in capsys.readouterr().out.lower()


def test_perfiles_importar_mantener(cfg, capsys, datos_dir):
    origen = str(datos_dir / "autoeq_valido.txt")
    codigo = cli.main(_argv(cfg, "perfiles", "importar", origen, "--preamp", "mantener"))
    assert codigo == 0
    assert (Path(cfg[0]) / "wzswitch" / "autoeq_valido.txt").exists()


def test_perfiles_importar_preguntar_pide_confirmacion(cfg, capsys, datos_dir):
    origen = str(datos_dir / "autoeq_valido.txt")
    codigo = cli.main(
        _argv(cfg, "--json", "perfiles", "importar", origen, "--preamp", "preguntar")
    )
    assert codigo == 2  # requiere_confirmacion
    datos = json.loads(capsys.readouterr().out)
    assert datos["codigo"] == "requiere_confirmacion"
    assert datos["datos"]["motivo"] == "preamp"


def test_perfiles_importar_avisa_device(cfg, capsys, tmp_path):
    origen = tmp_path / "con_device.txt"
    origen.write_text(
        "Device: {11111111-2222-3333-4444-555555555555}\n"
        "Filter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41\n",
        encoding="utf-8",
    )
    codigo = cli.main(
        _argv(cfg, "perfiles", "importar", str(origen), "--preamp", "mantener")
    )
    assert codigo == 0
    salida = capsys.readouterr().out
    assert "Device:" in salida
    contenido = (Path(cfg[0]) / "wzswitch" / "con_device.txt").read_text(encoding="utf-8")
    assert "Device:" not in contenido
    # el original no se modifica
    assert origen.read_text(encoding="utf-8").startswith("Device:")


def test_perfiles_importar_channel_l_rechaza(cfg, capsys, tmp_path):
    origen = tmp_path / "canal_l.txt"
    origen.write_text(
        "Channel: L\nFilter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41\n",
        encoding="utf-8",
    )
    codigo = cli.main(
        _argv(cfg, "perfiles", "importar", str(origen), "--preamp", "mantener")
    )
    assert codigo == 4  # validacion
    salida = capsys.readouterr().out
    assert "línea 1" in salida
    assert "Channel: all" in salida


# --- deshacer ---


def test_deshacer_sin_respaldos(cfg, capsys):
    codigo = cli.main(_argv(cfg, "--json", "deshacer"))
    assert codigo == 0
    datos = json.loads(capsys.readouterr().out)
    assert datos["datos"]["deshizo"] is False


# --- salidas (registro y COM simulados; nunca se toca el audio real) ---


def test_salidas_listar_simulado(cfg, capsys, monkeypatch):
    import wzswitch.dispositivos as disp

    monkeypatch.setattr(
        disp,
        "_listar_render_desde_registro",
        lambda: [
            {
                "guid": "{AAA}",
                "state": 1,
                "props": {disp._PKEY_NOMBRE_VISIBLE: "Salida A"},
                "fx": {},
            }
        ],
    )
    monkeypatch.setattr(disp, "_salida_predeterminada_com", lambda: "{AAA}")

    codigo = cli.main(_argv(cfg, "--json", "salidas", "listar"))
    assert codigo == 0
    datos = json.loads(capsys.readouterr().out)
    assert len(datos["datos"]) == 1
    assert datos["datos"][0]["guid"] == "{AAA}"
    assert datos["datos"][0]["es_predeterminada"] is True


def test_salidas_usar_simulado(cfg, capsys, monkeypatch):
    import wzswitch.dispositivos as disp

    monkeypatch.setattr(disp, "_ejecutar_powershell", lambda script: "OK")
    codigo = cli.main(_argv(cfg, "salidas", "usar", "{AAA}"))
    assert codigo == 0