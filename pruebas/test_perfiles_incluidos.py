"""Pruebas de los perfiles incluidos (ESPECIFICACION 3.3)."""

from wzswitch.perfiles import (
    FRECUENCIAS_INCLUIDOS,
    INCLUIDOS,
    evaluar_preamp,
    es_incluido_conocido,
    generar_plano,
    parsear_archivo,
    sembrar_incluidos,
)


def _sembrar(rutas):
    return sembrar_incluidos(rutas)


def test_se_siembran_los_seis(rutas_tmp):
    creados = _sembrar(rutas_tmp)
    assert sorted(creados) == sorted(inc["archivo"] for inc in INCLUIDOS)
    for inc in INCLUIDOS:
        assert (rutas_tmp.perfiles_dir / inc["archivo"]).exists()


def test_ganancias_exactas_y_q(rutas_tmp):
    _sembrar(rutas_tmp)
    for inc in INCLUIDOS:
        if not inc["ganancias"]:
            continue
        perfil = parsear_archivo(rutas_tmp.perfiles_dir / inc["archivo"])
        assert len(perfil.filtros) == 10
        for filtro, fc, ganancia in zip(perfil.filtros, FRECUENCIAS_INCLUIDOS, inc["ganancias"]):
            assert filtro.activo is True
            assert filtro.tipo == "PK"
            assert filtro.fc == float(fc)
            assert filtro.gain == float(ganancia)
            assert filtro.q == 1.41
        assert perfil.directivas_desconocidas == []
        assert perfil.lineas_invalidas == []


def test_juego_tiene_diez_filtros_y_plano_cero(rutas_tmp):
    _sembrar(rutas_tmp)
    juego = parsear_archivo(rutas_tmp.perfiles_dir / "Juego.txt")
    assert len(juego.filtros) == 10
    plano = parsear_archivo(rutas_tmp.perfiles_dir / "Plano.txt")
    assert plano.filtros == []
    assert plano.preamp is None


def test_preamp_de_cada_incluido_es_el_necesario(rutas_tmp):
    _sembrar(rutas_tmp)
    for inc in INCLUIDOS:
        if not inc["ganancias"]:
            continue
        perfil = parsear_archivo(rutas_tmp.perfiles_dir / inc["archivo"])
        evaluacion = evaluar_preamp(perfil)
        assert evaluacion.preamp_actual == evaluacion.necesario
        assert evaluacion.propuesta is None  # ya trae el preamp correcto


def test_sembrar_dos_veces_no_pisa_cambios(rutas_tmp):
    _sembrar(rutas_tmp)
    juego = rutas_tmp.perfiles_dir / "Juego.txt"
    original = juego.read_text(encoding="ascii")
    juego.write_text("# editado a mano\n", encoding="ascii")
    creados = _sembrar(rutas_tmp)
    assert creados == []
    assert juego.read_text(encoding="ascii") == "# editado a mano\n"
    # El resto de los incluidos sigue intacto y completo.
    assert (rutas_tmp.perfiles_dir / "Musica.txt").read_text(encoding="ascii")


def test_es_incluido_conocido():
    assert es_incluido_conocido("Juego.txt")
    assert es_incluido_conocido("Plano.txt")
    assert not es_incluido_conocido("Otro.txt")


def test_generar_plano():
    assert generar_plano() == "# WZ Switch - Plano (sin filtros)\n"