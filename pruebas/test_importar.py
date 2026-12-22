"""Pruebas de `importar` (S7, ESPECIFICACION 3.6). Solo carpetas temporales."""

import re
from pathlib import Path

import pytest

from wzswitch import importar as importar_mod
from wzswitch.catalogo import cargar_catalogo
from wzswitch.rutas import resolver_rutas

CORTES_SOLOS = (
    "Filter 1: ON PK Fc 100 Hz Gain -3 dB Q 1.41\n"
    "Filter 2: ON PK Fc 10000 Hz Gain -3 dB Q 1.41\n"
)

# Perfil típico de APO real: `Device:` de otra PC y `Channel: all`.
CON_DEVICE_Y_CHANNEL = (
    "Device: {11111111-2222-3333-4444-555555555555}\n"
    "Channel: all\n"
    "Filter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41\n"
)

# Preset real del repo viejo: no está en este proyecto; la prueba se salta
# hasta que el usuario lo aporte (no se reconstruye).
WARZONE_PASSI = Path(__file__).resolve().parent / "datos" / "warzone_passi.txt"


def _perfil(rutas, nombre):
    return (Path(rutas.perfiles_dir) / nombre).read_text(encoding="utf-8")


def test_importar_mantener_escribe_y_registra(rutas_tmp, datos_dir):
    resultado = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", preamp="mantener"
    )
    assert resultado.ok
    assert resultado.codigo == "ok"
    assert resultado.datos["archivo"] == "autoeq_valido.txt"

    # el contenido queda tal cual (sin preamp)
    assert "Preamp:" not in _perfil(rutas_tmp, "autoeq_valido.txt")
    assert "Filter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41" in _perfil(
        rutas_tmp, "autoeq_valido.txt"
    )

    entrada = cargar_catalogo(rutas_tmp)["perfiles"]["autoeq_valido.txt"]
    assert entrada["categoria"] == "Importado"
    assert entrada["origen"] == "importado"
    assert entrada["modelo"] is None
    assert entrada["importado_en"]


def test_importar_preguntar_con_propuesta_pide_confirmacion(rutas_tmp, datos_dir):
    resultado = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", preamp="preguntar"
    )
    assert resultado.codigo == "requiere_confirmacion"
    datos = resultado.datos
    assert datos["motivo"] == "preamp"
    assert datos["preamp_actual"] is None
    assert abs(datos["propuesta"] - (-6.0)) <= 0.15
    assert datos["archivo_sugerido"] == "autoeq_valido.txt"
    # no se escribió nada
    assert not (Path(rutas_tmp.perfiles_dir) / "autoeq_valido.txt").exists()


def test_importar_preguntar_sin_propuesta_importa_directo(rutas_tmp, tmp_path, datos_dir):
    # perfil solo-cortes: pico negativo, no hay propuesta de preamp
    origen = tmp_path / "solo_cortes.txt"
    origen.write_text(CORTES_SOLOS, encoding="utf-8")

    resultado = importar_mod.importar_perfil(
        rutas_tmp, origen, preamp="preguntar"
    )
    assert resultado.ok
    assert resultado.codigo == "ok"
    assert (Path(rutas_tmp.perfiles_dir) / "solo_cortes.txt").exists()


def test_importar_aceptar_aplica_preamp(rutas_tmp, datos_dir):
    resultado = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", preamp="aceptar"
    )
    assert resultado.ok
    contenido = _perfil(rutas_tmp, "autoeq_valido.txt")
    assert "Preamp:" in contenido
    m = re.search(r"Preamp:\s*([+-]?\d+(?:[.,]\d+)?)", contenido)
    assert m
    assert abs(float(m.group(1).replace(",", ".")) - (-6.0)) <= 0.2


def test_importar_insuficiente_reporta_motivo(rutas_tmp, datos_dir):
    resultado = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "con_preamp_insuficiente.txt", preamp="preguntar"
    )
    assert resultado.codigo == "requiere_confirmacion"
    assert resultado.datos["motivo"] == "preamp"
    assert resultado.datos["preamp_actual"] == -2.0
    assert abs(resultado.datos["propuesta"] - (-6.0)) <= 0.15


