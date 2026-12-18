"""Punto de entrada de WZ Switch: `python -m wzswitch [--demo]`.

Abre la ventana principal. La línea de comandos vive en `python -m wzswitch.cli`
(ESPECIFICACION 9). El modo interno `--configurar` corre el helper elevado
(ESPECIFICACION 7.3) y no importa PySide6 (S13).
"""

import argparse
import sys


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
    parser.add_argument(
        "--configurar",
        action="store_true",
        help=(
            "Modo interno del helper elevado: instala Equalizer APO en "
            "silencio y concede permisos de escritura. No abre la ventana."
        ),
    )
    parser.add_argument(
        "--usuario",
        default=None,
        help="Usuario Windows al que conceder permisos (con --configurar).",
    )
    return parser


def main(argv=None) -> int:
    parser = _construir_parser()
    args = parser.parse_args(argv)
    if args.configurar:
        if not args.usuario or not args.data_dir:
            parser.error("--configurar requiere --usuario <USUARIO> y --data-dir <ruta>")
        from . import instalacion

        return instalacion.ejecutar_modo_helper(args.usuario, args.data_dir)
    from .ui.app import lanzar

    return lanzar(
        demo=args.demo, config_dir=args.config_dir, data_dir=args.data_dir
    )


if __name__ == "__main__":
    sys.exit(main())