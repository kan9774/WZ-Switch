"""Punto de entrada de WZ Switch: `python -m wzswitch [--demo]`.

Abre la ventana principal. La línea de comandos vive en `python -m wzswitch.cli`
(ESPECIFICACION 9). Los modos internos `--configurar` y `--desinstalar` corren
el helper elevado (ESPECIFICACION 7.3 y M7) y no importan PySide6 (S13).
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
    parser.add_argument(
        "--desinstalar",
        action="store_true",
        help=(
            "Desinstalación segura (M7): restaura config.txt, ejecuta el "
            "desinstalador oficial de Equalizer APO y verifica que no queden "
            "restos. Conserva los datos de WZ Switch; pregunta antes de borrarlos."
        ),
    )
    return parser


def _mensaje_windows(texto: str, si_no: bool = False) -> int:
    """Cuadro de mensaje nativo para el modo sin consola (`.exe`)."""
    try:
        import ctypes

        flags = 0x24 if si_no else 0x40  # MB_YESNO|MB_ICONQUESTION / MB_ICONINFORMATION
        return int(ctypes.windll.user32.MessageBoxW(None, texto, "WZ Switch", flags))
    except (AttributeError, OSError):
        print(texto)
        return 7 if si_no else 1


def _desinstalar_como_usuario() -> int:
    """Modo usuario de `--desinstalar` (sin `--data-dir`), para el `.exe`."""
    from wzswitch import servicio
    from wzswitch.rutas import resolver_rutas

    rutas = resolver_rutas(detectar=False)
    resultado = servicio.desinstalar_equipo(rutas, borrar_datos=False)
    if not resultado.ok:
        _mensaje_windows(resultado.mensaje)
        return 1
    texto = (
        resultado.mensaje
        + "\n\n¿Borrar también la carpeta de datos y respaldos de WZ Switch?\n"
        + str(rutas.data_dir)
        + "\n\nSi elegís No, se conservan."
    )
    if _mensaje_windows(texto, si_no=True) == 6:  # IDYES
        borrado = servicio.borrar_datos_wzswitch(rutas)
        if not borrado.ok:
            _mensaje_windows(borrado.mensaje)
            return 1
        _mensaje_windows("Listo. " + borrado.mensaje)
    return 0


def main(argv=None) -> int:
    parser = _construir_parser()
    args = parser.parse_args(argv)
    if args.configurar:
        if not args.usuario or not args.data_dir:
            parser.error("--configurar requiere --usuario <USUARIO> y --data-dir <ruta>")
        from wzswitch import instalacion

        return instalacion.ejecutar_modo_helper(args.usuario, args.data_dir)
    if args.desinstalar:
        if args.data_dir:
            from wzswitch import instalacion

            return instalacion.ejecutar_modo_desinstalador(args.data_dir)
        return _desinstalar_como_usuario()
    from wzswitch.ui.app import lanzar

    return lanzar(
        demo=args.demo, config_dir=args.config_dir, data_dir=args.data_dir
    )


if __name__ == "__main__":
    sys.exit(main())