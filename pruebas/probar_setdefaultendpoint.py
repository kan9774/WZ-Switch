"""Prueba manual del slot 13 de `IPolicyConfig::SetDefaultEndpoint`.

NO la recolecta pytest (no empieza con `test_`): se ejecuta a mano cuando el
usuario quiera verificar el helper COM en vivo.

Qué hace: re-afirma la salida YA predeterminada como predeterminada (roles
0 = eConsole y 1 = eMultimedia), así que NO cambia la salida real del
sistema. Imprime el HRESULT del helper (0/0 = OK, `HR XXXXXXXX/YY` = error
COM, `QI_FAIL`/`EX ...` = fallo de interfaz) y vuelve a leer la salida
predeterminada para confirmar que no cambió.

Uso (desde la raíz del repo):

    .venv\\Scripts\\python.exe pruebas\\probar_setdefaultendpoint.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from wzswitch import dispositivos  # noqa: E402


def main() -> int:
    salidas = dispositivos.listar_salidas(None)
    if not salidas:
        print("No se encontraron salidas de audio activas.")
        return 1
    predeterminadas = [s for s in salidas if s.es_predeterminada]
    if not predeterminadas:
        print("No se pudo resolver la salida predeterminada por COM.")
        return 1
    objetivo = predeterminadas[0]
    print(f"Predeterminada actual: {objetivo.nombre} ({objetivo.guid})")

    resultado = dispositivos.aplicar_salida(objetivo.guid)
    print(f"aplicar_salida -> ok={resultado.ok} codigo={resultado.codigo}")
    print(f"mensaje: {resultado.mensaje}")
    if resultado.datos:
        print(f"datos: {resultado.datos}")

    salidas2 = dispositivos.listar_salidas(None)
    nuevas = [s for s in salidas2 if s.es_predeterminada]
    if nuevas and nuevas[0].guid.lower() == objetivo.guid.lower():
        print("Confirmado: la salida predeterminada sigue siendo la misma "
              "(no cambió la salida real).")
        return 0
    print("ATENCION: la salida predeterminada cambio; verificar en Windows.")
    return 2


if __name__ == "__main__":
    sys.exit(main())
