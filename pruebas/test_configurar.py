"""Pruebas de la configuración T6 (ruta A): `servicio.configurar_equipo` y
CLI `configurar`.

Nada real se toca: detección M3, lanzamiento del helper, permisos y selector
se monkeypatchean; la APO se simula con carpetas temporales (ESPECIFICACION
S12: nunca registro ni audio real).
"""

import json
from pathlib import Path

import pytest

from wzswitch import cli, config_apo, instalacion, registro_apo, servicio
from wzswitch.estado import cargar_estado
from wzswitch.modelos import (
    resultado_confirmacion,
    resultado_error,
    resultado_ok,
)


def _info(
    instalado=True,
    version="1.4.2",
    config_dir=None,
    install_dir=None,
    huerfana=False,
    faltan=None,
    mensaje=None,
):
    """Dict con la forma de `registro_apo.estado_instalacion()`."""
    soportada = None
    if version:
        soportada = tuple(str(version).split(".")[:2]) == ("1", "4")
    return {
        "instalado": instalado,
        "clave": True,
        "huerfana": huerfana,
        "faltan": faltan or [],
        "install_dir": install_dir,
        "config_dir": config_dir,
        "version": version,
        "version_soportada": soportada,
        "mensaje": mensaje,
    }


def _no_lanza(*args, **kwargs):
    raise AssertionError("no se debe lanzar el helper en este caso")


def _helper_ok(monkeypatch, llamadas=None):
    """Simula un helper elevado que termina bien (nunca eleva de verdad)."""
    def fake_lanzar(usuario, data_dir):
        if llamadas is not None:
            llamadas.append((usuario, str(data_dir)))
        return True, None

    monkeypatch.setattr(instalacion, "obtener_usuario", lambda: "PC\\CARLOS")
    monkeypatch.setattr(instalacion, "lanzar_helper", fake_lanzar)
    monkeypatch.setattr(
        instalacion,
        "esperar_resultado_helper",
        lambda data_dir, **kwargs: {"ok": True, "paso": "listo", "mensaje": "Listo"},
    )


# ----------------------------------------------------------------- servicio


def test_configurar_ya_completo(rutas_tmp, monkeypatch):
    estado = cargar_estado(rutas_tmp)
    estado["primer_uso_completo"] = True
    monkeypatch.setattr(instalacion, "lanzar_helper", _no_lanza)

    resultado = servicio.configurar_equipo(rutas_tmp, estado=estado, procesos=[])

    assert resultado.ok
    assert resultado.datos.get("ya_configurado") is True


def test_configurar_juego_abierto_frena_todo(rutas_tmp, monkeypatch):
    monkeypatch.setattr(instalacion, "lanzar_helper", _no_lanza)
    monkeypatch.setattr(
        registro_apo,
        "estado_instalacion",
        lambda *a, **k: pytest.fail("no se debe detectar APO con el juego abierto"),
    )

    resultado = servicio.configurar_equipo(
        rutas_tmp, procesos=[("Warzone.exe", None), ("Calculator.exe", None)]
    )

    assert not resultado.ok
    assert "Warzone.exe" in resultado.mensaje
    assert resultado.datos.get("procesos") == ["Warzone.exe"]


def test_configurar_clave_huerfana_solo_avisa(rutas_tmp, monkeypatch):
    monkeypatch.setattr(
        registro_apo,
        "estado_instalacion",
        lambda *a, **k: _info(
            instalado=False,
            version=None,
            huerfana=True,
            faltan=["config.txt en ConfigPath"],
            mensaje=(
                "La clave de registro de Equalizer APO quedó huérfana: faltan "
                "config.txt en ConfigPath. No se borra nada del registro."
            ),
        ),
    )

    resultado = servicio.configurar_equipo(rutas_tmp, procesos=[])

    assert not resultado.ok
    assert "huérfana" in resultado.mensaje
    assert "no se borra" in resultado.mensaje.lower()
    assert resultado.datos.get("huerfana") is True
    # El estado no se marca configurado.
    assert cargar_estado(rutas_tmp)["primer_uso_completo"] is False


