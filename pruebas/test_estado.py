"""M9 (ESPEC. 5.2): persistencia y validación de `volumen_extra_db` en `estado.json`.

Todas con carpetas temporales (`rutas_tmp`); ninguna toca el registro ni APO real.
"""

import json

import pytest

from wzswitch.estado import cargar_estado, guardar_estado


def _escribir_estado(rutas, datos):
    rutas.estado_path.parent.mkdir(parents=True, exist_ok=True)
    rutas.estado_path.write_text(json.dumps(datos), encoding="utf-8")


def test_defecto_es_cero(rutas_tmp):
    estado = cargar_estado(rutas_tmp)
    assert estado["volumen_extra_db"] == 0


def test_estado_viejo_sin_clave_da_cero_y_conserva_el_resto(rutas_tmp):
    _escribir_estado(
        rutas_tmp,
        {"version": 1, "perfil_activo": "Juego.txt", "eq_encendido": True},
    )
    estado = cargar_estado(rutas_tmp)
    assert estado["volumen_extra_db"] == 0
    assert estado["perfil_activo"] == "Juego.txt"
    assert estado["eq_encendido"] is True


def test_valores_validos_se_conservan(rutas_tmp):
    for valor in (0.0, 0.5, 3.5, 6, 6.0):
        _escribir_estado(rutas_tmp, {"volumen_extra_db": valor})
        assert cargar_estado(rutas_tmp)["volumen_extra_db"] == valor


@pytest.mark.parametrize(
    "invalido",
    ["abc", None, -1, -0.5, 6.5, 7, 3.2, True, "3", [], {}],
)
def test_valores_invalidos_caen_a_cero_sin_corromper_el_estado(
    rutas_tmp, invalido
):
    _escribir_estado(
        rutas_tmp, {"volumen_extra_db": invalido, "perfil_activo": "Musica.txt"}
    )
    estado = cargar_estado(rutas_tmp)
    assert estado["volumen_extra_db"] == 0
    assert estado["perfil_activo"] == "Musica.txt"


def test_persistencia_ida_y_vuelta(rutas_tmp):
    estado = cargar_estado(rutas_tmp)
    estado["volumen_extra_db"] = 2.5
    guardar_estado(rutas_tmp, estado)

    guardado = json.loads(rutas_tmp.estado_path.read_text(encoding="utf-8"))
    assert guardado["volumen_extra_db"] == 2.5
    assert cargar_estado(rutas_tmp)["volumen_extra_db"] == 2.5