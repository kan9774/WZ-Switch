"""Interfaz de línea de comandos de WZ Switch (S10).

Solo biblioteca estándar y la lógica de `wzswitch`; nunca importa PySide6.

Comandos: `estado`, `volumen`, `perfiles listar|aplicar|importar|eliminar`,
`deshacer`, `salidas listar|usar`, `configurar`, `desinstalar`. Flags globales
`--config-dir`, `--data-dir`, `--json`, `--debug` (van antes del comando).

Códigos de salida: ok→0, error→1, requiere_confirmacion→2, no_encontrado→3,
validacion→4.
"""

import argparse
import json
import sys
from dataclasses import asdict

from . import instalacion
from . import servicio
from .rutas import resolver_rutas

_CODIGOS_SALIDA = {
    "ok": 0,
    "error": 1,
    "requiere_confirmacion": 2,
    "no_encontrado": 3,
    "validacion": 4,
}

_MODOS_PREAMP = ("preguntar", "aceptar", "mantener")


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wzswitch",
        description="WZ Switch — gestor de perfiles de Equalizer APO.",
    )
    parser.add_argument("--config-dir", help="Carpeta de configuración de Equalizer APO.")
    parser.add_argument("--data-dir", help="Carpeta de datos de WZ Switch.")
    parser.add_argument("--json", action="store_true", help="Imprime un único objeto JSON.")
    parser.add_argument("--debug", action="store_true", help="Muestra el rastro del error.")
    sub = parser.add_subparsers(dest="comando", required=True)

    p_estado = sub.add_parser("estado", help="Muestra el estado actual.")
    p_estado.add_argument(
        "--verificar",
        action="store_true",
        help="Diagnóstico chequeo por chequeo (M6), en solo lectura.",
    )

    p_volumen = sub.add_parser(
        "volumen", help="Fija el volumen extra global (0 a +6 dB, pasos de 0,5)."
    )
    p_volumen.add_argument("db", help="Volumen extra en dB (por ejemplo, 2.5).")
    p_volumen.add_argument(
        "--forzar", action="store_true", help="Continúa aunque config.txt haya cambiado."
    )

    p_deshacer = sub.add_parser("deshacer", help="Deshace el último cambio de config.txt.")
    p_deshacer.add_argument(
        "--forzar", action="store_true", help="Continúa aunque config.txt haya cambiado por fuera."
    )

    p_perfiles = sub.add_parser("perfiles", help="Lista, aplica, importa o elimina perfiles.")
    sub_perfiles = p_perfiles.add_subparsers(dest="subcomando", required=True)
    sub_perfiles.add_parser("listar", help="Lista los perfiles disponibles.")

    p_aplicar = sub_perfiles.add_parser("aplicar", help="Aplica un perfil.")
    p_aplicar.add_argument("archivo", help="Nombre del perfil (por ejemplo, Juego.txt).")
    p_aplicar.add_argument("--forzar", action="store_true", help="Continúa aunque config.txt haya cambiado.")

    p_importar = sub_perfiles.add_parser("importar", help="Importa un perfil desde un archivo.")
    p_importar.add_argument("origen", help="Ruta del archivo de perfil a importar.")
    p_importar.add_argument("--nombre", help="Nombre para el perfil importado.")
    p_importar.add_argument("--modelo", help="Modelo de auriculares para el que sirve.")
    p_importar.add_argument(
        "--preamp", choices=_MODOS_PREAMP, default="preguntar", help="Cómo manejar el preamp."
    )
    p_importar.add_argument("--aplicar", action="store_true", help="Aplica el perfil tras importarlo.")
    p_importar.add_argument("--forzar", action="store_true", help="Continúa aunque config.txt haya cambiado.")

    p_eliminar = sub_perfiles.add_parser("eliminar", help="Elimina un perfil importado.")
    p_eliminar.add_argument("archivo", help="Nombre del perfil a eliminar.")
    p_eliminar.add_argument("--forzar", action="store_true", help="Continúa aunque config.txt haya cambiado.")

    p_salidas = sub.add_parser("salidas", help="Lista o elige la salida de audio.")
    sub_salidas = p_salidas.add_subparsers(dest="subcomando", required=True)
    sub_salidas.add_parser("listar", help="Lista las salidas de audio activas.")
    p_usar = sub_salidas.add_parser("usar", help="Cambia la salida de audio predeterminada.")
    p_usar.add_argument("guid", help="GUID de la salida a usar.")

    sub.add_parser(
        "configurar",
        help=(
            "Configura el equipo (Paso 4): instala Equalizer APO en silencio, "
            "concede permisos de escritura y abre el selector oficial. No "
            "escribe FxProperties."
        ),
    )

    p_desinstalar = sub.add_parser(
        "desinstalar",
        help=(
            "Desinstalación segura (M7): restaura config.txt, ejecuta el "
            "desinstalador oficial de Equalizer APO y verifica que no queden "
            "restos. Conserva los datos de WZ Switch salvo --borrar-datos."
        ),
    )
    p_desinstalar.add_argument(
        "--borrar-datos",
        action="store_true",
        help="Borra también la carpeta de datos de WZ Switch (por defecto se conserva).",
    )

    return parser