def test_configurar_instala_via_helper(rutas_tmp, tmp_path, monkeypatch):
    install_dir = tmp_path / "APO"
    install_dir.mkdir()
    (install_dir / "DeviceSelector.exe").write_bytes(b"\0")
    config_dir = tmp_path / "config"  # la misma carpeta que la fixture

    llamadas = {"detecciones": 0}

    def fake_estado(*args, **kwargs):
        llamadas["detecciones"] += 1
        if llamadas["detecciones"] == 1:
            return _info(instalado=False, version=None)
        return _info(instalado=True, config_dir=str(config_dir), install_dir=str(install_dir))

    lanzados = []
    monkeypatch.setattr(instalacion, "obtener_usuario", lambda: "PC\\CARLOS")
    monkeypatch.setattr(
        instalacion,
        "lanzar_helper",
        lambda usuario, data_dir: lanzados.append((usuario, str(data_dir))) or (True, None),
    )
    monkeypatch.setattr(
        instalacion,
        "esperar_resultado_helper",
        lambda data_dir, **kwargs: {"ok": True, "paso": "listo", "mensaje": "Todo listo"},
    )
    monkeypatch.setattr(registro_apo, "estado_instalacion", fake_estado)
    # Tras instalar, `resolver_rutas` debe encontrar la APO nueva.
    monkeypatch.setattr(
        "wzswitch.rutas.detectar_apo",
        lambda: {
            "instalado": True,
            "install_dir": str(install_dir),
            "config_dir": str(config_dir),
            "version": "1.4.2",
        },
    )

    resultado = servicio.configurar_equipo(rutas_tmp, procesos=[])

    assert resultado.ok, resultado.mensaje
    assert resultado.datos.get("requiere_selector") is True
    assert resultado.datos.get("juego_aplicado") is True
    # El usuario se obtuvo y se pasó al helper antes de elevar.
    assert lanzados == [("PC\\CARLOS", str(rutas_tmp.data_dir))]

    estado = cargar_estado(rutas_tmp)
    assert estado["primer_uso_completo"] is True
    assert estado["version_apo_configurada"] == "1.4.2"
    assert estado.get("perfil_activo") == "Juego.txt"

    # Incluidos sembrados y Juego aplicado sobre el config.txt de la APO.
    assert (config_dir / "wzswitch" / "Juego.txt").is_file()
    assert (config_dir / "config.txt").read_bytes() != b"# config original\n"
    # El original quedó respaldado (primer uso, 7.3).
    assert (rutas_tmp.backups_dir / "config_original.txt").is_file()


def test_configurar_uac_cancelado(rutas_tmp, monkeypatch):
    monkeypatch.setattr(
        registro_apo, "estado_instalacion", lambda *a, **k: _info(instalado=False, version=None)
    )
    monkeypatch.setattr(instalacion, "obtener_usuario", lambda: "PC\\X")
    monkeypatch.setattr(
        instalacion,
        "lanzar_helper",
        lambda usuario, data_dir: (False, "No se hizo ningún cambio. Podés intentarlo de nuevo."),
    )

    resultado = servicio.configurar_equipo(rutas_tmp, procesos=[])

    assert not resultado.ok
    assert resultado.mensaje == "No se hizo ningún cambio. Podés intentarlo de nuevo."
    assert cargar_estado(rutas_tmp)["primer_uso_completo"] is False


def test_configurar_helper_falla(rutas_tmp, monkeypatch):
    monkeypatch.setattr(
        registro_apo, "estado_instalacion", lambda *a, **k: _info(instalado=False, version=None)
    )
    monkeypatch.setattr(instalacion, "obtener_usuario", lambda: "PC\\X")
    monkeypatch.setattr(instalacion, "lanzar_helper", lambda usuario, data_dir: (True, None))
    monkeypatch.setattr(
        instalacion,
        "esperar_resultado_helper",
        lambda data_dir, **kwargs: {
            "ok": False,
            "paso": "instalador",
            "mensaje": "Falta el instalador de Equalizer APO en la app.",
        },
    )

    resultado = servicio.configurar_equipo(rutas_tmp, procesos=[])

    assert not resultado.ok
    assert "Falta el instalador" in resultado.mensaje
    assert resultado.datos.get("paso") == "instalador"


def test_configurar_helper_no_responde(rutas_tmp, monkeypatch):
    monkeypatch.setattr(
        registro_apo, "estado_instalacion", lambda *a, **k: _info(instalado=False, version=None)
    )
    monkeypatch.setattr(instalacion, "obtener_usuario", lambda: "PC\\X")
    monkeypatch.setattr(instalacion, "lanzar_helper", lambda usuario, data_dir: (True, None))
    monkeypatch.setattr(instalacion, "esperar_resultado_helper", lambda data_dir, **kwargs: None)

    resultado = servicio.configurar_equipo(rutas_tmp, procesos=[])

    assert not resultado.ok
    assert "no respondió" in resultado.mensaje


