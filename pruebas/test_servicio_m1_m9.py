"""M1 (Device:/salida inválida) y M9 (volumen extra) en la capa de servicio.

Solo carpetas temporales: la lista de salidas y el cambio de salida de Windows
se inyectan (nunca se toca el registro ni el audio real).
"""

from pathlib import Path

import pytest

import wzswitch.servicio as servicio
from wzswitch.estado import guardar_estado
from wzswitch.modelos import Salida, resultado_ok

_GUID = "{311b1dea-3c4b-478d-98ff-0d9e6ac03184}"
_OTRO = "{11111111-2222-3333-4444-555555555555}"


def _config(rutas) -> str:
    return Path(rutas.config_txt).read_text(encoding="utf-8")


def _estado_con(rutas, **cambios):
    estado = servicio.obtener_estado(rutas)
    estado.update(cambios)
    guardar_estado(rutas, estado)
    return estado


def _salida(guid=_GUID, predeterminada=True):
    return Salida(guid=guid, nombre="Auriculares de prueba", es_predeterminada=predeterminada)


# --- M1: validación de la salida guardada ---


def test_salida_igual_escribe_device(rutas_tmp):
    _estado_con(rutas_tmp, salida=_GUID)
    resultado = servicio.aplicar_perfil(rutas_tmp, "Juego.txt", salidas=[_salida()])
    assert resultado.ok
    assert _config(rutas_tmp) == f"Device: {_GUID}\nInclude: wzswitch\\Juego.txt\n"


def test_salida_ausente_pide_confirmacion_y_no_escribe(rutas_tmp):
    _estado_con(rutas_tmp, salida=_GUID)
    resultado = servicio.aplicar_perfil(
        rutas_tmp, "Juego.txt", salidas=[_salida(_OTRO)]
    )
    assert resultado.codigo == "requiere_confirmacion"
    assert resultado.datos["motivo"] == "salida_invalida"
    assert resultado.datos["guid"] == _GUID
    # config.txt intacto (sin Device: ni Include:)
    assert _config(rutas_tmp) == "# config original\n"


def test_salida_desconectada_lista_vacia_pide_confirmacion(rutas_tmp):
    _estado_con(rutas_tmp, salida=_GUID)
    resultado = servicio.aplicar_perfil(rutas_tmp, "Juego.txt", salidas=[])
    assert resultado.codigo == "requiere_confirmacion"
    assert resultado.datos["motivo"] == "salida_invalida"


def test_fallo_de_enumeracion_no_bloquea_la_escritura(rutas_tmp, monkeypatch):
    _estado_con(rutas_tmp, salida=_GUID)

    def _explota(rutas):
        raise RuntimeError("PowerShell no responde")

    monkeypatch.setattr(servicio, "listar_salidas", _explota)
    resultado = servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    assert resultado.ok
    assert _config(rutas_tmp).startswith(f"Device: {_GUID}\n")


def test_reapuntar_salida_usa_predeterminada_y_guarda_estado(rutas_tmp, monkeypatch):
    _estado_con(rutas_tmp, salida=_GUID)
    monkeypatch.setattr(
        servicio, "_aplicar_salida", lambda guid, rutas: resultado_ok("ok", {"guid": guid})
    )
    resultado = servicio.reapuntar_salida(rutas_tmp, salidas=[_salida(_OTRO)])
    assert resultado.ok
    assert servicio.obtener_estado(rutas_tmp)["salida"] == _OTRO


def test_olvidar_salida_deja_salida_en_none(rutas_tmp):
    _estado_con(rutas_tmp, salida=_GUID)
    resultado = servicio.olvidar_salida(rutas_tmp)
    assert resultado.ok
    assert servicio.obtener_estado(rutas_tmp)["salida"] is None


# --- M9: volumen ---


def test_volumen_con_perfil_activo_escribe_preamp(rutas_tmp):
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    resultado = servicio.volumen(rutas_tmp, 2.5)
    assert resultado.ok
    assert _config(rutas_tmp) == "Preamp: +2.5 dB\nInclude: wzswitch\\Juego.txt\n"
    assert servicio.obtener_estado(rutas_tmp)["volumen_extra_db"] == 2.5


def test_volumen_sin_perfil_activo_solo_guarda(rutas_tmp):
    resultado = servicio.volumen(rutas_tmp, 1.5)
    assert resultado.ok
    assert resultado.datos["aplicado"] is False
    assert _config(rutas_tmp) == "# config original\n"
    assert servicio.obtener_estado(rutas_tmp)["volumen_extra_db"] == 1.5


def test_volumen_cero_quita_preamp(rutas_tmp):
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    servicio.volumen(rutas_tmp, 3.0)
    resultado = servicio.volumen(rutas_tmp, 0)
    assert resultado.ok
    assert _config(rutas_tmp) == "Include: wzswitch\\Juego.txt\n"


@pytest.mark.parametrize("valor", [-0.5, 6.5, 3.2, "texto", None])
def test_volumen_invalido_no_toca_nada(rutas_tmp, valor):
    servicio.aplicar_perfil(rutas_tmp, "Juego.txt")
    antes = _config(rutas_tmp)
    resultado = servicio.volumen(rutas_tmp, valor)
    assert not resultado.ok
    assert resultado.codigo == "validacion"
    assert _config(rutas_tmp) == antes
    assert servicio.obtener_estado(rutas_tmp)["volumen_extra_db"] == 0
