"""Pruebas del preamp automatico (ESPECIFICACION 3.2)."""

import math

from wzswitch.perfiles import (
    _coeficientes_biquad,
    aplicar_preamp_al_texto,
    calcular_pico_db,
    evaluar_preamp,
    grilla_frecuencias,
    parsear_texto,
    respuesta_combinada_db,
)


def _perfil(lineas_filtros, preamp=None):
    texto = ""
    if preamp is not None:
        texto += f"Preamp: {preamp} dB\n"
    texto += "\n".join(lineas_filtros) + "\n"
    return parsear_texto(texto)


PK_6_1K = "Filter 1: ON PK Fc 1000 Hz Gain 6 dB Q 1.41"


def test_pk_6_db_necesario_neg_seis():
    evaluacion = evaluar_preamp(_perfil([PK_6_1K]))
    assert evaluacion.necesario == -6.0
    assert evaluacion.propuesta == -6.0
    assert evaluacion.motivo == "falta"


def test_dos_pk_mas_tres_dan_neg_seis_no_neg_tres():
    evaluacion = evaluar_preamp(
        _perfil([
            "Filter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41",
            "Filter 2: ON PK Fc 1000 Hz Gain 3 dB Q 1.41",
        ])
    )
    assert evaluacion.necesario == -6.0


def test_picos_lejanos_no_se_suman():
    evaluacion = evaluar_preamp(
        _perfil([
            "Filter 1: ON PK Fc 100 Hz Gain 4 dB Q 1.41",
            "Filter 2: ON PK Fc 10000 Hz Gain 4 dB Q 1.41",
        ])
    )
    # Con solapamiento despreciable entre faldones, el necesario queda en
    # -4.0 (la spec admite tolerancia de 0.15 dB); nunca en -8.0.
    assert evaluacion.necesario is not None
    assert abs(evaluacion.necesario - (-4.0)) <= 0.15
    assert evaluacion.necesario > -8.0


def test_solo_cortes_no_necesita_preamp():
    evaluacion = evaluar_preamp(
        _perfil([
            "Filter 1: ON PK Fc 100 Hz Gain -6 dB Q 1.41",
            "Filter 2: ON PK Fc 8000 Hz Gain -3 dB Q 1.41",
        ])
    )
    assert evaluacion.necesario is None
    assert evaluacion.propuesta is None
    assert evaluacion.motivo is None


def test_preamp_actual_insuficiente_propone():
    evaluacion = evaluar_preamp(_perfil([PK_6_1K], preamp=-2.0))
    assert evaluacion.propuesta == -6.0
    assert evaluacion.motivo == "insuficiente"


def test_preamp_actual_suficiente_no_propone():
    evaluacion = evaluar_preamp(_perfil([PK_6_1K], preamp=-8.0))
    assert evaluacion.necesario == -6.0
    assert evaluacion.propuesta is None


def test_preamp_actual_suficiente_sin_pico_positivo():
    evaluacion = evaluar_preamp(
        _perfil(["Filter 1: ON PK Fc 100 Hz Gain -4 dB Q 1.41"], preamp=-8.0)
    )
    assert evaluacion.necesario is None
    assert evaluacion.propuesta is None


def test_filtros_off_no_cuentan():
    evaluacion = evaluar_preamp(_perfil(["Filter 1: OFF PK Fc 1000 Hz Gain 6 dB Q 1.41"]))
    assert evaluacion.necesario is None
    assert evaluacion.propuesta is None


def test_aplicar_preamp_inserta_al_inicio_si_falta():
    texto = "# mi perfil\n" + PK_6_1K + "\n"
    resultado = aplicar_preamp_al_texto(texto, -6.0)
    lineas = resultado.split("\n")
    assert lineas[0] == "Preamp: -6.0 dB"
    assert PK_6_1K in resultado
    assert "# mi perfil" in resultado


def test_aplicar_preamp_reemplaza_la_primera():
    texto = "Preamp: -1.0 dB\n# comentario\n" + PK_6_1K + "\n"
    resultado = aplicar_preamp_al_texto(texto, -6.0)
    assert resultado.split("\n")[0] == "Preamp: -6.0 dB"
    assert "Preamp: -1.0 dB" not in resultado
    assert "# comentario" in resultado
    assert PK_6_1K in resultado


def test_aplicar_preamp_normaliza_cero_negativo():
    resultado = aplicar_preamp_al_texto(PK_6_1K + "\n", -0.04)
    assert resultado.split("\n")[0] == "Preamp: 0.0 dB"


def test_tras_aplicar_propuesta_no_supera_menos_005():
    perfil = _perfil([
        "Filter 1: ON PK Fc 100 Hz Gain 5 dB Q 1.41",
        PK_6_1K,
        "Filter 3: ON PK Fc 9000 Hz Gain 4 dB Q 1.41",
    ])
    evaluacion = evaluar_preamp(perfil)
    assert evaluacion.propuesta is not None
    combinada = respuesta_combinada_db(perfil.filtros)
    assert max(v + evaluacion.propuesta for v in combinada) <= 0.05


def test_ls_y_hs_compensados_por_el_preamp():
    # Con Q, LS/HS desplazan la esquina al centro (fuente APO, ESPEC. 3.2);
    # el preamp se calcula con esa respuesta y la compensa.
    perfil = _perfil([
        "Filter 1: ON LS Fc 100 Hz Gain 6 dB Q 0.7",
        "Filter 2: ON HS Fc 4000 Hz Gain 6 dB Q 0.7",
    ])
    evaluacion = evaluar_preamp(perfil)
    assert evaluacion.pico_db > 0
    assert evaluacion.propuesta is not None
    combinada = respuesta_combinada_db(perfil.filtros)
    assert max(v + evaluacion.propuesta for v in combinada) <= 0.05