def test_importar_directiva_desconocida_rechaza(rutas_tmp, datos_dir):
    resultado = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "invalido_directiva.txt", preamp="mantener"
    )
    assert not resultado.ok
    assert "No parece un perfil" in resultado.mensaje
    assert "línea" in resultado.mensaje


def test_importar_preamp_con_coma_rechaza_con_mensaje_claro(rutas_tmp, tmp_path):
    origen = tmp_path / "coma.txt"
    origen.write_text(
        "Preamp: -6,2 dB\nFilter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41\n",
        encoding="utf-8",
    )
    resultado = importar_mod.importar_perfil(rutas_tmp, origen, preamp="mantener")
    assert not resultado.ok
    assert "coma" in resultado.mensaje.lower()
    assert "punto" in resultado.mensaje.lower()
    # no se escribió ningún perfil
    assert not (Path(rutas_tmp.perfiles_dir) / "coma.txt").exists()


def test_importar_lsc_hsc(rutas_tmp, datos_dir):
    resultado = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "lsc_hsc.txt", preamp="mantener"
    )
    assert resultado.ok
    contenido = _perfil(rutas_tmp, "lsc_hsc.txt")
    assert "LSC" in contenido
    assert "HSC" in contenido


def test_importar_channel_all_y_quita_device(rutas_tmp, tmp_path):
    origen = tmp_path / "con_device.txt"
    origen.write_text(CON_DEVICE_Y_CHANNEL, encoding="utf-8")

    resultado = importar_mod.importar_perfil(rutas_tmp, origen, preamp="mantener")
    assert resultado.ok
    contenido = _perfil(rutas_tmp, "con_device.txt")
    assert "Device:" not in contenido
    assert "Channel: all" in contenido
    assert "Filter 1: ON PK" in contenido
    # Se avisa al usuario (datos y mensaje) y el archivo original no se toca.
    assert resultado.datos["advertencias"]
    assert "Device:" in resultado.datos["advertencias"][0]
    assert "Device:" in resultado.mensaje
    assert origen.read_text(encoding="utf-8") == CON_DEVICE_Y_CHANNEL


def test_importar_varias_lineas_device_avisa_cantidad(rutas_tmp, tmp_path):
    origen = tmp_path / "dos_device.txt"
    origen.write_text(
        "Device: {11111111-2222-3333-4444-555555555555}\n"
        "Filter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41\n"
        "Device: {AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE}\n",
        encoding="utf-8",
    )
    resultado = importar_mod.importar_perfil(rutas_tmp, origen, preamp="mantener")
    assert resultado.ok
    assert "Device:" not in _perfil(rutas_tmp, "dos_device.txt")
    aviso = resultado.datos["advertencias"][0]
    assert "2 líneas" in aviso
    assert "1, 3" in aviso


def test_importar_channel_no_soportado_rechaza_con_linea(rutas_tmp, tmp_path):
    origen = tmp_path / "canal_l.txt"
    origen.write_text(
        "Filter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41\n"
        "Channel: L\n",
        encoding="utf-8",
    )
    resultado = importar_mod.importar_perfil(rutas_tmp, origen, preamp="mantener")
    assert not resultado.ok
    assert resultado.codigo == "validacion"
    assert "línea 2" in resultado.mensaje
    assert "Channel: L" in resultado.mensaje
    assert "Channel: all" in resultado.mensaje
    assert not (Path(rutas_tmp.perfiles_dir) / "canal_l.txt").exists()


def test_previsualizar_incluye_aviso_device(rutas_tmp, tmp_path):
    origen = tmp_path / "con_device.txt"
    origen.write_text(CON_DEVICE_Y_CHANNEL, encoding="utf-8")
    resultado = importar_mod.previsualizar_importacion(rutas_tmp, origen)
    assert resultado.ok
    assert any("Device:" in a for a in resultado.datos["advertencias"])


@pytest.mark.skipif(
    not WARZONE_PASSI.exists(), reason="falta warzone_passi.txt (no se reconstruye)"
)
def test_warzone_passi_preamp_menos_5_9(rutas_tmp):
    # Aceptación de M5: el preset real importa y el preamp calculado da -5.9 dB.
    resultado = importar_mod.previsualizar_importacion(rutas_tmp, WARZONE_PASSI)
    assert resultado.ok
    assert resultado.datos["necesario"] == pytest.approx(-5.9, abs=0.05)


