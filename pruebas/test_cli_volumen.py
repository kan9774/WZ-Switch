"""M9: comando `volumen` de la CLI (ESPECIFICACION 9/15.3).

Solo carpetas temporales; nada de registro, audio ni datos reales.
"""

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


def _config(cfg) -> str:
    return (Path(cfg[0]) / "config.txt").read_text(encoding="utf-8")


def _estado(cfg):
    return json.loads((Path(cfg[1]) / "estado.json").read_text(encoding="utf-8"))


def test_volumen_valido_con_perfil_aplica_preamp(cfg, capsys):
    cli.main(_argv(cfg, "perfiles", "aplicar", "Juego.txt"))
    codigo = cli.main(_argv(cfg, "volumen", "2.5"))
    assert codigo == 0
    assert _config(cfg) == "Preamp: +2.5 dB\nInclude: wzswitch\\Juego.txt\n"


def test_volumen_cero_es_valido(cfg, capsys):
    cli.main(_argv(cfg, "perfiles", "aplicar", "Juego.txt"))
    codigo = cli.main(_argv(cfg, "volumen", "0"))
    assert codigo == 0
    assert _estado(cfg)["volumen_extra_db"] == 0


@pytest.mark.parametrize("valor", ["-0.5", "6.5", "3.2", "texto", "2,5"])
def test_volumen_invalido_codigo_4_sin_tocar_nada(cfg, capsys, valor):
    cli.main(_argv(cfg, "perfiles", "aplicar", "Juego.txt"))
    antes = _config(cfg)
    codigo = cli.main(_argv(cfg, "volumen", valor))
    assert codigo == 4
    assert _config(cfg) == antes
    assert _estado(cfg)["volumen_extra_db"] == 0


def test_estado_muestra_volumen_extra(cfg, capsys):
    cli.main(_argv(cfg, "volumen", "1.5"))
    capsys.readouterr()
    codigo = cli.main(_argv(cfg, "estado"))
    assert codigo == 0
    assert "Volumen extra: +1.5 dB" in capsys.readouterr().out
