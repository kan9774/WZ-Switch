"""Pruebas de `eliminar` (S8, ESPECIFICACION 3.7 / sección 6). Solo carpetas temporales."""

import re
from pathlib import Path

import pytest

from wzswitch import eliminar as eliminar_mod
from wzswitch.catalogo import cargar_catalogo, sincronizar_catalogo
from wzswitch.config_apo import aplicar_perfil_a_config
from wzswitch.estado import cargar_estado
from wzswitch.perfiles import sembrar_incluidos


@pytest.fixture
def rutas(rutas_tmp):
    sembrar_incluidos(rutas_tmp)
    return rutas_tmp


def _importar(rutas, datos_dir, nombre_archivo="autoeq_valido.txt"):
    from wzswitch import importar as importar_mod

    resultado = importar_mod.importar_perfil(
        rutas, datos_dir / nombre_archivo, preamp="mantener"
    )
    assert resultado.ok
    return resultado.datos["archivo"]


def _en_papelera(rutas) -> list:
    carpeta = Path(rutas.papelera_dir)
    if not carpeta.is_dir():
        return []
    return sorted(carpeta.iterdir())


def test_eliminar_importado_mueve_a_papelera(rutas, datos_dir):
    archivo = _importar(rutas, datos_dir)
    estado = cargar_estado(rutas)

    resultado = eliminar_mod.eliminar_perfil(rutas, estado, archivo)

    assert resultado.ok
    assert resultado.codigo == "ok"
    assert resultado.datos["archivo"] == archivo
    assert resultado.datos["estaba_activo"] is False
    assert resultado.datos["papelera"]

    # ya no está en perfiles_dir pero sí en la papelera
    assert not (Path(rutas.perfiles_dir) / archivo).exists()
    papelera = _en_papelera(rutas)
    assert len(papelera) == 1
    assert papelera[0].name.endswith(f"_{archivo}")
    assert re.match(r"^\d{8}_\d{6}_\d{3}_", papelera[0].name)

    # sale del catálogo; ultimo_perfil (Juego.txt) no se toca
    assert archivo not in cargar_catalogo(rutas)["perfiles"]
    assert cargar_estado(rutas)["ultimo_perfil"] == "Juego.txt"


def test_eliminar_activo_aplica_plano_primero(rutas, datos_dir):
    archivo = _importar(rutas, datos_dir)
    aplicar_perfil_a_config(rutas, cargar_estado(rutas), archivo)
    estado = cargar_estado(rutas)
    assert estado["perfil_activo"] == archivo

    resultado = eliminar_mod.eliminar_perfil(rutas, estado, archivo)

    assert resultado.ok
    assert resultado.datos["estaba_activo"] is True
    # config.txt quedó en Plano
    assert "Plano.txt" in Path(rutas.config_txt).read_text(encoding="utf-8")
    # el archivo se movió a la papelera
    assert len(_en_papelera(rutas)) == 1
    # estado final
    nuevo = cargar_estado(rutas)
    assert nuevo["perfil_activo"] == "Plano.txt"
    assert nuevo["ultimo_perfil"] == "Plano.txt"
    assert nuevo["eq_encendido"] is False


def test_eliminar_incluido_rechazado(rutas, datos_dir):
    sincronizar_catalogo(rutas)  # registro Juego.txt como incluido
    estado = cargar_estado(rutas)

    resultado = eliminar_mod.eliminar_perfil(rutas, estado, "Juego.txt")

    assert not resultado.ok
    assert "incluidos no se eliminan" in resultado.mensaje
    assert (Path(rutas.perfiles_dir) / "Juego.txt").exists()


def test_eliminar_incluido_con_catalogo_viejo(rutas, datos_dir):
    # sin sincronizar: el catálogo está vacío, pero Juego.txt es un incluido conocido
    estado = cargar_estado(rutas)
    resultado = eliminar_mod.eliminar_perfil(rutas, estado, "Juego.txt")
    assert not resultado.ok
    assert "incluidos no se eliminan" in resultado.mensaje


def test_eliminar_inexistente_devuelve_no_encontrado(rutas, datos_dir):
    estado = cargar_estado(rutas)
    resultado = eliminar_mod.eliminar_perfil(rutas, estado, "NoExiste.txt")
    assert not resultado.ok
    assert resultado.codigo == "no_encontrado"


def test_eliminar_archivo_ausente_en_disco_limpia_catalogo(rutas, datos_dir):
    archivo = _importar(rutas, datos_dir)
    # el archivo desaparece del disco (pero sigue en el catálogo)
    (Path(rutas.perfiles_dir) / archivo).unlink()
    estado = cargar_estado(rutas)

    resultado = eliminar_mod.eliminar_perfil(rutas, estado, archivo)

    assert resultado.ok
    assert resultado.datos["papelera"] is None
    assert archivo not in cargar_catalogo(rutas)["perfiles"]
    assert _en_papelera(rutas) == []


def test_eliminar_nombre_invalido(rutas, datos_dir):
    estado = cargar_estado(rutas)
    resultado = eliminar_mod.eliminar_perfil(rutas, estado, "../malo.txt")
    assert not resultado.ok
    assert resultado.codigo == "validacion"


def test_eliminar_perfiles_dir_none_es_error(tmp_path, datos_dir):
    from wzswitch.rutas import resolver_rutas

    rutas = resolver_rutas(config_dir=None, data_dir=str(tmp_path / "d"), detectar=False)
    estado = cargar_estado(rutas)
    resultado = eliminar_mod.eliminar_perfil(rutas, estado, "autoeq_valido.txt")
    assert not resultado.ok
    assert "no está instalado" in resultado.mensaje.lower()