def test_importar_sin_filtros_validos_rechaza(rutas_tmp, datos_dir):
    resultado = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "invalido_sin_filtros.txt", preamp="mantener"
    )
    assert not resultado.ok
    assert "filtro activo" in resultado.mensaje.lower()


def test_importar_origen_inexistente(rutas_tmp, tmp_path):
    resultado = importar_mod.importar_perfil(
        rutas_tmp, tmp_path / "no_existe.txt", preamp="mantener"
    )
    assert not resultado.ok
    assert "No se encontró" in resultado.mensaje


def test_importar_archivo_demasiado_grande_rechaza(rutas_tmp, tmp_path):
    grande = tmp_path / "grande.txt"
    grande.write_bytes(b"x" * (importar_mod.TAMANIO_MAXIMO + 1))
    resultado = importar_mod.importar_perfil(rutas_tmp, grande, preamp="mantener")
    assert not resultado.ok
    assert "demasiado grande" in resultado.mensaje


def test_importar_colision_agrega_sufijo(rutas_tmp, datos_dir):
    primero = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", preamp="mantener"
    )
    segundo = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", preamp="mantener"
    )
    assert primero.datos["archivo"] == "autoeq_valido.txt"
    assert segundo.datos["archivo"] == "autoeq_valido (2).txt"
    assert (Path(rutas_tmp.perfiles_dir) / "autoeq_valido (2).txt").exists()


def test_importar_nombre_personalizado(rutas_tmp, datos_dir):
    resultado = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", nombre="Mi perfil", preamp="mantener"
    )
    assert resultado.ok
    assert resultado.datos["archivo"] == "Mi perfil.txt"
    assert (Path(rutas_tmp.perfiles_dir) / "Mi perfil.txt").exists()


def test_importar_nombre_vacio_usa_predeterminado(rutas_tmp, datos_dir):
    resultado = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", nombre="", preamp="mantener"
    )
    assert resultado.ok
    assert resultado.datos["archivo"] == "Perfil importado.txt"


def test_importar_modelo_se_limpia(rutas_tmp, datos_dir):
    resultado = importar_mod.importar_perfil(
        rutas_tmp,
        datos_dir / "autoeq_valido.txt",
        modelo="  Sony WH-1000XM4  ",
        preamp="mantener",
    )
    assert resultado.ok
    entrada = cargar_catalogo(rutas_tmp)["perfiles"]["autoeq_valido.txt"]
    assert entrada["modelo"] == "Sony WH-1000XM4"


def test_importar_modelo_en_blanco_queda_none(rutas_tmp, datos_dir):
    resultado = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", modelo="   ", preamp="mantener"
    )
    assert resultado.ok
    entrada = cargar_catalogo(rutas_tmp)["perfiles"]["autoeq_valido.txt"]
    assert entrada["modelo"] is None


def test_importar_escribe_utf8_sin_bom(rutas_tmp, datos_dir):
    importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", preamp="mantener"
    )
    datos = (Path(rutas_tmp.perfiles_dir) / "autoeq_valido.txt").read_bytes()
    assert not datos.startswith(b"\xef\xbb\xbf")  # sin BOM
    assert b"\r" not in datos  # saltos LF


def test_importar_perfiles_dir_none_es_error(tmp_path, datos_dir):
    rutas = resolver_rutas(config_dir=None, data_dir=str(tmp_path / "d"), detectar=False)
    assert rutas.perfiles_dir is None
    resultado = importar_mod.importar_perfil(
        rutas, datos_dir / "autoeq_valido.txt", preamp="mantener"
    )
    assert not resultado.ok
    assert "no está instalado" in resultado.mensaje.lower()


# ---------------------------------------------------------------------------
# previsualizar_importacion (Paso 3, ESPECIFICACION 8.4)
# ---------------------------------------------------------------------------


def _archivos_bajo(dir):
    """Rutas relativas de todos los archivos bajo `dir` (para comparar árboles)."""
    return sorted(str(p.relative_to(dir)) for p in Path(dir).rglob("*") if p.is_file())


