"""Fixtures compartidas: rutas temporales sin tocar el registro ni APO real."""

import os
import sys
from pathlib import Path

# La UI se prueba offscreen: nunca abrir ventanas reales durante pytest.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from wzswitch.rutas import resolver_rutas  # noqa: E402

DATOS = Path(__file__).resolve().parent / "datos"


@pytest.fixture
def rutas_tmp(tmp_path):
    """Carpeta de configuración temporal con `config.txt` inicial y datos temporales."""
    config_dir = tmp_path / "config"
    data_dir = tmp_path / "data"
    config_dir.mkdir()
    (config_dir / "config.txt").write_bytes(b"# config original\n")
    return resolver_rutas(
        config_dir=str(config_dir), data_dir=str(data_dir), detectar=False
    )


@pytest.fixture
def datos_dir():
    """Carpeta `pruebas/datos` con los archivos de ejemplo."""
    return DATOS