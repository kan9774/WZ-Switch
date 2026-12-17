"""Punto de entrada de WZ Switch: `python -m wzswitch [--demo]`.

Abre la ventana principal. La línea de comandos vive en `python -m wzswitch.cli`
(ESPECIFICACION 9).
"""

import argparse
import sys

from .ui.app import lanzar


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m wzswitch",
        description="WZ Switch — tu ecualizador, simple.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help=(
            "Modo demo: usa una carpeta temporal y no cambia la salida "
            "de audio ni toca la configuración real de Equalizer APO."
        ),
    )
    parser.add_argument(
        "--config-dir",
        default=None,
        help="Directorio de configuración de Equalizer APO (para pruebas).",
    )
    parser.add_argument(
        "--data-dir",
        default=None,
        help="Directorio de datos de WZ Switch (para pruebas).",
    )
    return parser


def main(argv=None) -> int:
    args = _construir_parser().parse_args(argv)
    return lanzar(
        demo=args.demo, config_dir=args.config_dir, data_dir=args.data_dir
    )


if __name__ == "__main__":
    sys.exit(main())