"""Pruebas del parser de perfiles (ESPECIFICACION 3.1)."""

from wzswitch.perfiles import parsear_texto


def test_autoeq_con_numero_de_filtro():
    perfil = parsear_texto(
        "# AutoEq\nFilter 1: ON PK Fc 20 Hz Gain -0.5 dB Q 1.41\n"
        "Filter 2: ON PK Fc 1000 Hz Gain 6 dB Q 1.41\n"
    )
    assert perfil.preamp is None
    assert len(perfil.filtros) == 2
    f1, f2 = perfil.filtros
    assert (f1.activo, f1.tipo, f1.fc, f1.gain, f1.q) == (True, "PK", 20.0, -0.5, 1.41)
    assert (f2.activo, f2.tipo, f2.fc, f2.gain, f2.q) == (True, "PK", 1000.0, 6.0, 1.41)
    assert [f.indice for f in perfil.filtros] == [1, 2]
    assert perfil.lineas_invalidas == []
    assert perfil.directivas_desconocidas == []


def test_filter_sin_numero():
    perfil = parsear_texto("Filter: ON PK Fc 500 Hz Gain 2 dB Q 1.0\n")
    assert len(perfil.filtros) == 1
    assert perfil.filtros[0].fc == 500.0


def test_minusculas():
    perfil = parsear_texto("filter 1: on pk fc 1000 hz gain 3 db q 1.41\n")
    assert len(perfil.filtros) == 1
    f = perfil.filtros[0]
    assert f.activo is True
    assert f.tipo == "PK"
    assert f.fc == 1000.0
    assert f.gain == 3.0
    assert f.q == 1.41


def test_sin_on_o_off_es_on():
    perfil = parsear_texto("Filter 1: PK Fc 1000 Hz Gain 3 dB Q 1.41\n")
    assert perfil.filtros[0].activo is True


def test_off_no_cuenta_como_activo():
    perfil = parsear_texto("Filter 1: OFF PK Fc 1000 Hz Gain 6 dB Q 1.41\n")
    assert len(perfil.filtros) == 1
    assert perfil.filtros[0].activo is False


def test_comentario_al_final_de_linea():
    perfil = parsear_texto(
        "Filter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41 # mi comentario\n"
    )
    assert len(perfil.filtros) == 1
    f = perfil.filtros[0]
    assert f.fc == 1000.0 and f.gain == 6.0 and f.q == 1.41
    # La linea original se conserva tal cual.
    assert "comentario" in f.linea


def test_preamp_con_coma_decimal():
    perfil = parsear_texto("Preamp: -6,2 dB\nFilter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41\n")
    assert perfil.preamp == -6.2


def test_lineas_invalidas_con_numero_de_linea():
    texto = (
        "Filter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41\n"  # linea 1 valida
        "\n"  # linea 2 en blanco
        "Filter 2: ON PK Fc 99000 Hz Gain 3 dB Q 1.41\n"  # linea 3: Fc fuera de rango
        "Filter 3: ON XTIP Fc 100 Hz Gain 1 dB Q 1.0\n"  # linea 4: tipo desconocido
        "Filter 4: ON PK Fc 100 Hz Gain 1 dB\n"  # linea 5: PK sin Q
    )
    perfil = parsear_texto(texto)
    assert len(perfil.filtros) == 1
    numeros = [n for n, _ in perfil.lineas_invalidas]
    assert numeros == [3, 4, 5]
    # El texto original de la linea invalida se conserva.
    assert "99000" in dict(perfil.lineas_invalidas)[3]


def test_gain_fuera_de_rango():
    perfil = parsear_texto("Filter 1: ON PK Fc 1000 Hz Gain 30 dB Q 1.41\n")
    assert perfil.filtros == []
    assert len(perfil.lineas_invalidas) == 1


def test_directivas_desconocidas():
    texto = (
        "# comentario\n"
        "Filter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41\n"
        "AlgoRaro: valor\n"
        "Otra cosa\n"
    )
    perfil = parsear_texto(texto)
    assert len(perfil.filtros) == 1
    assert [n for n, _ in perfil.directivas_desconocidas] == [3, 4]
    assert perfil.lineas_invalidas == []


def test_archivo_vacio():
    perfil = parsear_texto("")
    assert perfil.preamp is None
    assert perfil.filtros == []
    assert perfil.lineas_invalidas == []
    assert perfil.directivas_desconocidas == []


def test_ls_y_hs_con_q_opcional():
    perfil = parsear_texto(
        "Filter 1: ON LS Fc 100 Hz Gain 4 dB\n"
        "Filter 2: ON HS Fc 4000 Hz Gain 3 dB Q 0.8\n"
    )
    ls, hs = perfil.filtros
    assert ls.tipo == "LS" and ls.q == 0.707
    assert hs.tipo == "HS" and hs.q == 0.8


def test_tipos_solo_fc_validos():
    perfil = parsear_texto(
        "Filter 1: ON LP Fc 8000 Hz\n"
        "Filter 2: ON NO Fc 50 Hz\n"
    )
    assert [f.tipo for f in perfil.filtros] == ["LP", "NO"]
    assert perfil.filtros[0].gain is None


def test_saltos_de_linea_windows():
    perfil = parsear_texto("Preamp: -3 dB\r\nFilter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41\r\n")
    assert perfil.preamp == -3.0
    assert len(perfil.filtros) == 1