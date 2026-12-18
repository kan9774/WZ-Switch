"""M3: detección en solo lectura de una instalación real de Equalizer APO.

ESPECIFICACION 2.1/7.3 y HOJA-DE-RUTA M3: instalado solo si están la clave
**y** los archivos reales; si la clave quedó huérfana, solo se avisa y nunca
se borra nada del registro.

Estas pruebas nunca tocan el registro real ni el audio real: la parte de
registro se inyecta con `info_registro` y la de archivos con `existe_archivo`
o con `tmp_path`.
"""

from wzswitch import registro_apo

CLAVE_OK = {
    "instalado": True,
    "install_dir": r"C:\APO",
    "config_dir": r"C:\APO\config",
    "version": "1.4.2",
}
SIN_CLAVE = {"instalado": False, "install_dir": None, "config_dir": None, "version": None}


def _check(files):
    """Devuelve un `existe_archivo` falso a partir de un conjunto de rutas."""
    files = {str(f) for f in files}
    return lambda ruta: str(ruta) in files


ARCHIVOS_COMPLETOS = [r"C:\APO\EqualizerAPO.dll", r"C:\APO\config\config.txt"]


def test_clave_y_archivos_instalado():
    resultado = registro_apo.evaluar_instalacion(CLAVE_OK, _check(ARCHIVOS_COMPLETOS))
    assert resultado["instalado"] is True
    assert resultado["huerfana"] is False
    assert resultado["faltan"] == []
    assert resultado["version_soportada"] is True
    assert resultado["mensaje"] is None


def test_sin_clave_no_instalado_sin_aviso_de_huerfana():
    resultado = registro_apo.evaluar_instalacion(SIN_CLAVE, _check([]))
    assert resultado["instalado"] is False
    assert resultado["huerfana"] is False
    assert resultado["faltan"] == []
    assert resultado["mensaje"] is None


def test_clave_huerfana_solo_avisar():
    resultado = registro_apo.evaluar_instalacion(CLAVE_OK, _check([]))
    assert resultado["instalado"] is False
    assert resultado["huerfana"] is True
    assert resultado["faltan"]
    assert "huérfana" in resultado["mensaje"]
    assert "no se borra" in resultado["mensaje"].lower()


def test_falta_solo_config_txt():
    existe = _check([r"C:\APO\EqualizerAPO.dll"])
    resultado = registro_apo.evaluar_instalacion(CLAVE_OK, existe)
    assert resultado["instalado"] is False
    assert resultado["huerfana"] is True
    assert any("config.txt" in faltante for faltante in resultado["faltan"])


def test_faltan_ejecutables_pero_hay_config_txt():
    existe = _check([r"C:\APO\config\config.txt"])
    resultado = registro_apo.evaluar_instalacion(CLAVE_OK, existe)
    assert resultado["instalado"] is False
    assert resultado["huerfana"] is True
    assert any("InstallPath" in faltante for faltante in resultado["faltan"])


def test_cualquiera_de_los_ejecutables_vale():
    for nombre in ("DeviceSelector.exe", "Configurator.exe", "Editor.exe", "EqualizerAPO.dll"):
        existe = _check([rf"C:\APO\{nombre}", r"C:\APO\config\config.txt"])
        resultado = registro_apo.evaluar_instalacion(CLAVE_OK, existe)
        assert resultado["instalado"] is True, nombre


def test_clave_sin_rutas_se_considera_huerfana():
    info = {"instalado": True, "install_dir": None, "config_dir": None, "version": None}
    resultado = registro_apo.evaluar_instalacion(info, _check([]))
    assert resultado["instalado"] is False
    assert resultado["huerfana"] is True


def test_version_14x_es_soportada():
    info = dict(CLAVE_OK, version="1.4.0")
    resultado = registro_apo.evaluar_instalacion(info, _check(ARCHIVOS_COMPLETOS))
    assert resultado["version_soportada"] is True
    assert resultado["mensaje"] is None


def test_version_que_no_es_14x_avisar_modo_limitado():
    info = dict(CLAVE_OK, version="1.3.0")
    resultado = registro_apo.evaluar_instalacion(info, _check(ARCHIVOS_COMPLETOS))
    assert resultado["version_soportada"] is False
    assert "1.4.2" in resultado["mensaje"]


def test_version_desconocida_no_avisar():
    info = dict(CLAVE_OK, version=None)
    resultado = registro_apo.evaluar_instalacion(info, _check(ARCHIVOS_COMPLETOS))
    assert resultado["version_soportada"] is None
    assert resultado["mensaje"] is None


def test_estado_instalacion_con_registro_inyectado_y_archivos_reales(tmp_path):
    install = tmp_path / "APO"
    (install / "config").mkdir(parents=True)
    (install / "EqualizerAPO.dll").write_bytes(b"x")
    (install / "config" / "config.txt").write_text("Include: wzswitch\\Juego.txt\n", encoding="utf-8")
    info = {
        "instalado": True,
        "install_dir": str(install),
        "config_dir": str(install / "config"),
        "version": "1.4.2",
    }
    resultado = registro_apo.estado_instalacion(info)
    assert resultado["instalado"] is True
    assert resultado["huerfana"] is False


def test_estado_instalacion_usa_detectar_apo(monkeypatch, tmp_path):
    """Integración: el registro viene de `rutas.detectar_apo()` (parcheado) y
    los archivos se comprueban en `tmp_path`. Nunca se lee el registro real."""
    from wzswitch import rutas

    install = tmp_path / "APO"
    (install / "config").mkdir(parents=True)
    (install / "EqualizerAPO.dll").write_bytes(b"x")
    (install / "config" / "config.txt").write_text("", encoding="utf-8")
    monkeypatch.setattr(
        rutas,
        "detectar_apo",
        lambda: {
            "instalado": True,
            "install_dir": str(install),
            "config_dir": str(install / "config"),
            "version": "1.4.2",
        },
    )
    resultado = registro_apo.estado_instalacion()
    assert resultado["instalado"] is True

    # Clave huérfana: la clave dice instalado pero no hay archivos.
    monkeypatch.setattr(
        rutas,
        "detectar_apo",
        lambda: {
            "instalado": True,
            "install_dir": str(tmp_path / "no-existe"),
            "config_dir": str(tmp_path / "no-existe" / "config"),
            "version": "1.4.2",
        },
    )
    resultado = registro_apo.estado_instalacion()
    assert resultado["instalado"] is False
    assert resultado["huerfana"] is True