def test_previsualizar_valido_no_escribe_nada(rutas_tmp, datos_dir):
    antes = _archivos_bajo(rutas_tmp.config_dir)
    resultado = importar_mod.previsualizar_importacion(
        rutas_tmp, datos_dir / "autoeq_valido.txt"
    )
    assert resultado.ok
    assert resultado.codigo == "ok"
    datos = resultado.datos
    assert datos["nombre_original"] == "autoeq_valido"
    assert datos["preamp_actual"] is None
    assert abs(datos["propuesta"] - (-6.0)) <= 0.15
    assert datos["necesario"] is not None
    assert datos["motivo"] == "falta"
    assert datos["filtros_validos"] >= 1
    assert datos["archivo_sugerido"] == "autoeq_valido.txt"
    assert datos["lineas_invalidas"] == 0
    # no se escribió nada (ni perfiles, ni estado, ni catálogo)
    assert _archivos_bajo(rutas_tmp.config_dir) == antes


def test_previsualizar_solo_cortes_sin_propuesta(rutas_tmp, tmp_path):
    origen = tmp_path / "solo_cortes.txt"
    origen.write_text(CORTES_SOLOS, encoding="utf-8")
    resultado = importar_mod.previsualizar_importacion(rutas_tmp, origen)
    assert resultado.ok
    datos = resultado.datos
    assert datos["propuesta"] is None
    assert datos["necesario"] is None
    assert datos["motivo"] is None
    assert datos["filtros_validos"] == 2
    assert datos["nombre_original"] == "solo_cortes"


def test_previsualizar_archivo_invalido_mismo_mensaje_que_importar(rutas_tmp, datos_dir):
    resultado = importar_mod.previsualizar_importacion(
        rutas_tmp, datos_dir / "invalido_directiva.txt"
    )
    importacion = importar_mod.importar_perfil(
        rutas_tmp, datos_dir / "invalido_directiva.txt", preamp="mantener"
    )
    assert not resultado.ok
    assert resultado.codigo == "validacion"
    assert not importacion.ok
    assert resultado.mensaje == importacion.mensaje


def test_previsualizar_coma_devuelve_validacion(rutas_tmp, tmp_path):
    origen = tmp_path / "coma.txt"
    origen.write_text(
        "Preamp: -6,2 dB\nFilter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41\n",
        encoding="utf-8",
    )
    pv = importar_mod.previsualizar_importacion(rutas_tmp, origen)
    im = importar_mod.importar_perfil(rutas_tmp, origen, preamp="mantener")
    assert not pv.ok
    assert pv.codigo == "validacion"
    assert pv.mensaje == im.mensaje


def test_previsualizar_origen_inexistente(rutas_tmp, tmp_path):
    resultado = importar_mod.previsualizar_importacion(
        rutas_tmp, tmp_path / "no_existe.txt"
    )
    assert not resultado.ok
    assert resultado.codigo == "validacion"
    assert "No se encontró" in resultado.mensaje


def test_servicio_previsualizar_delega(rutas_tmp, datos_dir):
    from wzswitch import servicio

    resultado = servicio.previsualizar_importacion(
        rutas_tmp, datos_dir / "autoeq_valido.txt"
    )
    assert resultado.ok
    assert resultado.datos["nombre_original"] == "autoeq_valido"


def test_servicio_perfil_existe(rutas_tmp, datos_dir):
    from wzswitch import servicio

    assert servicio.perfil_existe(rutas_tmp, "autoeq_valido.txt") is False
    servicio.importar_perfil(
        rutas_tmp, datos_dir / "autoeq_valido.txt", preamp="mantener"
    )
    assert servicio.perfil_existe(rutas_tmp, "autoeq_valido.txt") is True


def test_contar_respaldos_solo_cuenta_fechados(rutas_tmp):
    from wzswitch import config_apo, servicio

    assert config_apo.contar_respaldos(rutas_tmp) == 0
    assert servicio.contar_respaldos(rutas_tmp) == 0
    backups = Path(rutas_tmp.backups_dir)
    backups.mkdir(parents=True, exist_ok=True)
    (backups / "config_20240101_120000_000.txt").write_text("x", encoding="utf-8")
    (backups / "config_original.txt").write_text("x", encoding="utf-8")
    assert config_apo.contar_respaldos(rutas_tmp) == 1
    assert servicio.contar_respaldos(rutas_tmp) == 1