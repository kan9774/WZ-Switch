"""Pruebas del catalogo (ESPECIFICACION 3.4)."""

import json

from wzswitch.catalogo import (
    cargar_catalogo,
    guardar_catalogo,
    listar_perfiles,
    sincronizar_catalogo,
)
from wzswitch.perfiles import sembrar_incluidos


def _tocar(rutas, nombre, contenido="Filter 1: ON PK Fc 1000 Hz Gain 3 dB Q 1.41\n"):
    rutas.perfiles_dir.mkdir(parents=True, exist_ok=True)
    (rutas.perfiles_dir / nombre).write_text(contenido, encoding="utf-8")


def test_sincroniza_archivos_desconocidos_como_importados(rutas_tmp):
    _tocar(rutas_tmp, "Mi AutoEq.txt")
    catalogo = sincronizar_catalogo(rutas_tmp)
    entrada = catalogo["perfiles"]["Mi AutoEq.txt"]
    assert entrada["origen"] == "importado"
    assert entrada["nombre"] == "Mi AutoEq"
    assert entrada["categoria"] == "Importado"
    assert entrada["modelo"] is None
    assert entrada["importado_en"] is None


def test_incluidos_conocidos_entran_como_incluidos(rutas_tmp):
    sembrar_incluidos(rutas_tmp)
    catalogo = sincronizar_catalogo(rutas_tmp)
    entrada = catalogo["perfiles"]["Juego.txt"]
    assert entrada["origen"] == "incluido"
    assert entrada["nombre"] == "Juego"
    assert entrada["categoria"] == "Juego"


def test_quita_entradas_sin_archivo(rutas_tmp):
    _tocar(rutas_tmp, "Viejo.txt")
    sincronizar_catalogo(rutas_tmp)
    assert "Viejo.txt" in cargar_catalogo(rutas_tmp)["perfiles"]
    (rutas_tmp.perfiles_dir / "Viejo.txt").unlink()
    catalogo = sincronizar_catalogo(rutas_tmp)
    assert "Viejo.txt" not in catalogo["perfiles"]


def test_reconstruye_si_el_json_esta_corrupto(rutas_tmp):
    rutas_tmp.data_dir.mkdir(parents=True, exist_ok=True)
    rutas_tmp.catalogo_path.write_text("{json roto", encoding="utf-8")
    _tocar(rutas_tmp, "Nuevo.txt")
    catalogo = sincronizar_catalogo(rutas_tmp)
    assert catalogo["version"] == 1
    assert "Nuevo.txt" in catalogo["perfiles"]
    # El archivo corrupto quedo renombrado.
    assert (rutas_tmp.data_dir / "catalogo.json.roto").exists()


def test_orden_de_la_lista(rutas_tmp):
    sembrar_incluidos(rutas_tmp)
    catalogo = cargar_catalogo(rutas_tmp)
    # Fechas de importacion para fijar el orden de los importados.
    catalogo["perfiles"]["B tarde.txt"] = {
        "nombre": "B tarde", "categoria": "Importado", "origen": "importado",
        "modelo": None, "importado_en": "2026-01-02T10:00:00",
    }
    catalogo["perfiles"]["A antes.txt"] = {
        "nombre": "A antes", "categoria": "Importado", "origen": "importado",
        "modelo": None, "importado_en": "2026-01-01T10:00:00",
    }
    guardar_catalogo(rutas_tmp, catalogo)
    _tocar(rutas_tmp, "B tarde.txt")
    _tocar(rutas_tmp, "A antes.txt")

    lista = listar_perfiles(rutas_tmp)
    nombres = [p["archivo"] for p in lista]
    incluidos = [n for n in nombres if n.endswith(".txt") and n in
                 ("Juego.txt", "Musica.txt", "Musica - Mas graves.txt",
                  "Musica - Voz y acustico.txt", "Musica - Electronica.txt", "Plano.txt")]
    assert nombres[:6] == incluidos
    assert nombres[6:] == ["A antes.txt", "B tarde.txt"]


def test_no_se_listan_subcarpetas(rutas_tmp):
    _tocar(rutas_tmp, "Raiz.txt")
    sub = rutas_tmp.perfiles_dir / "subcarpeta"
    sub.mkdir()
    (sub / "Dentro.txt").write_text("x", encoding="utf-8")
    lista = listar_perfiles(rutas_tmp)
    nombres = [p["archivo"] for p in lista]
    assert "Raiz.txt" in nombres
    assert "Dentro.txt" not in nombres


def test_descripcion_segun_origen_y_modelo(rutas_tmp):
    sembrar_incluidos(rutas_tmp)
    _tocar(rutas_tmp, "Con modelo.txt")
    _tocar(rutas_tmp, "Sin modelo.txt")
    sincronizar_catalogo(rutas_tmp)
    catalogo = cargar_catalogo(rutas_tmp)
    catalogo["perfiles"]["Con modelo.txt"]["modelo"] = "Sennheiser HD 600"
    guardar_catalogo(rutas_tmp, catalogo)
    lista = {p["archivo"]: p for p in listar_perfiles(rutas_tmp)}
    assert lista["Juego.txt"]["descripcion"] == "Genérico · sin corrección por modelo"
    assert lista["Con modelo.txt"]["descripcion"] == "Para: Sennheiser HD 600"
    assert lista["Sin modelo.txt"]["descripcion"] == "Perfil importado"


def test_perfil_invalido_en_disco_se_lista_igual(rutas_tmp):
    _tocar(rutas_tmp, "Roto.txt", contenido="esto no es un perfil\n")
    lista = listar_perfiles(rutas_tmp)
    assert any(p["archivo"] == "Roto.txt" for p in lista)