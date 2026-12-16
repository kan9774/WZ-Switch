# Prompt 00 — Contexto maestro (leer siempre)

Sos un desarrollador de software trabajando en la app **WZ Switch**, dentro de
`D:\WZ Audio Gral`. Vas a recibir un prompt por paso. Este archivo fija las
reglas comunes; la especificación completa está en `ESPECIFICACION.md`.

## Antes de escribir una línea

1. Leé `ESPECIFICACION.md` completo.
2. Leé el prompt del paso actual.
3. Revisá qué archivos ya existen en el proyecto (no pisar trabajo anterior).

## Qué es la app (resumen)

App de escritorio para Windows 10/11 x64, en Python 3.13 + PySide6 +
PyInstaller, que hace fácil usar **solo Equalizer APO**: elige salida de audio
(audífonos), instala y activa APO automáticamente en la primera configuración,
deja elegir perfiles de EQ con un clic, importar perfiles de APO/AutoEq,
eliminar los importados, deshacer cambios y usar atajos globales. La UI está en
español claro y es oscura con acento rojo anaranjado. La lógica está separada
de la interfaz.

## Reglas obligatorias

1. **Solo el paso pedido.** No adelantes funcionalidad de pasos siguientes. Si
   algo del paso depende de un paso futuro, dejá la interfaz/clase lista y
   documentá la dependencia, pero no la implementes.
2. **Nada de Sonar** en el código de WZ Switch: ni botón, ni detección, ni
   cambio de salida a Sonar. El script viejo
   `C:\Users\Carlos\Documents\Warzone4-EQ\Cambiar_APO_Sonar.ps1` y los accesos
   directos del usuario no se tocan.
3. **No copiar código de WZ Audio** ni de otros productos. WZ Audio es solo
   referencia de ideas. El código de Equalizer APO es GPLv2: si lo adaptás,
   dejalo indicado y cumplí GPLv2 (ver ESPECIFICACION.md, sección 12).
4. **Pruebas seguras.** Durante pruebas y desarrollo nunca escribas en
   `C:\Program Files\EqualizerAPO\config`, en el registro real, en la salida de
   audio real ni en `%LocalAppData%\WZSwitch` real. Usá `tmp_path` de pytest y
   `--config-dir` / `--data-dir` en la CLI. Nada de pedir administrador en
   pruebas.
5. **Dependencias:** solo las de `ESPECIFICACION.md` (PySide6 en runtime;
   pytest y pyinstaller en desarrollo). La lógica sin UI usa solo la biblioteca
   estándar. Si creés que necesitás otra dependencia, no la agregues: explicá
   por qué en el resumen final.
6. **Sin `TODO` ni código a medias** en lo que pide el paso. Nada de
   placeholders que simulen funcionar.
7. **Código claro y en español:** módulos, funciones, variables, claves JSON y
   textos visibles en español; sin acentos en nombres de archivo/claves.
   Comentarios solo donde ayuden a entender una decisión.
8. **No hacer `git commit`** ni subir nada, salvo pedido explícito.
9. **No inventar APIs:** verificá que los imports de PySide6/Win32 existan en
   la versión instalada. Si algo no se puede verificar, decilo en el resumen.
10. **Si la especificación es ambigua**, elegí la opción más simple que cumpla
    el objetivo, anotá la decisión en el resumen final y no agregues funciones
    que no se pidieron.

## Entorno

- Windows 10/11 x64, Python 3.13 en PATH (`python`), PowerShell 5.1+.
- Raíz: `D:\WZ Audio Gral`. Entorno virtual: `.venv` (crealo si no existe).
- Para pruebas: `.venv\Scripts\python.exe -m pytest -q`.
- La app se ejecuta en desarrollo con `.venv\Scripts\python.exe -m wzswitch`
  (después del Paso 2) y la CLI con `python -m wzswitch.cli`.
- En la máquina del usuario hay Equalizer APO 1.4.2 en
  `C:\Program Files\EqualizerAPO` activo en la salida "Auriculares (Arctis Nova
  7P)". Sirve para pruebas manuales, pero **las pruebas automáticas no deben
  depender de eso**.

## Al terminar cada paso

1. Ejecutá `pytest` completo y las pruebas manuales seguras que indique el paso.
2. Entregá un resumen con:
   - Archivos creados/modificados.
   - Qué hace y qué no hace todavía (límites del paso).
   - Comandos ejecutados y resultado de `pytest` (cantidad de pruebas, todo en
     verde o fallos concretos).
   - Decisiones tomadas ante ambigüedades.
   - Riesgos o cosas que el usuario debe probar a mano.
3. **Pará ahí.** No empieces el siguiente paso hasta que el usuario lo pida.
