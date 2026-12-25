"""Pruebas del parser de perfiles (ESPECIFICACION 3.1)."""

from wzswitch.perfiles import (
    mensaje_channel_no_soportado,
    mensaje_preamp_con_coma,
    parsear_texto,
)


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


def test_preamp_con_coma_decimal_se_rechaza():
    # El separador decimal del Preamp es punto: la coma no se acepta (ESPEC. 3.1).
    perfil = parsear_texto("Preamp: -6,2 dB\nFilter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41\n")
    assert perfil.preamp is None
    assert len(perfil.filtros) == 1  # el filtro sigue siendo válido
    # la línea con coma queda como directiva desconocida
    assert any("Preamp" in texto for _, texto in perfil.directivas_desconocidas)


def test_channel_all_es_directiva_neutra():
    # ESPECIFICACION 3.1: `Channel: all` no cuenta como filtro ni suma al preamp.
    perfil = parsear_texto(
        "Channel: all\n"
        "Filter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41\n"
    )
    assert perfil.directivas_desconocidas == []
    assert perfil.lineas_invalidas == []
    assert len(perfil.filtros) == 1
    assert perfil.preamp is None


def test_channel_all_minusculas_y_con_espacios():
    perfil = parsear_texto("channel:   ALL\n")
    assert perfil.directivas_desconocidas == []


def test_channel_distinto_de_all_queda_como_desconocido():
    perfil = parsear_texto(
        "Filter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41\n"
        "Channel: L\n"
    )
    assert len(perfil.filtros) == 1
    assert [n for n, _ in perfil.directivas_desconocidas] == [2]


def test_mensaje_channel_no_soportado_indica_la_linea():
    perfil = parsear_texto(
        "Channel: all\n"
        "Channel: R\n"
    )
    mensaje = mensaje_channel_no_soportado(perfil.directivas_desconocidas)
    assert mensaje
    assert "línea 2" in mensaje
    assert "Channel: all" in mensaje


def test_mensaje_channel_no_soportado_none_si_todo_es_all():
    perfil = parsear_texto("Channel: all\n")
    assert mensaje_channel_no_soportado(perfil.directivas_desconocidas) is None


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
    # Sin Q, q queda en None: APO usa S = 0.9 (ESPECIFICACION 3.1/3.2).
    assert ls.tipo == "LS" and ls.q is None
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


def test_lsc_y_hsc_validos():
    # LSC/HSC entran al parser y al cálculo de preamp como LS/HS (ESPECIFICACION 3.1).
    perfil = parsear_texto(
        "Filter 1: ON LSC Fc 100 Hz Gain 4 dB Q 0.707\n"
        "Filter 2: ON HSC Fc 8000 Hz Gain 3 dB\n"
    )
    assert perfil.lineas_invalidas == []
    assert [f.tipo for f in perfil.filtros] == ["LSC", "HSC"]
    assert perfil.filtros[0].q == 0.707
    assert perfil.filtros[1].q is None  # sin Q: APO usa S = 0.9


def test_lsc_con_pendiente_en_db_es_invalida():
    # La forma con pendiente (dB/octava) no se soporta para el preamp: la línea
    # se marca inválida y no genera filtro (ESPECIFICACION 3.1).
    perfil = parsear_texto("Filter 1: ON LSC 10.8 dB Fc 300 Hz Gain 5.0 dB\n")
    assert perfil.filtros == []
    assert len(perfil.lineas_invalidas) == 1
    assert perfil.lineas_invalidas[0][0] == 1  # número de línea


def test_ls_y_hs_con_pendiente_en_db_son_invalidas():
    # La pendiente (dB/octava) no se soporta para el preamp en ningún shelf
    # (ESPECIFICACION 3.1); APO sí la admite (S = pendiente/12), pero fuera
    # del alcance del cálculo de preamp de WZ Switch.
    perfil = parsear_texto(
        "Filter 1: ON LS 6 dB Fc 300 Hz Gain 5 dB\n"
        "Filter 2: ON HS 10.8 dB Fc 3000 Hz Gain 5 dB\n"
    )
    assert perfil.filtros == []
    assert len(perfil.lineas_invalidas) == 2


def test_mensaje_preamp_con_coma():
    perfil = parsear_texto("Preamp: -6,2 dB\nFilter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41\n")
    msg = mensaje_preamp_con_coma(perfil.directivas_desconocidas)
    assert msg is not None
    assert "coma" in msg.lower()
    assert "punto" in msg.lower()
    # un Preamp con punto no dispara el mensaje
    ok = parsear_texto("Preamp: -6.2 dB\n")
    assert mensaje_preamp_con_coma(ok.directivas_desconocidas) is None


def test_filtro_con_coma_decimal_es_invalido():
    # ESPECIFICACION 3.1: los números de filtros usan punto decimal, no coma.
    perfil = parsear_texto(
        "Filter 1: ON PK Fc 1000,5 Hz Gain 3 dB Q 1,41\n"
        "Filter 2: ON PK Fc 1000 Hz Gain 3,5 dB Q 1.41\n"
        "Filter 3: ON PK Fc 1000 Hz Gain 3 dB Q 1.4\n"
    )
    assert [f.numero_linea for f in perfil.filtros] == [3]
    assert [n for n, _ in perfil.lineas_invalidas] == [1, 2]