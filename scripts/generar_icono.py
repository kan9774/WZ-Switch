"""Genera `recursos/wzswitch.ico` si falta (PySide6 + biblioteca estándar).

El icono final del proyecto ya existe: este script es idempotente y no lo
sobrescribe salvo que se pase `--forzar`. Dibuja un icono de 256x256 con fondo
redondeado oscuro y barras de ecualizador en el acento de la app, y lo guarda
como ICO con un PNG embebido (compatible con Windows Vista y posteriores).
"""

import argparse
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen

TAMANO = 256
FONDO = "#1b1b20"
BORDE = "#2b2b33"
ACENTO = "#ff5a36"
ACENTO_CLARO = "#ff7048"

# Alturas relativas de las barras (centro y proporción vertical).
BARRAS = (0.36, 0.56, 0.78, 0.50, 0.66)


def _png_del_icono(tamano: int = TAMANO) -> bytes:
    imagen = QImage(tamano, tamano, QImage.Format.Format_ARGB32)
    imagen.fill(Qt.GlobalColor.transparent)
    pintor = QPainter(imagen)
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    margen = max(4, round(tamano * 0.045))
    radio = round(tamano * 0.20)
    fondo = QPainterPath()
    fondo.addRoundedRect(
        float(margen),
        float(margen),
        float(tamano - 2 * margen),
        float(tamano - 2 * margen),
        float(radio),
        float(radio),
    )
    pintor.fillPath(fondo, QColor(FONDO))
    pintor.setPen(QPen(QColor(BORDE), max(2, round(tamano * 0.016))))
    pintor.drawPath(fondo)

    cantidad = len(BARRAS)
    ancho_barra = tamano * 0.085
    separacion = tamano * 0.055
    total = cantidad * ancho_barra + (cantidad - 1) * separacion
    inicio_x = (tamano - total) / 2
    centro_y = tamano / 2
    pintor.setPen(Qt.PenStyle.NoPen)
    for indice, proporcion in enumerate(BARRAS):
        x = inicio_x + indice * (ancho_barra + separacion)
        alto = tamano * 0.56 * proporcion
        y = centro_y - alto / 2
        color = QColor(ACENTO if indice != 2 else ACENTO_CLARO)
        pintor.setBrush(color)
        pintor.drawRoundedRect(
            x, y, ancho_barra, alto, ancho_barra * 0.35, ancho_barra * 0.35
        )
    pintor.end()

    datos = QByteArray()
    buffer = QBuffer(datos)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    imagen.save(buffer, "PNG")
    buffer.close()
    return bytes(datos)


def generar_ico(ruta, forzar: bool = False) -> bool:
    """Crea el `.ico` si no existe (o si `forzar`). Devuelve True si escribió."""
    ruta = Path(ruta)
    if ruta.exists() and not forzar:
        print(f"El icono ya existe: {ruta} (no se modifica sin --forzar).")
        return False
    png = _png_del_icono()
    cabecera = struct.pack("<HHH", 0, 1, 1)  # ICONDIR: reservado, tipo ICO, 1 imagen
    entrada = struct.pack(
        "<BBBBHHII",
        0,  # ancho 256
        0,  # alto 256
        0,  # sin paleta
        0,  # reservado
        1,  # planos
        32,  # bits por píxel
        len(png),
        6 + 16,  # desplazamiento de los datos PNG
    )
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(cabecera + entrada + png)
    print(f"Icono generado: {ruta}")
    return True


def main(argv=None) -> int:
    raiz = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Genera recursos/wzswitch.ico.")
    parser.add_argument(
        "--forzar",
        action="store_true",
        help="Sobrescribe el icono aunque ya exista.",
    )
    parser.add_argument(
        "--salida",
        default=str(raiz / "recursos" / "wzswitch.ico"),
        help="Ruta de salida del .ico.",
    )
    args = parser.parse_args(argv)
    generar_ico(args.salida, forzar=args.forzar)
    return 0


if __name__ == "__main__":
    sys.exit(main())