def test_configurar_con_apo_142_instalado_no_reinstala(rutas_tmp, monkeypatch):
    """Ya hay APO 1.4.2: igual se pide el UAC para permisos (el helper no
    reinstala: ver test_modo_helper_ya_instalado_da_permisos), se siembran
    incluidos, se aplica Juego y se marca el primer uso."""
    llamadas = []
    _helper_ok(monkeypatch, llamadas)
    monkeypatch.setattr(
        registro_apo,
        "estado_instalacion",
        lambda *a, **k: _info(
            instalado=True,
            version="1.4.2",
            config_dir=str(rutas_tmp.config_dir),
            install_dir=str(rutas_tmp.config_dir),
        ),
    )

    resultado = servicio.configurar_equipo(rutas_tmp, procesos=[])

    assert resultado.ok, resultado.mensaje
    assert llamadas == [("PC\\CARLOS", str(rutas_tmp.data_dir))]
    estado = cargar_estado(rutas_tmp)
    assert estado["primer_uso_completo"] is True
    assert estado.get("perfil_activo") == "Juego.txt"
    assert estado["version_apo_configurada"] == "1.4.2"
    assert (Path(rutas_tmp.config_dir) / "wzswitch" / "Juego.txt").is_file()
    assert (Path(rutas_tmp.backups_dir) / "config_original.txt").is_file()


def test_configurar_version_limitada_avisa_pero_configura(rutas_tmp, monkeypatch):
    _helper_ok(monkeypatch)
    monkeypatch.setattr(
        registro_apo,
        "estado_instalacion",
        lambda *a, **k: _info(
            instalado=True,
            version="1.3.0",
            config_dir=str(rutas_tmp.config_dir),
            install_dir=str(rutas_tmp.config_dir),
            mensaje="WZ Switch está probado con Equalizer APO 1.4.2.",
        ),
    )

    resultado = servicio.configurar_equipo(rutas_tmp, procesos=[])

    assert resultado.ok, resultado.mensaje
    assert "1.4.2" in resultado.mensaje
    estado = cargar_estado(rutas_tmp)
    assert estado["primer_uso_completo"] is True
    assert estado["version_apo_configurada"] == "1.3.0"


def test_configurar_si_la_aplicacion_pide_confirmacion_no_marca(rutas_tmp, monkeypatch):
    _helper_ok(monkeypatch)
    monkeypatch.setattr(
        registro_apo,
        "estado_instalacion",
        lambda *a, **k: _info(
            instalado=True,
            config_dir=str(rutas_tmp.config_dir),
            install_dir=str(rutas_tmp.config_dir),
        ),
    )
    monkeypatch.setattr(
        config_apo,
        "aplicar_perfil_a_config",
        lambda rutas, estado, archivo, forzar=False: resultado_confirmacion(
            "config.txt cambió por fuera.", {"motivo": "config_modificado"}
        ),
    )

    resultado = servicio.configurar_equipo(rutas_tmp, procesos=[])

    assert not resultado.ok
    assert resultado.codigo == "requiere_confirmacion"
    assert cargar_estado(rutas_tmp)["primer_uso_completo"] is False


# ---------------------------------------------------------------------- CLI


def _argv_configurar(rutas, *extra):
    return [
        "--config-dir", str(rutas.config_dir),
        "--data-dir", str(rutas.data_dir),
        *extra,
        "configurar",
    ]


def test_cli_configurar_ok_abre_selector(rutas_tmp, monkeypatch, capsys, tmp_path):
    install_dir = tmp_path / "APO"
    monkeypatch.setattr(
        servicio,
        "configurar_equipo",
        lambda rutas, estado=None, procesos=None: resultado_ok(
            "Equipo configurado. Marcá tu salida en el selector de Equalizer APO.",
            {"requiere_selector": True, "install_dir": str(install_dir)},
        ),
    )
    abiertos = []
    monkeypatch.setattr(
        instalacion, "abrir_selector_official", lambda install: abiertos.append(install) or True
    )

    codigo = cli.main(_argv_configurar(rutas_tmp))

    assert codigo == 0
    assert abiertos == [str(install_dir)]
    assert "Equipo configurado" in capsys.readouterr().out


def test_cli_configurar_error_sale_con_codigo_1(rutas_tmp, monkeypatch, capsys):
    monkeypatch.setattr(
        servicio,
        "configurar_equipo",
        lambda rutas, estado=None, procesos=None: resultado_error(
            "Cerrá el juego antes de continuar: Warzone.exe.",
            {"procesos": ["Warzone.exe"]},
        ),
    )

    codigo = cli.main(_argv_configurar(rutas_tmp))

    assert codigo == 1
    assert "Warzone.exe" in capsys.readouterr().out


def test_cli_configurar_json_reporta_selector_no_abierto(rutas_tmp, monkeypatch, capsys):
    monkeypatch.setattr(
        servicio,
        "configurar_equipo",
        lambda rutas, estado=None, procesos=None: resultado_ok(
            "Equipo configurado.", {"requiere_selector": True, "install_dir": None}
        ),
    )
    monkeypatch.setattr(instalacion, "abrir_selector_official", lambda install: False)

    codigo = cli.main(_argv_configurar(rutas_tmp, "--json"))

    assert codigo == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["ok"] is True
    assert salida["datos"]["selector_abierto"] is False