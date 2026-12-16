"""Pruebas de `dispositivos` (S9, ESPECIFICACION 3.8). 100 % con datos simulados.

Ninguna prueba toca el registro real ni el audio real: los lectores de registro,
COM y PowerShell se sustituyen con `monkeypatch`.
"""

import sys

import pytest

import wzswitch.dispositivos as disp


# --- helpers puros ---


def test_minisculas_baja_las_claves():
    assert disp._minisculas({"AbC": 1, "D_E": 2}) == {"abc": 1, "d_e": 2}


def test_nombre_desde_properties_ambos():
    props = {
        disp._PKEY_NOMBRE_VISIBLE: "Sonar - Gaming",
        disp._PKEY_NOMBRE_DISPOSITIVO: "Sonar Virtual Audio Device",
    }
    assert (
        disp._nombre_desde_properties(props)
        == "Sonar - Gaming (Sonar Virtual Audio Device)"
    )


def test_nombre_desde_properties_solo_visible():
    assert disp._nombre_desde_properties({disp._PKEY_NOMBRE_VISIBLE: "Auriculares"}) == "Auriculares"


def test_nombre_desde_properties_solo_dispositivo():
    props = {disp._PKEY_NOMBRE_DISPOSITIVO: "Realtek Audio"}
    assert disp._nombre_desde_properties(props) == "Realtek Audio"


def test_nombre_desde_properties_vacio():
    assert disp._nombre_desde_properties({}) == "Dispositivo sin nombre"


def test_nombre_desde_properties_ignora_cadenas_vacias():
    props = {disp._PKEY_NOMBRE_VISIBLE: "  ", disp._PKEY_NOMBRE_DISPOSITIVO: "X"}
    assert disp._nombre_desde_properties(props) == "X"


def test_nombre_desde_properties_no_distingue_mayusculas():
    props = {disp._PKEY_NOMBRE_VISIBLE.upper(): "Altavoz"}
    assert disp._nombre_desde_properties(props) == "Altavoz"


@pytest.mark.parametrize("pid", [1, 2, 5, 6, 7])
def test_apo_activo_por_pid_valido(pid):
    fx = {f"{disp._FX_FMTID},{pid}": f"preload {disp._APO_PRE} postload"}
    assert disp._apo_activo_desde_fx(fx) is True


def test_apo_activo_por_post():
    fx = {f"{disp._FX_FMTID},7": disp._APO_POST}
    assert disp._apo_activo_desde_fx(fx) is True


def test_apo_inactivo_en_pid_no_vigilado():
    fx = {f"{disp._FX_FMTID},3": disp._APO_PRE}
    assert disp._apo_activo_desde_fx(fx) is False


def test_apo_inactivo_con_otro_efecto():
    fx = {f"{disp._FX_FMTID},5": "{00000000-0000-0000-0000-000000000000}"}
    assert disp._apo_activo_desde_fx(fx) is False


def test_apo_inactivo_fx_vacio():
    assert disp._apo_activo_desde_fx({}) is False


# --- listar_salidas (registro y COM simulados) ---


def _crudos():
    return [
        {
            "guid": "{AAA}",
            "state": 1,
            "props": {
                disp._PKEY_NOMBRE_VISIBLE: "Sonar - Gaming",
                disp._PKEY_NOMBRE_DISPOSITIVO: "Sonar Virtual",
            },
            "fx": {},
        },
        {
            "guid": "{BBB}",
            "state": 1,
            "props": {disp._PKEY_NOMBRE_VISIBLE: "Auriculares"},
            "fx": {f"{disp._FX_FMTID},5": disp._APO_PRE},
        },
        {
            "guid": "{CCC}",
            "state": 4,
            "props": {disp._PKEY_NOMBRE_VISIBLE: "Inactivo"},
            "fx": {},
        },
    ]


def test_listar_salidas_filtra_inactivos_y_marca_predeterminada(monkeypatch):
    monkeypatch.setattr(disp, "_listar_render_desde_registro", _crudos)
    monkeypatch.setattr(disp, "_salida_predeterminada_com", lambda: "{aaa}")

    salidas = disp.listar_salidas(None)

    assert len(salidas) == 2  # {CCC} (state 4) filtrado
    a, b = salidas
    assert a.guid == "{AAA}"
    assert a.es_predeterminada is True
    assert a.nombre == "Sonar - Gaming (Sonar Virtual)"
    assert a.tiene_apo is False
    assert b.guid == "{BBB}"
    assert b.es_predeterminada is False
    assert b.nombre == "Auriculares"
    assert b.tiene_apo is True


def test_listar_salidas_com_falla_deja_predeterminada_en_falso(monkeypatch):
    monkeypatch.setattr(disp, "_listar_render_desde_registro", _crudos)
    monkeypatch.setattr(disp, "_salida_predeterminada_com", lambda: None)

    salidas = disp.listar_salidas(None)
    assert len(salidas) == 2
    assert all(not s.es_predeterminada for s in salidas)


def test_listar_salidas_registro_vacio(monkeypatch):
    monkeypatch.setattr(disp, "_listar_render_desde_registro", lambda: [])
    monkeypatch.setattr(disp, "_salida_predeterminada_com", lambda: None)
    assert disp.listar_salidas(None) == []


# --- aplicar_salida (PowerShell simulado; nunca se invoca COM real) ---


def test_aplicar_salida_guid_vacio_es_validacion():
    resultado = disp.aplicar_salida("")
    assert not resultado.ok
    assert resultado.codigo == "validacion"


def test_aplicar_salida_ok(monkeypatch):
    monkeypatch.setattr(disp, "_ejecutar_powershell", lambda script: "OK")
    resultado = disp.aplicar_salida("{AAA}")
    assert resultado.ok
    assert resultado.datos["guid"] == "{AAA}"


def test_aplicar_salida_error_del_helper(monkeypatch):
    monkeypatch.setattr(
        disp, "_ejecutar_powershell", lambda script: "HR 80070005/80070005"
    )
    resultado = disp.aplicar_salida("{AAA}")
    assert not resultado.ok
    assert resultado.datos["detalle"] == "HR 80070005/80070005"
    assert "No se pudo cambiar" in resultado.mensaje


def test_aplicar_salida_sin_respuesta(monkeypatch):
    monkeypatch.setattr(disp, "_ejecutar_powershell", lambda script: "")
    resultado = disp.aplicar_salida("{AAA}")
    assert not resultado.ok
    assert resultado.datos["detalle"] == "sin respuesta del helper"


def test_aplicar_salida_fuera_de_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    resultado = disp.aplicar_salida("{AAA}")
    assert not resultado.ok
    assert "Windows" in resultado.mensaje