def test_lsc_y_hsc_compensados_por_el_preamp():
    # LSC/HSC entran al cálculo de preamp con las fórmulas de LS/HS (ESPEC. 3.2).
    perfil = _perfil([
        "Filter 1: ON LSC Fc 100 Hz Gain 6 dB Q 0.7",
        "Filter 2: ON HSC Fc 4000 Hz Gain 6 dB Q 0.7",
    ])
    evaluacion = evaluar_preamp(perfil)
    assert evaluacion.pico_db > 0
    assert evaluacion.propuesta is not None
    combinada = respuesta_combinada_db(perfil.filtros)
    assert max(v + evaluacion.propuesta for v in combinada) <= 0.05


def _ref_coeficientes_shelf(tipo, fc, gain_db, q, fs=48000.0):
    """Implementación de referencia transcrita del fuente de Equalizer APO
    (BiQuadFilterFactory.cpp + BiQuadFilter.cpp + BiQuad.cpp), GPL-2.0."""
    a = 10 ** (gain_db / 40)
    if q is None:
        freq = fc  # sin Q ni pendiente: S = 0.9 y Fc directa
    else:
        freq = fc
        if tipo in ("LS", "HS"):
            # BiQuadFilter.cpp: esquina -> centro (ajuste DCX2496).
            s_eq = 1.0 / ((1.0 / (q * q) - 2.0) / (a + 1.0 / a) + 1.0)
            factor = 10.0 ** (abs(gain_db) / 80.0 / s_eq)
            freq = freq * factor if tipo == "LS" else freq / factor
    w0 = 2 * math.pi * freq / fs
    sn = math.sin(w0)
    cs = math.cos(w0)
    if q is None:
        alpha = sn / 2 * math.sqrt((a + 1 / a) * (1 / 0.9 - 1) + 2)
    else:
        alpha = sn / (2 * q)
    beta = 2 * math.sqrt(a) * alpha
    if tipo in ("LS", "LSC"):
        b = (a * ((a + 1) - (a - 1) * cs + beta),
             2 * a * ((a - 1) - (a + 1) * cs),
             a * ((a + 1) - (a - 1) * cs - beta))
        a_coef = ((a + 1) + (a - 1) * cs + beta,
                  -2 * ((a - 1) + (a + 1) * cs),
                  (a + 1) + (a - 1) * cs - beta)
    else:
        b = (a * ((a + 1) + (a - 1) * cs + beta),
             -2 * a * ((a - 1) + (a + 1) * cs),
             a * ((a + 1) + (a - 1) * cs - beta))
        a_coef = ((a + 1) - (a - 1) * cs + beta,
                  2 * ((a - 1) - (a + 1) * cs),
                  (a + 1) - (a - 1) * cs - beta)
    a0 = a_coef[0]
    return tuple(x / a0 for x in a_coef), tuple(x / a0 for x in b)


def test_shelf_con_q_iguala_la_referencia_del_fuente_apo():
    # LS/HS desplazan la esquina al centro; LSC/HSC no. Referencia transcrita
    # del fuente (ver _ref_coeficientes_shelf).
    casos = [("LS", 0.6473), ("HS", 0.7), ("LSC", 0.6473), ("HSC", 1.2),
             ("LS", None), ("HS", None), ("LSC", None), ("HSC", None)]
    for tipo, q in casos:
        a_impl, b_impl = _coeficientes_biquad(tipo, 300.0, 5.0, q)
        a_ref, b_ref = _ref_coeficientes_shelf(tipo, 300.0, 5.0, q)
        for i in range(3):
            assert math.isclose(a_impl[i], a_ref[i], rel_tol=1e-12)
            assert math.isclose(b_impl[i], b_ref[i], rel_tol=1e-12)


def test_ls_con_q_no_es_lo_mismo_que_lsc_con_q():
    # El desplazamiento de esquina cambia la respuesta en la banda de
    # transición: LS con Q != LSC con Q (mismo Fc/Gain/Q).
    a_ls, b_ls = _coeficientes_biquad("LS", 300.0, 5.0, 0.6473)
    a_lsc, b_lsc = _coeficientes_biquad("LSC", 300.0, 5.0, 0.6473)
    assert not math.isclose(b_ls[1], b_lsc[1], rel_tol=1e-9)


def test_shelf_sin_q_usa_s_09_y_entra_al_preamp():
    # Sin Q ni pendiente: S = 0.9 (fuente APO) y el filtro entra al preamp
    # (q queda en None, no se inventa 0.707).
    perfil = _perfil(["Filter 1: ON LS Fc 100 Hz Gain 6 dB"])
    assert perfil.filtros[0].q is None
    evaluacion = evaluar_preamp(perfil)
    assert evaluacion.pico_db > 0
    assert evaluacion.propuesta is not None
    combinada = respuesta_combinada_db(perfil.filtros)
    assert max(v + evaluacion.propuesta for v in combinada) <= 0.05


def test_grilla_logaritmica():
    grilla = grilla_frecuencias()
    assert len(grilla) == 4096
    assert grilla[0] == 20.0
    assert math.isclose(grilla[-1], 20000.0)
    assert grilla[1] > grilla[0]


def test_calcular_pico_db_sin_filtros():
    assert calcular_pico_db([]) == 0.0