def _imprimir_json(args, mensaje: str, datos) -> None:
    print(
        json.dumps(
            {"ok": True, "codigo": "ok", "mensaje": mensaje, "datos": datos},
            ensure_ascii=False,
        )
    )


def _imprimir_resultado(args, resultado) -> int:
    if args.json:
        print(
            json.dumps(
                {
                    "ok": resultado.ok,
                    "codigo": resultado.codigo,
                    "mensaje": resultado.mensaje,
                    "datos": resultado.datos,
                },
                ensure_ascii=False,
            )
        )
    else:
        print(resultado.mensaje)
        datos = resultado.datos or {}
        if resultado.codigo == "requiere_confirmacion" and datos.get("motivo") == "preamp":
            propuesta = datos.get("propuesta")
            if propuesta is not None:
                print(f"Preamp sugerido: {propuesta} dB")
            print(
                "Volvé a ejecutar con --preamp aceptar para aplicarlo "
                "o --preamp mantener para conservar el actual."
            )
        elif resultado.codigo == "requiere_confirmacion" and datos.get("motivo") == "salida_invalida":
            print(
                "La salida guardada ya no está conectada. Re-apuntala desde la "
                "app o aplicá global, y reintentá."
            )
    return _CODIGOS_SALIDA.get(resultado.codigo, 1)


def _imprimir_estado(args, estado: dict) -> int:
    if args.json:
        _imprimir_json(args, "Estado actual.", estado)
        return 0
    encendido = "sí" if estado.get("eq_encendido") else "no"
    activo = estado.get("perfil_activo") or "ninguno"
    ultimo = estado.get("ultimo_perfil") or "ninguno"
    salida = estado.get("salida") or "sin cambiar"
    volumen = estado.get("volumen_extra_db") or 0
    print(f"EQ encendido: {encendido}")
    print(f"Perfil activo: {activo}")
    print(f"Último perfil: {ultimo}")
    print(f"Volumen extra: +{float(volumen):.1f} dB")
    print(f"Salida: {salida}")
    return 0


def _ejecutar_perfiles(args, rutas) -> int:
    sub = args.subcomando
    if sub == "listar":
        perfiles = servicio.listar_perfiles(rutas)
        if args.json:
            _imprimir_json(args, f"{len(perfiles)} perfiles.", perfiles)
            return 0
        if not perfiles:
            print("No hay perfiles.")
            return 0
        print("Perfiles:")
        for perfil in perfiles:
            marcas = []
            if perfil["activo"]:
                marcas.append("activo")
            if perfil["es_ultimo"]:
                marcas.append("último")
            sufijo = f"  ({', '.join(marcas)})" if marcas else ""
            print(f"  {perfil['archivo']}{sufijo}")
        return 0

    if sub == "aplicar":
        return _imprimir_resultado(args, servicio.aplicar_perfil(rutas, args.archivo, forzar=args.forzar))

    if sub == "importar":
        resultado = servicio.importar_perfil(
            rutas,
            args.origen,
            nombre=args.nombre,
            modelo=args.modelo,
            preamp=args.preamp,
            aplicar=args.aplicar,
            forzar=args.forzar,
        )
        return _imprimir_resultado(args, resultado)

    if sub == "eliminar":
        return _imprimir_resultado(args, servicio.eliminar_perfil(rutas, args.archivo, forzar=args.forzar))

    return 1


