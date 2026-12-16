# Cómo usar los prompts (modelo local)

El proyecto está en `D:\WZ Audio Gral`. Los prompts están pensados para un
modelo local que trabaja **dentro de esa carpeta** y puede leer y escribir
archivos. Si tu modelo es solo de chat (no lee archivos), pegale primero el
contenido completo de `ESPECIFICACION.md` y después el prompt del paso.

## Orden

| # | Prompt | Qué entrega | Se prueba |
|---|---|---|---|
| 0 | `PROMPTS\00-contexto-maestro.md` | Reglas para todas las sesiones (se pega/lee siempre) | — |
| 1 | `PROMPTS\01-paso-1-logica-cli.md` | Lógica pura + línea de comandos + pruebas de parser y preamp | `pytest` y comandos CLI con carpetas temporales |
| 2 | `PROMPTS\02-paso-2-ventana.md` | Ventana PySide6, tema oscuro, tarjetas, atajos globales | Abrir la ventana en tu PC (sin instalar todavía) |
| 3 | `PROMPTS\03-paso-3-importar-eliminar-deshacer.md` | Importar (con propuesta de preamp), Editar, Eliminar importados, Deshacer, avisos | Probar con perfiles de ejemplo en una copia o en tu APO |
| 4 | `PROMPTS\04-paso-4-instalacion-automatica.md` | Asistente real: instala APO en silencio, activa EQ en la salida, permisos, un solo UAC | En tu PC y, si se puede, una VM limpia |
| 5 | `PROMPTS\05-paso-5-exe-readme.md` | `WZSwitch.exe` con PyInstaller + `README.md` | Ejecutar el `.exe` en otra PC/VM |
| 6 | `PROMPTS\06-revision-final.md` | Revisión contra la especificación y corrección de lo que falte | `pytest` final y prueba completa |

**Parar después de cada paso.** No pasar al siguiente hasta que el usuario lo
diga. El Paso 4 se separó del 5 porque la instalación automática es una
función grande y con riesgo (registro de Windows); conviene probarla sola antes
de empaquetar.

## Cómo lanzar cada paso

Opción A (recomendada, modelo con acceso a archivos): abrí el modelo en
`D:\WZ Audio Gral` y pegá:

```
Leé PROMPTS\00-contexto-maestro.md, ESPECIFICACION.md y PROMPTS\01-paso-1-logica-cli.md.
Ejecutá solamente el Paso 1. Al terminar, resumí y esperá.
```

y cambiá el número de paso en cada ocasión.

Opción B (modelo solo chat): pegá `ESPECIFICACION.md` completo + el prompt del
paso (el `00-contexto-maestro.md` ya está resumido dentro de cada prompt de
paso, pero si podés pegalo también). Pedile que entregue los archivos
completos, no fragmentos.

## Reglas para el modelo (ya están en los prompts)

- No toca el `C:\Program Files\EqualizerAPO\config` real ni el registro real
  durante las pruebas: todo se prueba con `--config-dir` y `--data-dir`
  temporales.
- No copia código de WZ Audio. No agrega Sonar. No agrega dependencias sin
  justificar.
- No hace `git commit` salvo que se le pida.
- Al terminar cada paso: lista de archivos, comandos ejecutados, resultado de
  `pytest`, riesgos y **se detiene**.

## Cosas que necesitan tus manos

- **Paso 4**: cuando el prompt lo pida, el instalador oficial
  `EqualizerAPO64-1.4.2.exe` se descarga de la página oficial de Equalizer APO
  (SourceForge, sección Files / 1.4) y se coloca en
  `D:\WZ Audio Gral\vendor\`. No lo bajes de sitios de terceros.
- **Paso 4**: probar la activación en tus Arctis Nova 7P. Tu PC ya tiene APO
  1.4.2 activo en esa salida, así que la app debería detectarlo y solo pedir
  permisos; para probar la instalación desde cero hace falta una máquina
  virtual limpia o desinstalar/reinstalar con cuidado.
- **Paso 5**: probar el `.exe` y el aviso de SmartScreen.

## Si un paso falla

Pasale al modelo el mensaje de error completo, el comando que lo produjo y la
salida de `python -m pytest -q`. No le pidas "que arregle todo": pedile que
corrija solo ese fallo y que vuelva a ejecutar las pruebas.