def _ejecutar_salidas(args, rutas) -> int:
    sub = args.subcomando
    if sub == "listar":
        salidas = servicio.listar_salidas(rutas)
        if args.json:
            _imprimir_json(args, f"{len(salidas)} salidas.", [asdict(s) for s in salidas])
            return 0
        if not salidas:
            print("No se encontraron salidas de audio activas.")
            return 0
        print("Salidas de audio:")
        for salida in salidas:
            marcas = []
            if salida.es_predeterminada:
                marcas.append("Predeterminada")
            if salida.tiene_apo:
                marcas.append("APO")
            sufijo = f"  ({', '.join(marcas)})" if marcas else ""
            print(f"  {salida.guid}  {salida.nombre}{sufijo}")
        return 0

    if sub == "usar":
        return _imprimir_resultado(args, servicio.elegir_salida(rutas, args.guid))

    return 1


def _ejecutar_configurar(args, rutas) -> int:
    """Paso 4 (ESPECIFICACION 7.3/9): configuración en proceso normal.

    Si falta APO, el helper elevado corre con un solo UAC; al terminar se abre
    el selector oficial con cwd = carpeta de instalación para que el usuario
    marque su salida. La app nunca escribe `FxProperties`.
    """
    resultado = servicio.configurar_equipo(rutas)
    datos = resultado.datos or {}
    if resultado.ok and datos.get("requiere_selector"):
        abierto = instalacion.abrir_selector_official(datos.get("install_dir"))
        datos["selector_abierto"] = abierto
        if not abierto:
            resultado.mensaje += (
                " No se pudo abrir el selector; abrí el selector de dispositivos "
                "de Equalizer APO y marcá tu salida."
            )
    return _imprimir_resultado(args, resultado)


def _ejecutar_volumen(args, rutas) -> int:
    """M9: `volumen <dB>`; texto inválido o fuera de rango sale con código 4."""
    try:
        valor = float(args.db)
    except (TypeError, ValueError):
        from .modelos import resultado_error

        return _imprimir_resultado(
            args,
            resultado_error(
                "El volumen extra debe ser un número entre 0 y +6 dB "
                "(por ejemplo, 2.5).",
                "validacion",
            ),
        )
    return _imprimir_resultado(
        args, servicio.volumen(rutas, valor, forzar=args.forzar)
    )


def _ejecutar_verificar(args, rutas) -> int:
    """M6: `estado --verificar`; informa chequeo por chequeo y sale 1 si hay problemas."""
    diagnostico = servicio.diagnostico(rutas)
    if args.json:
        print(
            json.dumps(
                {
                    "ok": diagnostico["ok"],
                    "codigo": "ok" if diagnostico["ok"] else "error",
                    "mensaje": "Verificación de la instalación.",
                    "datos": diagnostico,
                },
                ensure_ascii=False,
            )
        )
    else:
        print("Verificación de la instalación:")
        marcas = {"ok": "OK", "aviso": "AVISO", "error": "ERROR"}
        for chequeo in diagnostico["chequeos"]:
            marca = marcas.get(chequeo["estado"], chequeo["estado"])
            print(f"  [{marca}] {chequeo['titulo']}: {chequeo['detalle']}")
        if diagnostico["ok"]:
            print(
                f"Resultado: sin problemas"
                + (
                    f", {diagnostico['avisos']} aviso(s)."
                    if diagnostico["avisos"]
                    else "."
                )
            )
        else:
            print(
                f"Resultado: {diagnostico['problemas']} problema(s), "
                f"{diagnostico['avisos']} aviso(s)."
            )
    return 0 if diagnostico["ok"] else 1


def _ejecutar(args) -> int:
    rutas = resolver_rutas(config_dir=args.config_dir, data_dir=args.data_dir)

    if args.comando == "estado":
        if getattr(args, "verificar", False):
            return _ejecutar_verificar(args, rutas)
        return _imprimir_estado(args, servicio.obtener_estado(rutas))
    if args.comando == "volumen":
        return _ejecutar_volumen(args, rutas)
    if args.comando == "deshacer":
        return _imprimir_resultado(args, servicio.deshacer(rutas, forzar=args.forzar))
    if args.comando == "perfiles":
        return _ejecutar_perfiles(args, rutas)
    if args.comando == "salidas":
        return _ejecutar_salidas(args, rutas)
    if args.comando == "configurar":
        return _ejecutar_configurar(args, rutas)
    if args.comando == "desinstalar":
        return _imprimir_resultado(
            args,
            servicio.desinstalar_equipo(rutas, borrar_datos=bool(args.borrar_datos)),
        )
    return 1


def main(argv=None) -> int:
    parser = _construir_parser()
    args = parser.parse_args(argv)
    try:
        return _ejecutar(args)
    except Exception as exc:  # pragma: no cover - ruta de depuración
        if getattr(args, "debug", False):
            raise
        print(f"Error inesperado: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())