# WZ Switch — Especificación v2.1 (solo Equalizer APO)

> Fuente de verdad del proyecto. Si un prompt de `PROMPTS\` contradice este archivo, gana este archivo.
> Fecha: 16 dic 2026. Raíz del proyecto: `D:\WZ Audio Gral`.
>
> Nota (17 dic 2026): la sección 14 define **T11 (overlay manual de selección de
> perfil)**, fase futura pedida por el usuario. No se implementa hasta después de
> T8 y con pedido explícito; no cambia el alcance de T5–T8.
>
> Nota (17 dic 2026): la sección 15 define **M9 (volumen extra, 0 a +6 dB)** y
> ajusta 5.1–5.4, 8.2 y 9. Se planifica en el mismo bloque de trabajo que M1
> (después de T6), porque ambas cambian la generación de `config.txt`; no cambia
> el orden del resto.
>
> Nota (17 dic 2026): la sección 16 define **M10 (bandeja del sistema)** y quita
> las prohibiciones de bandeja de 0.11, 8.1 y 14. Se planifica después de M6 y
> antes de T7; T11 (overlay) sigue igual.

## 0. Resumen y decisiones cerradas

**WZ Switch** es una app de escritorio para Windows 10/11 x64 que hace fácil usar
**Equalizer APO**: muestra las salidas de audio reales, instala Equalizer APO en
la primera configuración y abre el selector oficial para que el usuario marque
la salida, permite elegir perfiles de EQ con un clic, importar
perfiles de APO/AutoEq, eliminar los importados y deshacer cambios.

Decisiones cerradas:

1. **Solo Equalizer APO.** No existe modo Sonar, ni botón Sonar, ni detección de
   Sonar, ni cambio de salida a Sonar. El script viejo
   `Documents\Warzone4-EQ\Cambiar_APO_Sonar.ps1` y los accesos directos del
   escritorio del usuario **no se tocan** ni se mencionan en el código.
2. **No copiar código de WZ Audio.** WZ Audio es solo referencia visual/funcional.
3. **La app instala Equalizer APO automáticamente.** No manda al usuario a
   "siguiente, siguiente": incluye el instalador oficial de Equalizer APO 1.4.2
   x64 y lo ejecuta en silencio (`/S`). La activación en la salida la hace el
   **usuario** en el Device Selector oficial, que la app abre desde su carpeta
   de instalación indicando qué salida marcar (7.3). La app **nunca** escribe
   `FxProperties` ni `Child APOs`, no adapta código del Device Selector y no
   reinicia `audiosrv`. Un solo UAC en la configuración inicial.
4. **Perfiles acumulativos.** Importar nunca borra ni pisa perfiles existentes ni
   los incluidos. se puede elegir cualquiera con un clic.
5. **Los perfiles importados se pueden eliminar.** Los incluidos no se eliminan
   (solo se pueden editar o restaurar si faltan).
6. **Preamp automático** calculado por la respuesta combinada de todos los
   filtros (no sumando ganancias).
7. **Un solo lugar para perfiles:** `<config de APO>\wzswitch\*.txt`.
8. **Respaldos y Deshacer** antes de cada cambio de `config.txt`; aviso si otro
   programa modificó `config.txt`.
9. **Interfaz en español claro**, una sola ventana principal, tema oscuro, acento
   rojo anaranjado, sin jerga de audio. La única ventana adicional permitida es el
   overlay opcional de T11 (sección 14), cuando el usuario lo activa.
10. **Atajos globales:** `Ctrl+Alt+A` (activar/aplicar EQ), `Ctrl+Alt+B`
    (encender/apagar EQ para comparar), `Ctrl+Alt+N` (siguiente perfil).
11. **Fuera de alcance v1:** Sonar, edición de curvas, audio 3D/espacial,
    micrófono, chat de voz, autoactualización, nube, base de datos de modelos
    de audífonos, firma digital del .exe. La bandeja del sistema la agrega M10
    (sección 16). El overlay opcional de T11 (sección 14) no habilita
    auto-switch.

## 1. Stack y estructura

- **Python 3.11+** (objetivo: el 3.13 de la máquina), 64 bits.
- **PySide6** para la interfaz. **PyInstaller** para el `.exe`.
- **pytest** para pruebas.
- La lógica (`wzswitch`, sin el subpaquete `ui`) usa **solo la biblioteca
  estándar**: `winreg`, `ctypes`, `subprocess`, `json`, `hashlib`, `math`,
  `shutil`, `pathlib`, etc. Prohibido agregar dependencias de audio o de
  Windows (`pywin32`, `keyboard`, `send2trash`, `pycaw`, etc.).
- La UI **nunca** toca el registro ni archivos directamente: todo pasa por
  `servicio.py`.

```
D:\WZ Audio Gral\
  ESPECIFICACION.md
  LEEME-PROMPTS.md
  README.md                     (se crea en el Paso 5)
  requirements.txt              (PySide6)
  requirements-dev.txt          (pytest, pyinstaller)
  wzswitch\
    __init__.py
    __main__.py                 (lanza la UI)
    cli.py                      (entrada de línea de comandos)
    rutas.py                    (rutas de APO, app data, overrides de prueba)
    util.py                     (JSON atómico, sellos de tiempo, SHA-256, nombres seguros)
    modelos.py                  (dataclasses: Perfil, Filtro, Salida, Resultado, etc.)
    estado.py                   (estado.json)
    perfiles.py                 (parser de perfiles, preamp, perfiles incluidos)
    catalogo.py                 (catalogo.json)
    config_apo.py               (config.txt: leer/escribir, respaldos, deshacer, aviso externo)
    importar.py                 (validación e importación no destructiva)
    eliminar.py                 (eliminación de importados a papelera)
    dispositivos.py             (salidas reales de Windows, salida predeterminada)
    registro_apo.py             (detección de APO, solo lectura)
    instalacion.py              (instalador silencioso, permisos, helper elevado, selector, Paso 4)
    servicio.py                 (fachada única de lógica para UI/CLI)
    atajos.py                   (atajos globales, Paso 2)
    ui\
      __init__.py
      app.py
      ventana.py
      asistente.py
      widgets.py
      estilos.qss
      iconos\
  pruebas\
    test_parser.py
    test_preamp.py
    test_perfiles_incluidos.py
    test_catalogo.py
    test_config_apo.py
    test_importar.py
    test_eliminar.py
    test_dispositivos.py
    datos\                      (fixtures .txt de ejemplo, NO los perfiles reales)
  recursos\
    wzswitch.ico                (si no existe, se puede generar uno simple)
  vendor\
    EqualizerAPO-x64-1.4.2.exe  (instalador oficial sin modificar, lo agrega el usuario)
    LICENCIA-EqualizerAPO.txt   (GPLv2)
  scripts\
    compilar.ps1                (PyInstaller, Paso 5)
  PROMPTS\
    00-contexto-maestro.md
    01-paso-1-logica-cli.md
    02-paso-2-ventana.md
    03-paso-3-importar-eliminar-deshacer.md
    04-paso-4-instalacion-automatica.md
    05-paso-5-exe-readme.md
    06-revision-final.md
```

- Nombres de archivos, carpetas y claves JSON **en español**, sin acentos ni
  ñ (para evitar problemas de codificación). Los textos visibles sí llevan
  acentos.
- Comandos de prueba: `python -m pytest` y `python -m wzswitch.cli ...`.

## 2. Rutas y datos

### 2.1 Detección de APO

- Clave `HKLM\SOFTWARE\EqualizerAPO` (vista 64 bits, `KEY_WOW64_64KEY`):
  - `InstallPath` (ej. `C:\Program Files\EqualizerAPO`)
  - `ConfigPath` (ej. `C:\Program Files\EqualizerAPO\config`)
- Se considera instalado solo con la clave **y archivos reales** (M3):
  `DeviceSelector.exe`/`Configurator.exe`/`Editor.exe` o `EqualizerAPO.dll`, y
  `config\config.txt`. Si falta la clave o los archivos, APO no está instalado
  (no adivinar rutas); si la clave quedó huérfana, solo se avisa, nunca se
  borra.
- Versión: en `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\EqualizerAPO`
  valor `DisplayVersion` (o el `DisplayName == "Equalizer APO"`). Se espera
  `1.4.2`. Si hay APO instalado pero no es 1.4.x, la app funciona en modo
  limitado: avisa "WZ Switch está probado con Equalizer APO 1.4.2" y no intenta
  activar/instalar.
- `config_dir` = valor `ConfigPath`; `config.txt` = `config_dir\config.txt`;
  `perfiles_dir` = `config_dir\wzswitch`.
- El respaldo de los APOs originales lo gestiona el propio Equalizer APO
  (instalador/selector oficial) en `HKLM\SOFTWARE\EqualizerAPO\Child APOs`. La
  app **nunca** lo escribe ni lo borra; `registro_apo.py` es solo lectura.

### 2.2 Datos de la app (`%LocalAppData%\WZSwitch`)

| Ruta | Contenido |
|---|---|
| `estado.json` | estado de la app (ver 5.2) |
| `catalogo.json` | metadatos de perfiles (ver 5.1) |
| `backups\config_original.txt` | copia del `config.txt` original, se guarda una vez antes del primer cambio y no se borra nunca |
| `backups\config_AAAAMMDD_HHMMSS_mmm.txt` | copia con fecha antes de cada cambio de `config.txt` (máximo 50; se van descartando las más viejas) |
| `backups\usados\` | respaldos ya consumidos por Deshacer (no se borran) |
| `papelera\` | perfiles importados eliminados (`AAAAMMDD_HHMMSS_mmm_<archivo>`) |
| `registro.log` | log simple de errores (sin datos de audio) |
| `setup_resultado.json` | resultado del helper elevado (Paso 4) |

- Escritura JSON **atómica**: escribir en `.tmp` y `os.replace`.
- Si un JSON está corrupto: renombrar a `.roto` y reconstruir con valores por
  defecto; registrar el problema y avisar en la línea de estado.
- **Overrides para pruebas:** `rutas.py` acepta `--config-dir` y `--data-dir`
  (globales de CLI) y las variables `WZSWITCH_CONFIG_DIR` / `WZSWITCH_DATA_DIR`.
  La UI usa los valores reales; las pruebas siempre usan carpetas temporales.
  **Ninguna prueba puede tocar `C:\Program Files\EqualizerAPO` ni el registro
  real ni la salida de audio real.**

## 3. Perfiles

### 3.1 Formato y parser

- Texto UTF-8 (aceptar BOM `utf-8-sig`). Al leer, si falla UTF-8 usar
  `cp1252`. Comentarios: líneas que empiezan con `#` (ignorar).
- `Preamp:` → `^\s*Preamp\s*:\s*([+-]?\d+(?:\.\d+)?)\s*dB\s*$` (sin distinguir
  mayúsculas). Ej.: `Preamp: -6.2 dB`. El separador decimal es **punto**: una
  línea `Preamp:` con coma decimal (p. ej. `Preamp: -6,2 dB`) se rechaza con un
  mensaje claro que pide usar punto; no se acepta ni se normaliza en silencio.
- `Filter:` → `^\s*Filter\s*(\d+)?\s*:\s*(.*)$` (sin distinguir mayúsculas).
  El cuerpo es: `[ON|OFF] <TIPO> <parámetros>`. Si no dice ON/OFF, es ON.
  - `PK`: requiere `Fc <n> Hz`, `Gain <n> dB`, `Q <n>`.
  - `LS` / `HS`: requieren `Fc`, `Gain`; `Q` opcional. Verificado contra el
    fuente de Equalizer APO (`filters/BiQuadFilterFactory.cpp`,
    `filters/BiQuadFilter.cpp`): con `Q`, la `Fc` es la **frecuencia de
    esquina** y APO la desplaza al centro para calcular (fórmula en 3.2);
    sin `Q` y sin pendiente, APO usa `S = 0.9` (no `Q = 0.707`) y la `Fc`
    directa como frecuencia central.
  - `LSC` / `HSC`: low/high-shelf; en APO mapean a los mismos tipos
    `LOW_SHELF`/`HIGH_SHELF`, pero su `Fc` se usa **directa como frecuencia
    central** (no se desplaza). Sin `Q` usan `S = 0.9`. Entran al cálculo del
    preamp con las fórmulas de 3.2.
  - La variante de APO con pendiente en dB/octava (`LS 6 dB Fc ...`,
    `LSC 10.8 dB Fc ...`) **no** se soporta para el cálculo del preamp: esa
    línea se marca inválida con un motivo claro (aplica a `LS`, `HS`, `LSC` y
    `HSC`).
  - Otros tipos reconocidos de APO (`LP`, `LPQ`, `HP`, `HPQ`, `BP`, `NO`):
    cuentan como línea de filtro válida si tienen `Fc` numérico, pero **no**
    entran en el cálculo del preamp y generan una advertencia.
- `Channel:` → `^\s*Channel\s*:\s*(.*)$` (sin distinguir mayúsculas).
  - `Channel: all` es una directiva **neutra**: no suma al preamp, no cuenta
    como filtro y no genera advertencia.
  - Cualquier otro valor (`Channel: L`, `Channel: R`, ...) queda en
    `directivas_desconocidas` y la importación lo rechaza con un mensaje
    claro que indica el número de línea (ver sección 4): un perfil por canal
    haría mal el cálculo del preamp.
- Números con punto decimal, `Fc > 0`, `Q > 0`; valores fuera de rango
  razonable (Fc > 24000, |Gain| > 24) son inválidos.
- El parser devuelve, por archivo: `preamp` (float o `None`), `filtros`
  (lista con `indice`, `activo`, `tipo`, `fc`, `gain`, `q`, `linea`,
  `numero_linea`), `lineas_invalidas` (con número de línea y texto) y
  `directivas_desconocidas` (cualquier línea no vacía que no sea comentario,
  `Preamp:`, `Filter:` ni `Channel: all`).

### 3.2 Preamp automático

- Frecuencia de muestreo de cálculo: **48000 Hz**.
- Implementar la magnitud de biquads RBJ (las mismas fórmulas que usa
  Equalizer APO, verificadas contra su fuente) para `PK`, `LS`, `HS`, `LSC`,
  `HSC`:
  - `A = 10^(gain/40)`, `beta = 2*sqrt(A)*alpha`, `cs = cos(w0)`.
  - `PK`: `w0 = 2*pi*fc/fs`, `alpha = sin(w0)/(2*Q)`.
  - Shelves **con `Q`**: `alpha = sin(w0)/(2*Q)` con `w0 = 2*pi*fc_centro/fs`;
    `fc_centro` (verificado en `filters/BiQuadFilter.cpp`, ajuste «DCX2496»):
    - `LS`/`HS`: la `Fc` declarada es frecuencia de esquina.
      `s_eq = 1/((1/Q² - 2)/(A + 1/A) + 1)`; `factor = 10^(|gain|/80/s_eq)`;
      `fc_centro = fc*factor` (`LS`) o `fc/factor` (`HS`).
    - `LSC`/`HSC`: `fc_centro = fc` (la `Fc` ya es central).
  - Shelves **sin `Q`** (y sin pendiente): APO usa `S = 0.9`
    (`filters/BiQuadFilterFactory.cpp`) y `fc_centro = fc`:
    `alpha = sin(w0)/2 * sqrt((A + 1/A)*(1/S - 1) + 2)`, `w0 = 2*pi*fc/fs`.
  - `PK`: `b0=1+alpha*A, b1=-2*cs, b2=1-alpha*A, a0=1+alpha/A, a1=-2*cs, a2=1-alpha/A`.
  - `LS`: `b0=A*((A+1)-(A-1)*cs+beta)`, `b1=2*A*((A-1)-(A+1)*cs)`,
    `b2=A*((A+1)-(A-1)*cs-beta)`, `a0=(A+1)+(A-1)*cs+beta`,
    `a1=-2*((A-1)+(A+1)*cs)`, `a2=(A+1)+(A-1)*cs-beta`.
  - `HS`: `b0=A*((A+1)+(A-1)*cs+beta)`, `b1=-2*A*((A-1)+(A+1)*cs)`,
    `b2=A*((A+1)+(A-1)*cs-beta)`, `a0=(A+1)-(A-1)*cs+beta`,
    `a1=2*((A-1)-(A+1)*cs)`, `a2=(A+1)-(A-1)*cs-beta`.
  - `LSC` usa las fórmulas de `LS` y `HSC` las de `HS`; entre `LS`/`LSC` y
    `HS`/`HSC` lo único que cambia es el tratamiento de la `Fc` (párrafos de
    arriba).
  - Magnitud en dB a una frecuencia `f`:
    `mag_db = 20*log10(| (b0 + b1*z^-1 + b2*z^-2) / (a0 + a1*z^-1 + a2*z^-2) |)`
    con `z^-1 = e^(-j*2*pi*f/fs)` (evaluar con `complex`).
  - Solo filtros **activos** (`ON`) de tipo `PK`, `LS`, `HS`, `LSC`, `HSC`.
- Respuesta combinada = **suma de los dB** de cada filtro en cada frecuencia
  (equivale a multiplicar magnitudes; NO se suman ganancias).
- Grilla: 4096 puntos logarítmicos entre 20 Hz y 20000 Hz.
- `pico_db = max(respuesta_combinada)`. Si `pico_db <= 0.05` → no se necesita
  preamp (`necesario = None`).
- `necesario = floor(-pico_db * 10 - 1e-9) / 10` (redondeo **hacia abajo**, más
  negativo, para no quedar corto). Ej.: pico +3.47 dB → `-3.5 dB`.
- Regla de propuesta: hay propuesta si `necesario` existe y (`preamp_actual`
  es `None` **o** `preamp_actual > necesario + 0.05`, es decir, es
  insuficiente). Si el preamp actual es igual o más negativo que el necesario,
  se deja como está.
- Texto del preamp: `Preamp: {valor:.1f} dB` (un decimal; `-0.0` se normaliza a
  `0.0`). Al aceptar una propuesta: si el perfil ya tiene línea `Preamp:`, se
  reemplaza la primera; si no, se inserta como primera línea del archivo.
- Pruebas mínimas de preamp (tolerancia 0.15 dB):
  - Un `PK` de +6 dB @ 1 kHz Q 1.41 → necesario ≈ -6.0.
  - Dos `PK` de +3 dB @ 1 kHz Q 1.41 → necesario ≈ -6.0 (no -3).
  - `PK` +4 dB @ 100 Hz Q 1.41 y `PK` +4 dB @ 10 kHz Q 1.41 → necesario ≈ -4.0
    (no -8).
  - Varios cortes (ganancias negativas) → `necesario = None`.
  - Preamp existente `-2.0` con necesario `-6.0` → propone `-6.0`.
  - Preamp existente `-8.0` con necesario `-6.0` → no propone nada.
  - Filtros `OFF` no cuentan.
  - Tras aplicar el preamp propuesto, la respuesta combinada + preamp no
    supera +0.05 dB en ningún punto de la grilla.
- `evaluar_preamp(perfil)` devuelve: `pico_db`, `necesario`, `preamp_actual`,
  `propuesta` (`None` o float), `motivo` (`"falta"`, `"insuficiente"`, `None`),
  `advertencias`.

### 3.3 Perfiles incluidos

Se siembran en `<config>\wzswitch\` **solo si el archivo no existe**. Nunca se
sobrescriben ni se borran desde la app. Archivos en ASCII, filtros `PK` con
`Q 1.41`, con `Preamp:` calculado por el código (no escrito a mano) en la
primera línea. Frecuencias: `31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000` Hz.
Formato de línea: `Filter N: ON PK Fc <f> Hz Gain <g> dB Q 1.41` (con `N` desde 1).
Los filtros con ganancia 0 se incluyen igual (Gain 0.0 dB).

| Archivo | Nombre visible | Categoría | Ganancias en dB (en orden de frecuencia) |
|---|---|---|---|
| `Juego.txt` | Juego | Juego | -5, -2.5, 0, 2, -2, 0.5, 3.5, 3, 0.5, 1 |
| `Musica.txt` | Música | Música | 2.5, 2, 0.5, -0.5, -1, 0, 1, 1.5, 2, 2.5 |
| `Musica - Mas graves.txt` | Música · Más graves | Música | 4.5, 4, 2.5, 1, 0, 0, 0, 0.5, 1.5, 1.5 |
| `Musica - Voz y acustico.txt` | Música · Voz y acústico | Música | -1.5, -1, 0, 1, 2.5, 3, 2, 1, 0.5, 0 |
| `Musica - Electronica.txt` | Música · Electrónica | Música | 4, 3, 1, -0.5, -0.5, 0.5, 1.5, 2, 2.5, 2 |
| `Plano.txt` | Plano | Plano | sin filtros (solo comentario `# WZ Switch - Plano (sin filtros)`) |

Cada archivo lleva un comentario inicial, por ejemplo
`# WZ Switch - Juego - generico, Q 1.41, 10 bandas`. Los incluidos son
**genéricos**: no corrigen por modelo de audífonos y la UI lo dice.

### 3.4 Catálogo (`catalogo.json`)

```json
{
  "version": 1,
  "perfiles": {
    "Juego.txt": {
      "nombre": "Juego",
      "categoria": "Juego",
      "origen": "incluido",
      "modelo": null,
      "importado_en": null
    },
    "Mi AutoEq.txt": {
      "nombre": "Mi AutoEq",
      "categoria": "Importado",
      "origen": "importado",
      "modelo": "Sennheiser HD 600",
      "importado_en": "2026-12-16T15:30:45"
    }
  }
}
```

- `origen`: `"incluido"` o `"importado"`. Solo los importados se eliminan.
- Al sincronizar (cada vez que se listan perfiles):
  - Entradas del catálogo cuyo archivo ya no existe → se quitan.
  - Archivos `*.txt` en `perfiles_dir` que no están en el catálogo → se
    agregan: si el nombre coincide con un incluido conocido, va como
    `incluido` con sus datos; si no, `importado` con `nombre` = nombre sin
    `.txt`, `categoria` = `"Importado"` y `modelo` = `null`.
  - Solo se listan `*.txt` directamente dentro de `perfiles_dir` (sin
    subcarpetas).
- Orden de la lista: incluidos en el orden de la tabla (Juego, Música, Más
  graves, Voz y acústico, Electrónica, Plano), después importados por fecha de
  importación ascendente y luego por nombre.
- Un perfil `OFF` o inválido en disco se lista igual (la app no lo borra); al
  intentar aplicarlo se vuelve a validar y se muestra el error.

## 4. Importar

Entrada: ruta de un `.txt` elegido por el usuario (o arrastrado a la ventana).

1. **Validación** (con el parser de 3.1):
   - Debe existir, ser archivo, tamaño ≤ 2 MB, y poder leerse como texto.
   - Debe tener **al menos un `Filter:` activo (`ON`) con sintaxis válida**
     (`PK`/`LS`/`HS`/`LP`/`LPQ`/`HP`/`HPQ`/`BP`/`NO`). Si no, rechazar con
     mensaje claro y número de línea del primer error.
   - `directivas_desconocidas` (líneas que no son comentario, `Preamp:`,
     `Filter:` ni `Channel: all`) → **rechazar**: "No parece un perfil de
     Equalizer APO o AutoEq (línea N: ...)". Excepción: un `Channel:` con valor
     distinto de `all` se rechaza con un mensaje específico que indica la línea
     ("Canal no soportado en la línea N: «Channel: L». WZ Switch solo acepta
     «Channel: all»."), no con el mensaje genérico.
   - Las líneas `Device:` se **quitan** al importar y se avisa al usuario (UI y
     CLI): un GUID de otra PC dejaría el perfil mudo. El archivo original no se
     modifica; el perfil importado se escribe sin esas líneas.
   - Líneas `Filter:` inválidas: se informan como advertencia y se ignoran; si
     no queda ningún filtro válido, rechazar.
   - El archivo puede no traer `Preamp:`.
2. **Preamp**: calcular según 3.2.
   - Si hay propuesta, la UI pregunta: "Este perfil puede distorsionar. Se
     recomienda bajar el volumen general (preamp) a -X.X dB" con opción
     **Aceptar** (por defecto) o **Mantener tal cual**. El usuario decide.
   - En CLI: si hay propuesta y no se pasó `--preamp aceptar|mantener`, no
     importar; informar la propuesta y salir con código 2.
3. **Nombre de destino**: nombre del archivo original, saneado (sin ruta; quitar
   caracteres `<>:"/\|?*` y de control → `_`; recortar espacios y puntos;
   máximo 80 caracteres; conservar extensión `.txt`; si queda vacío usar
   `Perfil importado.txt`). Si ya existe en `perfiles_dir`, agregar ` (2)`,
   ` (3)`, etc. **Nunca sobrescribir**.
4. **Contenido**: copiar el archivo tal cual, salvo que se acepte el preamp
   (reemplazar/insertar la línea `Preamp:`) y salvo las líneas `Device:`, que
   se quitan (paso 1). Codificación de salida: UTF-8 sin BOM; saltos de línea
   `\n`.
5. **Metadatos**: el diálogo de importación pide opcionalmente "¿Para qué
   audífonos es? (opcional)", precargado con el nombre del archivo sin `.txt`
   (el usuario lo puede borrar o cambiar). Se guarda en `modelo`. Categoría
   `"Importado"`, nombre visible = nombre original sin `.txt`.
6. Registrar en el catálogo. La importación **no** aplica el perfil
   automáticamente; al terminar, la UI muestra el perfil nuevo y pregunta
   "¿Aplicar ahora?" (o el usuario hace clic en la tarjeta). Si el usuario
   estaba en modo de aplicar al importar, aplicar es una acción separada.
7. **Nunca** borrar ni modificar otros perfiles durante la importación.

## 5. Aplicar perfiles, `config.txt`, respaldos y Deshacer

### 5.1 Escritura de `config.txt`

- Al aplicar el perfil `X.txt`: `config.txt` contiene, en este orden y con
  salto de línea `\n` (UTF-8 sin BOM), nada más (ni comentarios):
  1. `Device: {<guid>}` — **solo si** `estado.salida` tiene GUID (M1, sección
     13). El GUID se escribe con llaves `{…}`; si el GUID guardado no las
     tiene, se les agregan antes de escribir (un GUID sin llaves nunca
     casaría con el dispositivo). Con `estado.salida` ausente o sin GUID no se
     escribe la línea (EQ global, comportamiento histórico).
  2. `Preamp: +X.X dB` — **solo si** `estado.volumen_extra_db > 0` (M9,
     sección 15). Un decimal siempre con signo `+` (ej. `Preamp: +3.5 dB`).
  3. `Include: wzswitch\X.txt`

  Con `estado.salida` ausente y `volumen_extra_db == 0` no hay líneas
  `Device:` ni `Preamp:` y el contenido queda como siempre: una sola línea
  `Include:`. Los archivos de perfil **nunca** se modifican: el volumen extra
  vive solo en `config.txt` y `estado.json`, y el `Device:` solo refleja
  `estado.salida`.
- Antes de escribir:
  1. Validar que `X.txt` es un nombre simple (sin `\`, `/`, `..`), existe en
     `perfiles_dir`, es `.txt` y tiene al menos un filtro activo válido
     (Plano es válido: sin filtros). Si no, error claro.
  2. **Aviso de modificación externa**: comparar el SHA-256 de los bytes
     actuales de `config.txt` con `estado.hash_config`. Si existe hash y es
     distinto, devolver `requiere_confirmacion` con mensaje: "Otro programa
     modificó config.txt (por ejemplo, Peace o el Editor de APO). Si
     continuás, se guarda una copia y se reemplaza." El llamador puede
     reintentar con `forzar=True`; si no, no se toca nada. Si `config.txt` no
     existe, devolver error claro ("No se encontró config.txt de Equalizer
     APO"); no crearlo a ciegas.
  3. Guardar `config_original.txt` si todavía no existe (copia exacta de los
     bytes actuales de `config.txt`, antes del primer cambio).
  4. Crear respaldo con fecha: `backups\config_AAAAMMDD_HHMMSS_mmm.txt` con los
     bytes actuales de `config.txt`. Si ya hay 50 respaldos con fecha, borrar
     el más viejo. No tocar `config_original.txt` ni `backups\usados\`.
  5. Escribir `config.txt` (temporal en la misma carpeta + `os.replace`).
- **Salida elegida que ya no existe (M1)**: si `estado.salida` tiene GUID y
  ese GUID no está en la lista de salidas de Render (la salida se desconectó o
  cambió de GUID), la operación devuelve `requiere_confirmacion` con
  `datos["motivo"] = "salida_invalida"` y el GUID problemático; **no se
  escribe nada**. El usuario puede: (a) re-apuntar la escritura a la salida
  predeterminada actual, (b) aplicar global (olvidar la salida elegida), o
  (c) cancelar. Si la enumeración de salidas falla, la escritura **procede
  igual** (no se bloquea por un fallo al listar).
- **Sin cambio (no-op)**: si el contenido exacto a escribir (las líneas de
  arriba, con o sin las líneas `Device:` de M1 y `Preamp:` de M9) ya es
  exactamente el contenido actual de `config.txt` (el perfil ya está aplicado,
  la salida no cambió y el volumen extra no cambió), **no se reescribe, no se
  crea respaldo con fecha ni aviso de modificación externa**: se actualiza
  `estado.json` igual y se devuelve `ok` con mensaje «El perfil «X» ya está
  aplicado». Esta comprobación va antes que el aviso externo y que los
  respaldos.
- Actualizar `estado.json`: `hash_config` = SHA-256 de los bytes escritos,
  `perfil_activo`, `ultimo_perfil` (si el perfil no es Plano),
  `eq_encendido` (`False` si es Plano), fecha/hora.
- Si falla la escritura (permiso denegado): mensaje claro "Windows no deja
  escribir en config.txt. Volvé a ejecutar la configuración inicial (pide
  permiso de administrador una vez)" y no actualizar el estado.
- **Plano**: `Include: wzswitch\Plano.txt`. El archivo `Plano.txt` no tiene
  filtros, por lo que APO no procesa nada.

### 5.2 Estado (`estado.json`)

```json
{
  "version": 1,
  "perfil_activo": "Juego.txt",
  "ultimo_perfil": "Juego.txt",
  "eq_encendido": true,
  "volumen_extra_db": 0.0,
  "salida": {"guid": "{311b1dea-3c4b-478d-98ff-0d9e6ac03184}", "nombre": "Auriculares (Arctis Nova 7P)"},
  "hash_config": "…sha256 hex…",
  "primer_uso_completo": true,
  "version_apo_configurada": "1.4.2"
}
```

- `perfil_activo` puede ser `null` si `config.txt` fue restaurado a algo ajeno a
  WZ Switch (Deshacer).
- `ultimo_perfil` es el último perfil con EQ (no Plano) para el interruptor
  encender/apagar.
- `volumen_extra_db` (M9, sección 15): volumen extra **global** en dB, de 0 a
  +6 en pasos de 0,5; por defecto `0`. No es por perfil: aplica al perfil activo
  y a Plano por igual. Si la clave falta o es inválida en un `estado.json` viejo,
  se usa `0` (no se marca el estado como corrupto).

### 5.3 Deshacer

- Toma el respaldo con fecha **más reciente** de `backups\` (orden por nombre)
  que sea restaurable, lo usa para restaurar `config.txt` y lo mueve a
  `backups\usados\`.
- **Include huérfano**: si el respaldo más reciente contiene
  `Include: wzswitch\<X>.txt` (con o sin una línea `Preamp:` delante, M9) y
  `X.txt` ya no existe en `perfiles_dir` (perfil
  eliminado), **no se restaura**: ese respaldo se mueve a `backups\usados\` y se
  continua con el siguiente más viejo. Si todos son huérfanos (o no hay
  ninguno): "No hay cambios para deshacer."
- **No** crea un respaldo nuevo del estado actual (así Deshacer se puede usar
  varias veces seguidas y vuelve atrás en la historia).
- Antes de restaurar aplica el mismo **aviso de modificación externa** de 5.1;
  con `forzar=True` restaura igual.
- Actualiza `hash_config` con los bytes restaurados y deduce el estado:
  si el `config.txt` restaurado contiene `Include: wzswitch\<X>.txt` (con o
  sin una línea `Preamp:` delante; si la hay, tiene que estar en el rango de la
  app, ver abajo) y `X.txt` existe en `perfiles_dir`, entonces
  `perfil_activo = X`,
  `eq_encendido = (X != "Plano.txt")`, y si `X != "Plano.txt"` actualizar
  `ultimo_perfil = X`. Si no coincide, `perfil_activo = null` y
  `eq_encendido = false` (la UI muestra "Configuración anterior restaurada").
- **Volumen extra (M9)**: Deshacer reconoce `config.txt` con y sin la línea
  `Preamp:` y **también restaura la perilla** solo en el rango que la app
  escribe: `volumen_extra_db` pasa al valor del `Preamp:` del respaldo
  restaurado **si está entre +0,5 y +6 en pasos de 0,5**, o a `0` si el
  respaldo no tiene línea `Preamp:`.
- **Preamp externo (M9)**: si el respaldo trae un `Preamp:` fuera de +0,5 a +6
  o que no sea múltiplo de 0,5, se considera externo: el `config.txt` se
  restaura tal cual, la perilla queda en `0` (no conserva el valor anterior),
  `perfil_activo = null` y `eq_encendido = false`; la app muestra
  "Configuración anterior restaurada".
- Si no hay respaldos con fecha: "No hay cambios para deshacer."
- `config_original.txt` no se consume ni se borra.

### 5.4 Interruptor de EQ (`Ctrl+Alt+B`) y atajos

- Encender EQ: aplica `ultimo_perfil` (si no existe o es Plano, usa el primer
  perfil incluido con filtros disponible: Juego) y pone `eq_encendido=true`.
- Apagar EQ: aplica `Plano.txt` (con respaldo y aviso externo como cualquier
  cambio) y deja `eq_encendido=false`; recuerda `ultimo_perfil`. El `Plano` se
  aplica **con el mismo `volumen_extra_db`** (M9, sección 15): si hay volumen
  extra, el `config.txt` lleva `Preamp:` + `Include: wzswitch\Plano.txt`, para
  comparar parejo con el EQ encendido.
- `Ctrl+Alt+A`: si el EQ está apagado, lo enciende; si está encendido, vuelve a
  aplicar el perfil activo (útil para forzar la recarga).
- `Ctrl+Alt+N`: aplica el siguiente perfil de la lista **entre los perfiles con
  filtros (excluye Plano)**, en ciclo; si el actual es Plano, va al primero.
- `Ctrl+Alt+B`: alterna encendido/apagado.
- Si el usuario está escribiendo en un campo de texto o hay un diálogo modal
  abierto, los atajos de perfil no se ejecutan (solo el toggle si no hay modal).
- Registro con `RegisterHotKey` (Win32) y `QAbstractNativeEventFilter`; si un
  atajo no se puede registrar, avisar una vez en la línea de estado y seguir
  funcionando con los demás.

## 6. Eliminar perfiles importados

- Solo se pueden eliminar perfiles con `origen == "importado"`. Los incluidos
  no tienen opción de eliminar (la UI oculta/deshabilita el botón; la lógica
  rechaza la operación con "Los perfiles incluidos no se eliminan").
- Flujo (servicio `eliminar_perfil(archivo, forzar=False)`):
  1. Verificar que existe en el catálogo y en disco (si falta en disco: limpiar
     catálogo y devolver éxito).
  2. Si es el perfil activo (o `ultimo_perfil`), primero aplicar `Plano.txt`
     usando el flujo normal de 5.1 (respaldo + aviso externo). Si hay
     `requiere_confirmacion` y no es `forzar`, no borrar nada y devolver la
     confirmación.
  3. Mover el archivo a `%LocalAppData%\WZSwitch\papelera\AAAAMMDD_HHMMSS_mmm_<archivo>`
     (nunca sobrescribir; si existe, agregar sufijo). No borrar definitivamente.
  4. Quitar la entrada del catálogo. Si `ultimo_perfil` era ese archivo,
     poner `ultimo_perfil = "Plano.txt"`.
  5. Devolver resultado con el nombre y si estaba activo.
- La UI pide confirmación antes: "¿Eliminar el perfil «X»? Dejará de estar en
  la lista. Si lo estabas usando, se activa Plano. El archivo se guarda en la
  papelera de WZ Switch." Botones `Eliminar` / `Cancelar`.
- Un perfil eliminado se puede recuperar a mano copiándolo desde `papelera\` a
  `wzswitch\` (el catálogo lo vuelve a listar como importado). No hay UI de
  papelera en v1.
- En CLI: `perfiles eliminar <archivo> [--forzar] [--json]`.

## 7. Salidas de audio ("audífonos") y activación de APO

### 7.1 Listar salidas reales (siempre dinámico, nada fijo)

- Leer `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render`
  (vista 64 bits). Incluir solo endpoints **activos**: `DeviceState == 1`
  (descartar deshabilitados `&2`, no presentes `&4`, desconectados `&8` y
  valores con `0x10000000`).
- GUID = nombre de la subclave (con llaves, ej. `{311b1dea-...}`).
- Nombre visible = `Properties\{a45c254e-df1c-4efd-8020-67d146a850e0},2`
  (ej. "Auriculares") + ` (` + `Properties\{b3f8fa53-0004-438e-9003-51a46e139bfc},6`
  (ej. "Arctis Nova 7P") + `)`. Si falta alguno, usar el otro; si faltan
  ambos, `Propiedades\{...},14` o "Salida de audio".
- No filtrar ni ocultar los dispositivos virtuales de Sonar si Windows los
  reporta activos (pueden aparecer como "SteelSeries Sonar - Gaming" etc.);
  simplemente se listan.
- Salida predeterminada actual: vía COM (`IMMDeviceEnumerator::GetDefaultAudioEndpoint`
  para `eRender`/`eConsole` y `PKEY_AudioEndpoint_GUID`), o helper de
  PowerShell embebido. No usar claves obsoletas de "Sound Mapper". Se muestra
  una marca "(Predeterminada)".
- `aplicar_salida(guid)` (cuando el usuario la elige explícitamente): poner esa
  salida como predeterminada de Windows para los roles **consola (0)** y
  **multimedia (1)** con `IPolicyConfig::SetDefaultEndpoint`; **no** cambiar
  comunicaciones (rol 2). Guardar `estado.salida`. Si falla, informar y no
  cambiar el estado. Se puede implementar con COM por `ctypes` o con un script
  PowerShell/C# embebido; debe funcionar sin administrador.
- Al iniciar la app: si `estado.salida` existe y sigue presente, se usa esa;
  si no, la predeterminada de Windows. Si la salida guardada desapareció
  (dongle desconectado), mostrar "Tus audífonos no están conectados" y
  permitir reintentar/actualizar.

### 7.2 Estado de APO en la salida

- Un endpoint tiene APO activo si en
  `Render\<guid>\FxProperties` alguno de los valores
  `{d04e05a6-594b-4fb6-a80d-01af5eed7d1d},1`, `,2`, `,5`, `,6`, `,7`
  coincide con alguno de los CLSID de Equalizer APO:
  - PRE (pre-mix): `{EACD2258-FCAC-4FF4-B36D-419E924A6D79}`
  - POST (post-mix): `{EC1CC9CE-FAED-4822-828A-82A81A6F018F}`
- En la UI:
  - Si no hay APO instalado: aviso con botón "Instalar y activar EQ" (abre el
    asistente, Paso 4).
  - Si APO está instalado pero la salida elegida no lo tiene activo: aviso
    "El EQ no está activo en esta salida" con botón "Marcar la salida en el
    selector", que abre el Device Selector oficial desde su carpeta de
    instalación (`<InstallPath>\DeviceSelector.exe`, directorio de trabajo =
    carpeta de instalación) indicando qué salida marcar (7.3). La app no
    escribe el registro para activar.
  - Si está activo: "EQ activo en esta salida".
- Si la salida activa es una salida virtual de Sonar, no bloquear: solo mostrar
  el estado real.

### 7.3 Instalación y activación (Paso 4)

Ruta A: la app instala en silencio y **la activación la hace el usuario** en el
Device Selector oficial. La app **nunca** escribe `FxProperties` ni
`Child APOs`, **no** adapta código del Device Selector y **no** reinicia
`audiosrv`; `registro_apo.py` es solo lectura.

- **Instalador incluido**: `vendor\EqualizerAPO-x64-1.4.2.exe`, oficial y sin
  modificar. Si el archivo no está, la app no intenta descargarlo: muestra
  "Falta el instalador de Equalizer APO en la app" y el enlace oficial
  `https://sourceforge.net/projects/equalizerapo/`.
- **Instalación silenciosa**: ejecutar el instalador con argumento `/S`
  (elevado). Esperar a que termine y verificar en modo solo lectura que
  quedaron `EqualizerAPO.dll`, `config\config.txt` y la clave de registro.
- **Marcaje de la salida (lo hace el usuario)**: la app abre el Device
  Selector oficial (`<InstallPath>\DeviceSelector.exe`, con su carpeta de
  instalación como directorio de trabajo) con una indicación clara de qué
  salida marcar (la elegida en la app). **Si `/S` ya abrió el selector, se usa
  ese y no se abre un segundo.** El usuario marca la salida, cierra el selector
  y la app verifica en solo lectura que la salida quedó con APO activo.
- **Permisos (UAC una vez)**: el helper elevado otorga al usuario actual
  permiso **Modificar** sobre `config.txt` y `config\wzswitch` (con
  herencia en la subcarpeta) usando `icacls` o API de Windows:
  `icacls "<config.txt>" /grant "<USUARIO>:(M)"` y
  `icacls "<config_dir>\wzswitch" /grant "<USUARIO>:(OI)(CI)M"`.
  No cambiar dueño ni permisos de toda la carpeta `config`.
  **El usuario de Windows se obtiene antes de elevar** (ej. `whoami`,
  `PC\Carlos`) **y se pasa al helper** como argumento.
- **Un solo UAC** para toda la configuración inicial (instalar + permisos). El
  marcaje de salidas lo hace el usuario en el selector oficial, así que la app
  no necesita administrador después del primer uso.
- **Detección (M3)**: APO instalado solo si están la clave **y** los archivos
  reales (2.1). Si la clave quedó huérfana, solo se avisa; nunca se borran
  claves del registro.
- **Helper elevado**: el mismo ejecutable/script se relanza con
  `ShellExecuteW(..., "runas", ...)` y argumentos internos
  `--configurar --usuario <USUARIO> --data-dir <ruta>`, muestra una ventana
  simple de progreso ("Instalando Equalizer APO…", "Dando permisos…", "Listo")
  y escribe `setup_resultado.json`
  (`{"ok": true/false, "paso": "...", "mensaje": "..."}`). El proceso normal
  espera el resultado y actualiza la UI.
- **Errores y recuperaciones**:
  - Si el usuario cancela el UAC o falla algo: botón **"Reintentar"** (no deja
    estados a mitad); si cancela, "No se hizo ningún cambio. Podés intentarlo
    de nuevo.".
  - Si la salida correcta no quedó marcada (verificación en solo lectura):
    **reabrir el selector** indicando qué salida marcar.
  - Si falta reiniciar: **recordarlo** con las opciones de abajo.
  - Si después de configurar no se escucha: **diagnóstico** con la
    comprobación básica (APO instalado, activo en la salida elegida,
    `config.txt` válido — pasa a T6; el diagnóstico completo es M6) y
    explicar cómo **desmarcar la salida o desinstalar** Equalizer APO (Panel de
    control / desinstalador oficial). La app no desinstala sola.
- **Reinicio al final**: al terminar la configuración, ofrecer reiniciar con
  **"Reiniciar ahora"** y **"Más tarde"** (hace falta reiniciar para que APO
  quede activo; la app no reinicia sin pedirlo).
  - "Reiniciar ahora": el proceso **sin elevar** escribe una entrada
    `HKCU\Software\Microsoft\Windows\CurrentVersion\RunOnce` que relanza la app
    una sola vez — **única escritura propia en el registro** de la app — y
    luego reinicia Windows.
  - "Más tarde": la app lo recuerda y, al abrirla a mano, retoma la
    comprobación.
  - Al abrir la app (por RunOnce o a mano) comprueba que APO esté activo en la
    salida guardada y guía al usuario si falta algo.
- **Primer uso**: al completarse la configuración con éxito, guardar el
  `config.txt` original y aplicar `Juego` como perfil inicial (para que el
  usuario escuche la diferencia al instante y pueda probar el interruptor).
- Si el usuario ya tiene APO 1.4.2 instalado y activo en la salida elegida,
  solo se piden permisos de escritura (y respaldo del original) en un UAC; no
  se reinstala APO.
- **Licencia**: Equalizer APO es GPLv2. Incluir `LICENCIA-EqualizerAPO.txt` y
  atribución en README y "Acerca de". La app no adapta código del Device
  Selector ni escribe los valores de activación (ver 12).

## 8. Interfaz (Paso 2 y 3)

### 8.1 Ventana única

- Tamaño mínimo 900×640, redimensionable, título `WZ Switch`.
- Tema oscuro propio (QSS): fondo `#121214`, tarjetas `#1b1b20`, bordes
  `#2b2b33`, texto `#f2f2f4`, texto secundario `#a0a0ab`, acento rojo
  anaranjado `#ff5a36` (hover `#ff7048`), éxito `#49c46b`, aviso `#ffb020`,
  error `#ff5f5f`. Tipografía `Segoe UI`. Sin aspecto de programa "de
  ingeniero": tarjetas grandes, clic en toda la tarjeta, textos claros.
- Una sola ventana principal; sin pestañas ni barra lateral (a diferencia de
  WZ Audio). El overlay opcional de T11 (sección 14) es una ventana flotante
  adicional, no una segunda ventana principal.
- Instancia única: si ya hay una abierta, la segunda ejecución la trae al
  frente y se cierra (mutex/`QLocalServer`).
- Al cerrar la ventana, la app queda en la **bandeja del sistema** (M10,
  sección 16) y los atajos globales siguen funcionando; solo **"Salir"** cierra
  del todo y libera los atajos. No hay autoarranque con Windows (el RunOnce de
  7.3 es un relanzamiento único tras reiniciar, no autoarranque).

### 8.2 Contenido (de arriba a abajo)

1. **Encabezado**: "WZ Switch" + subtítulo "Tu ecualizador, simple". A la
   derecha, estado general de APO ("EQ activo" / "Falta activar el EQ" /
   "Falta instalar Equalizer APO").
2. **Bloque "Salida de audio (audífonos)"**:
   - Etiqueta clara: "¿Por dónde escuchás?".
   - Combo con las salidas reales (nombre visible + "(Predeterminada)").
     Botón/ícono "Actualizar" para reescanear (si reconectás el dongle).
   - Texto de estado de APO en esa salida y botón de acción según 7.2.
   - Botón **"Verificar instalación"** (M6): corre el diagnóstico completo en
     solo lectura y lo muestra chequeo por chequeo: APO instalado (binarios y
     versión), EQ activo en la salida elegida, `config.txt` válido y apuntando
     a un perfil existente, hash del estado vs actual, respaldos disponibles y
     cantidad de perfiles. No escribe nada.
   - Cambiar la salida en el combo la convierte en predeterminada de Windows
     (roles consola y multimedia) y guarda la elección. Mostrar en la línea de
     estado: "Salida cambiada a …".
3. **Bloque "Perfiles de EQ"**:
   - Encabezado y ayuda corta: "Elegí uno y se aplica al instante".
   - Pestañas de categoría sobre la lista: `Todos`, `Juego`, `Música`,
     `Importados` (filtran lo visible; `Plano` aparece en `Todos`).
   - Lista vertical de filas compactas. Cada fila: tilde si está activa,
     nombre visible, línea chica gris (`Genérico · sin corrección por modelo`
     para incluidos; `Para: <modelo>` si el importado tiene modelo; si no,
     `Perfil importado`) y etiqueta de categoría (`Juego`, `Música`, `Plano`,
     `Importado`) a la derecha. Estado activo: borde acento + tilde; hover claro.
   - Un clic en la tarjeta aplica ese perfil (sin doble clic, sin confirmación
     salvo el aviso de modificación externa). Mientras aplica, deshabilitar
     clics repetidos.
   - Interruptor "EQ encendido" (switch grande y claro) cerca del título de
     perfiles, con texto de ayuda "Apagalo para escuchar la diferencia".
     Encendido = perfil activo; apagado = Plano (ver 5.4).
   - **Volumen extra (M9, sección 15):** control cerca del interruptor
     "EQ encendido". Perilla que se mueve arrastrando en vertical, con las
     flechas del teclado y con botones "−" / "+", más botón "Volver a 0".
     Rango 0 a +6 dB en pasos de 0,5; muestra el valor en dB y tiene nombre
     accesible ("Volumen extra"). Color y aviso según el valor: en 0, color del
     acento; de 0,5 a 3, ámbar con "Puede distorsionar en los sonidos más
     fuertes"; más de 3, rojo con "Riesgo alto de distorsión. Si cruje, bajalo".
     Se escribe al soltar la perilla o, con teclado/botones, tras una pausa
     corta; nunca durante el arrastre (ver 15.1).
4. **Fila de acciones**:
   - `Importar…` (abre selector de archivo `.txt`; también se acepta arrastrar
     y soltar un `.txt` sobre la ventana).
   - `Editar` (abre el `.txt` del perfil **seleccionado** en el Bloc de notas;
     deshabilitado si no hay selección). APO recarga solo al guardar.
   - `Eliminar` (solo habilitado si el perfil seleccionado es importado; abre
     confirmación de 6).
   - `Deshacer` (restaura el estado anterior de `config.txt`; deshabilitado si
     no hay respaldos con fecha).
   - Selección ≠ activo: un clic en la tarjeta selecciona **y aplica**. El
     botón Editar/Eliminar actúa sobre el perfil seleccionado/activo.
     Si el usuario hace clic derecho sobre una tarjeta importada, menú
     contextual con "Editar" y "Eliminar".
5. **Línea de estado** (pie): mensaje actual, por ejemplo
   `Perfil «Juego» aplicado · Salida: Auriculares (Arctis Nova 7P)`.
   Los mensajes de éxito duran ~4 s y vuelven al estado general; los errores
   quedan visibles hasta la próxima acción. Errores en rojo, avisos en ámbar.

### 8.3 Asistente de primera vez

- Si `primer_uso_completo` es falso, al abrir se muestra un asistente modal
  claro, en pasos:
  1. "Bienvenido a WZ Switch. Vamos a dejar tu EQ listo en 3 pasos."
  2. "¿Por dónde escuchás?" lista de salidas reales (la predeterminada
     preseleccionada).
  3. Resumen de lo que hará (instalar Equalizer APO si falta, abrir el
     selector oficial para que marques esa salida, dar permiso de escritura y
     aplicar Juego) con la aclaración "Windows va a pedir permiso de
     administrador una sola vez".
  4. Progreso dentro del helper elevado (instalar + permisos). Al terminar, la
     app abre el Device Selector oficial (si `/S` no lo abrió ya) con la
     indicación clara de qué salida marcar.
  5. Al cerrar el selector, la app comprueba en solo lectura que la salida
     quedó con APO activo y ofrece reiniciar: "Reiniciar ahora" / "Más tarde"
     (7.3). Con todo listo: "¡Listo! Ya podés escuchar la diferencia" con
     interruptor "EQ encendido" para comparar y botón "Terminar".
- Si el usuario cancela, la app queda abierta en modo limitado: muestra
  claramente "Falta configurar el EQ" y un botón "Configurar" para reintentar.
- Si ya está todo configurado, el asistente no aparece.

### 8.4 Diálogos

- **Preamp al importar**: título "Ajuste de volumen (preamp)"; explica en una
  frase: "Tus filtros suben algunas frecuencias. Para que no distorsione, el
  volumen general debería bajar -X.X dB." Muestra el valor actual (o "no tiene")
  y el recomendado. Radio/checkbox: "Aplicar el ajuste recomendado" (marcado)
  / "Dejarlo como está". Botones `Importar` / `Cancelar`.
- **Modelo de audífonos**: en el mismo diálogo, campo opcional
  "¿Para qué audífonos es? (opcional)".
- **Modificación externa**: título "Otro programa cambió config.txt"; texto
  claro; botones `Guardar copia y continuar` / `Cancelar`.
- **Eliminar**: confirmación de 6.
- **Error de importación**: explica el motivo sin volcar trazas; muestra la
  línea del archivo si aplica.
- **Verificación (M6)**: título "Verificar instalación"; resumen ("Todo en
  orden", "Todo funciona, con N aviso(s)" o "Se encontraron N problema(s)") y
  la lista chequeo por chequeo con su marca de ok/aviso/error.
- Todos los diálogos con textos en español, botón principal a la derecha.

## 9. Línea de comandos (Paso 1 en adelante)

La CLI permite probar toda la lógica sin interfaz. Salida humana por defecto;
`--json` para salida JSON a stdout. Códigos de salida: `0` éxito, `1` error
general, `2` requiere confirmación (modificación externa o propuesta de preamp
sin decidir), `3` no encontrado, `4` validación.

```
python -m wzswitch.cli estado [--verificar] [--json]
python -m wzswitch.cli perfiles listar [--json]
python -m wzswitch.cli perfiles aplicar <archivo> [--forzar] [--json]
python -m wzswitch.cli perfiles importar <ruta> [--modelo "<texto>"]
    [--preamp aceptar|mantener] [--aplicar] [--json]
python -m wzswitch.cli perfiles eliminar <archivo> [--forzar] [--json]
python -m wzswitch.cli deshacer [--forzar] [--json]
python -m wzswitch.cli volumen <dB> [--json]           (M9: volumen extra global, 0..+6, pasos de 0,5)
python -m wzswitch.cli salidas listar [--json]
python -m wzswitch.cli salidas usar <guid> [--json]      (manual, cambia la salida real)
python -m wzswitch.cli configurar [--json]  (Paso 4; requiere admin: instala en silencio y da permisos; abre el selector oficial; no escribe FxProperties)
```

Globales: `--config-dir <ruta>` y `--data-dir <ruta>` (para pruebas; si se
omiten se usan las rutas reales). `estado` muestra: APO detectado (ruta,
versión), config dir, perfiles dir, perfil activo, EQ encendido, volumen extra
actual, respaldos disponibles, salida configurada y salidas activas detectadas.

`volumen <dB>` (M9, sección 15): fija el volumen extra global y lo aplica por el
flujo normal de 5.1 (respaldo, aviso externo, no-op si no cambia). Un valor
fuera de 0..+6 o que no sea múltiplo de 0,5 sale con código `4` y no toca
`config.txt` ni `estado.json`.

`estado --verificar` (M6) informa chequeo por chequeo el diagnóstico de solo
lectura (APO instalado y versión, EQ activo en la salida elegida, `config.txt`
válido y apuntando a un perfil existente, hash del estado vs actual, respaldos
disponibles y cantidad de perfiles). Con `--json` devuelve los mismos datos en
`datos`. Sale con `0` si no hay problemas y `1` si hay al menos uno; los avisos
no cambian el código.

## 10. Manejo de errores (textos claros, sin jerga)

- Sin APO instalado: "Equalizer APO todavía no está instalado. WZ Switch puede
  instalarlo por vos." (botón Configurar). Si falla la instalación automática:
  explicar y ofrecer enlace oficial.
- APO sin activar en la salida: "El EQ no está activo en esta salida." botón
  "Marcar la salida en el selector" (abre el Device Selector oficial desde su
  carpeta de instalación, indicando qué salida marcar).
- Instalación cancelada o fallida: "Reintentar"; no queda nada a mitad (7.3).
- Falta reiniciar después de instalar: recordarlo con "Reiniciar ahora" /
  "Más tarde" (7.3).
- Sin sonido después de configurar: diagnóstico básico (APO instalado, activo
  en la salida, `config.txt` válido) y cómo desmarcar la salida o desinstalar
  Equalizer APO (7.3).
- Sin salidas activas: "No se encontraron salidas de audio activas. Revisá que
  los audífonos estén conectados."
- Salida guardada desconectada: "Tus audífonos no están conectados. Conectalos
  o elegí otra salida."
- APO no es 1.4.x: "WZ Switch está probado con Equalizer APO 1.4.2. Tu versión
  es X. Algunas funciones pueden no andar."
- Sin permisos de escritura: mensaje de 5.1.
- Log: registrar solo errores y eventos técnicos en `registro.log`; nunca
  volcar trazas en la UI. `--debug` en CLI puede mostrar trazas.

## 11. Requisitos de calidad por paso

- `python -m pytest` en verde al final de cada paso (las pruebas se acumulan).
- Funcionalidad no terminada = no se entrega como terminada; nada de `TODO` en
  lo que pide el paso.
- Cada paso se detiene y se le entrega al usuario para que lo pruebe.
- No avanzar de paso sin pedido explícito.

## 12. Empaquetado, README y licencias (Paso 5)

- `scripts\compilar.ps1`: usa PyInstaller en modo **onefile**, sin consola
  (`--windowed`), nombre `WZSwitch.exe`, ícono `recursos\wzswitch.ico` si
  existe, incluye `ui\estilos.qss`, `ui\iconos\*`, `vendor\EqualizerAPO-x64-1.4.2.exe`
  y `vendor\LICENCIA-EqualizerAPO.txt` como datos. Salida en `dist\WZSwitch.exe`.
- Antes de compilar, el script verifica que exista el instalador en `vendor\` y
  muestra su SHA-256. Si falta, se detiene con instrucciones (no lo descarga).
- `README.md` en español, para usuarios sin conocimientos de audio:
  qué hace, requisitos (Windows 10 2004+ / Windows 11 x64, Equalizer APO
  1.4.2 que la app instala), cómo se usa (primera vez, elegir perfil,
  importar, eliminar, deshacer, atajos), qué hace con el sistema (instala APO,
  abre el selector oficial para marcar la salida, permisos, respaldos), **aviso de SmartScreen**
  (aparece "Windows protegió tu PC" → "Más información" → "Ejecutar de todas
  formas"; explicar por qué: el .exe no está firmado digitalmente), dónde están
  los respaldos, cómo desinstalar / dejar todo como estaba, que no toca el
  script viejo de Warzone 4/Sonar, créditos y licencias (Equalizer APO GPLv2,
  AutoEq mencionado, sin código de WZ Audio).
- Licencia: WZ Switch no adapta código del Device Selector ni escribe los
  valores de activación de APO (7.3); incluye el instalador oficial (GPLv2) sin
  modificar, por lo que se incluye `LICENCIA-EqualizerAPO.txt` y la atribución
  a Equalizer APO en README y "Acerca de".
- No se firma el ejecutable (fuera de alcance). No se incluye actualizador.

## 13. Criterios de aceptación finales (resumen)

1. En una PC limpia con Windows 10/11 x64, WZSwitch.exe arranca sin Python.
2. El asistente instala Equalizer APO 1.4.2 con un solo UAC, abre el selector
   oficial para que el usuario marque la salida elegida, deja permisos y aplica
   Juego. El usuario escucha el cambio al encender/apagar el EQ.
3. Sin administrador por parte de la app después del primer uso (marcar una
   salida nueva lo hace el usuario en el selector oficial).
4. Elegir una tarjeta aplica el perfil al instante; `config.txt` lleva el
   `Include: wzswitch\<archivo>.txt` del perfil, precedido por `Device:`
   (cuando hay salida elegida) y por `Preamp:` cuando hay volumen extra (M9)
   (orden completo: `Device:`, `Preamp:`, `Include:`).
5. Importar un AutoEq/APO válido no pisa ni borra perfiles; propone preamp
   cuando falta o es insuficiente; el importado se puede eliminar con
   confirmación y queda en papelera; los incluidos no.
6. Deshacer restaura el estado anterior; los respaldos con fecha se crean antes
   de cada cambio; el original se conserva.
7. Si otro programa modifica `config.txt`, la app avisa antes de pisarlo.
8. Los atajos globales funcionan con la ventana minimizada.
9. `pytest` en verde.

---

## 14. T11 — Overlay manual para elegir perfil (fase futura, después de T8)

> Pedido explícito del usuario (17 dic 2026). Es la única excepción a “una sola
> ventana” (0.9 y 8.1). No se implementa hasta después de T8 y con pedido
> explícito; no cambia el alcance de T5–T8. No habilita animaciones ni
> cambio automático de perfil. Solo WZ Audio Gral, APO-only.

### 14.1 Objetivo y alcance

- Ventana flotante opcional para ver y cambiar el perfil activo **manualmente**
  mientras se usa el juego o el navegador, sin abrir la ventana principal.
- Solo selección manual: no detecta la ventana/proceso en primer plano, no
  cambia de perfil solo, no usa hooks/inyección ni segundo proceso, no incluye
  Sonar.

### 14.2 Activación y estado

- En la ventana principal, check **“Mostrar overlay”** (desmarcado por defecto
  en una instalación nueva). Al marcarlo aparece el overlay; al desmarcarlo se
  oculta.
- Persistir en `estado.json`:
  - `overlay_visible` (bool);
  - `overlay_x`, `overlay_y` (posición guardada, enteros en píxeles lógicos).
- Al iniciar la app se restaura la visibilidad y la posición guardadas. El
  overlay vive mientras la app está abierta; cerrar la ventana la deja en la
  bandeja (M10) y el overlay sigue visible; solo "Salir" cierra la app y lo
  cierra. No hay autoarranque.

### 14.3 Apariencia e interacción

- Ventana sin bordes (`FramelessWindowHint`), semitransparente
  (`WA_TranslucentBackground`), always-on-top, sin entrada en la barra de
  tareas (`Tool`), tema oscuro con acento `#ff5a36`, esquinas redondeadas y
  texto legible. Opacidad de fondo approx. 85–90 % (puede ser fija en T11).
- No debe robar el foco al juego/navegador al mostrarse ni al hacer clic:
  usar `WS_EX_NOACTIVATE` / `WindowDoesNotAcceptFocus` (verificar que los
  botones y el arrastre sigan respondiendo).
- Iconos SVG propios empaquetados en `ui/iconos/` (juego, música, plano,
  importado/perfil). Sin descargar assets ni depender de internet.
- **Compacto:** píldora con ícono + nombre del perfil activo.
- **Expandido:** al hacer clic se muestra la lista de perfiles con las mismas
  categorías y orden que la ventana principal (incluidos e importados); el
  activo queda resaltado. Un clic en un perfil lo aplica al instante.
- La aplicación desde el overlay pasa **siempre** por `servicio.py`, con el
  mismo flujo de respaldo, aviso de modificación externa y confirmación que la
  ventana principal; la UI del overlay no escribe archivos, `config.txt` ni
  registro directamente. Si el perfil cambia desde la ventana principal, el
  overlay debe reflejar el nuevo estado (misma fuente de estado/actualización).
- **Movible:** se arrastra con el mouse desde la píldora o el encabezado del
  panel. Guardar la posición al soltar y restaurarla al reiniciar, ajustándola
  al área visible del monitor actual (multi-monitor y DPI). Incluir una acción
  “Restablecer posición” (menú contextual o botón chico).

### 14.4 Compatibilidad y límites

- Debe funcionar sobre ventanas normales y juegos en **pantalla completa sin
  bordes** (borderless). En pantalla completa exclusiva Windows puede ocultar
  el overlay o minimizar el juego; documentarlo en README/ayuda y no intentar
  resolverlo con inyección/hooks.
- Si el overlay no puede mostrarse por una limitación del entorno, no debe
  romper la app ni impedir el cambio de perfil desde la ventana principal.

### 14.5 Pruebas y aceptación

- Unitarias/UI offscreen con rutas, datos y `servicio` simulados: persistencia
  de visibilidad y posición, ajuste de posición a pantalla, listado de
  perfiles con categorías/orden, aplicación vía servicio y manejo de
  confirmación de modificación externa. Nada de registro/audio real.
- Prueba manual: en Warzone borderless o en el navegador, marcar “Mostrar
  overlay”, moverlo, cambiar el perfil desde el overlay y verificar que
  `config.txt` cambió por el flujo normal; desmarcar el check lo oculta;
  reiniciar la app y verificar que recuerda visibilidad y posición.
- `pytest` en verde. T11 queda fuera de la aceptación v1 (13); se prueba aparte
  cuando se implemente.

---

## 15. M9 — Volumen extra (0 a +6 dB)

> Pedido explícito del usuario (17 dic 2026). Se implementa **en el mismo
> bloque de trabajo que M1** (después de T6), porque ambas cambian la generación
> de `config.txt`; **no cambia el orden del resto** de las mejoras. Ajusta
> 5.1–5.4, 8.2 y 9.

### 15.1 Comportamiento

- Perilla **global** (no por perfil): de **0 a +6 dB** en pasos de **0,5**
  (13 posiciones), por defecto **0**. Se guarda en `estado.json` como
  `volumen_extra_db` (5.2). **Los archivos de perfil no se modifican nunca**:
  el ajuste vive solo en `config.txt` y `estado.json`.
- Generación de `config.txt` (5.1): con valor **> 0**, la línea
  `Preamp: +X.X dB` va **antes del `Include:`**; el orden completo es
  `Device:`, `Preamp:`, `Include:` (el `Device:` solo si hay salida elegida).
  Con valor **0**, solo el `Include:` (más el `Device:` si lo hay).
- Se aplica **también con el EQ apagado (Plano)** (5.4): al apagar el EQ el
  `Preamp:` se mantiene, para comparar parejo entre perfiles.
- **Escritura diferida:** se escribe al **soltar la perilla**; con teclado o
  botones "−"/"+", tras una **pausa corta** sin más cambios. **Nunca durante
  el arrastre**, para no llenar los respaldos con fecha (máximo 50, 2.2).
- **Mismo flujo que aplicar un perfil** (5.1): respaldo con fecha, aviso de
  modificación externa, `hash_config` actualizado y **no-op** si el contenido
  resultante es igual al actual (mismo perfil y mismo volumen → no se reescribe
  ni se genera respaldo).
- **Deshacer** (5.3): reconoce `config.txt` con y sin la línea `Preamp:` y
  restaura también el valor de la perilla (`volumen_extra_db`) **solo si** el
  `Preamp:` del respaldo está entre +0,5 y +6 en pasos de 0,5 (sin línea
  `Preamp:` → 0). Un `Preamp:` externo restaura el archivo tal cual, deja la
  perilla en 0, `perfil_activo = null`, `eq_encendido = false` y la app muestra
  "Configuración anterior restaurada".

### 15.2 Interfaz (8.2)

- Cerca del interruptor "EQ encendido".
- Interacción: arrastre **vertical**, flechas del teclado, botones "−" / "+" y
  botón **«Volver a 0»**. Valor visible en dB y nombre accesible
  ("Volumen extra").
- Color y aviso según el valor:

  | Valor | Color | Aviso |
  |---|---|---|
  | 0 | acento | — |
  | 0,5 a 3 | ámbar | "Puede distorsionar en los sonidos más fuertes" |
  | más de 3 | rojo | "Riesgo alto de distorsión. Si cruje, bajalo" |

### 15.3 CLI

- `python -m wzswitch.cli volumen <dB> [--json]` (sección 9): fija el volumen
  extra global y lo aplica por el flujo normal de 5.1. Fuera de 0..+6 o que no
  sea múltiplo de 0,5 → código de salida `4` sin tocar nada.

### 15.4 Pruebas previstas

Todas con **carpetas simuladas** (`--config-dir` / `--data-dir` o
`WZSWITCH_CONFIG_DIR` / `WZSWITCH_DATA_DIR`, 2.2): **ninguna prueba toca el
registro de Windows ni el audio real**.

- Generación de `config.txt`: con 0 → solo `Include:`; con > 0 → `Preamp:`
  antes del `Include:`; formato `Preamp: +X.X dB` (un decimal, signo `+`).
  (Orden con salida elegida: `Device:`, `Preamp:`, `Include:`.)
- No-op: mismo perfil y mismo volumen → no se reescribe, no hay respaldo nuevo,
  no hay aviso externo; resultado `ok`.
- Persistencia: `volumen_extra_db` se guarda en `estado.json` y se restaura al
  reiniciar; clave ausente o inválida en un estado viejo → se usa `0`.
- CLI `volumen`: acepta 0 y 0,5..6 en pasos de 0,5; rechaza −0,5, 6,5, 3,2 o
  texto inválido con código 4 y sin tocar `config.txt` ni `estado.json`.
- EQ apagado (Plano): con volumen extra, el `config.txt` lleva `Preamp:` +
  `Include: wzswitch\Plano.txt`.
- Modificación externa: con `config.txt` cambiado por otro programa y un cambio
  de volumen pendiente, aplica el aviso de 5.1 (`forzar=True` continúa).
- Deshacer: respaldo sin `Preamp:` → la perilla vuelve a 0; respaldo con
  `Preamp: +3.5 dB` → la perilla vuelve a 3,5; respaldo con `Preamp:` externo
  (p. ej. `-3.0 dB`, `+7,0 dB` o `+3,2 dB`) → el `config.txt` se restaura tal
  cual, la perilla queda en 0, `perfil_activo = null`, `eq_encendido = false` y
  se muestra "Configuración anterior restaurada"; Include huérfano con
  `Preamp:` delante se salta como en 5.3.
- UI offscreen (con `servicio` simulado): los tres tramos de color/aviso;
  botones "−"/"+", "Volver a 0" y flechas; una sola escritura al soltar tras un
  arrastre simulado (un solo respaldo con fecha); escritura diferida con
  teclado/botones tras la pausa corta.

---

## 16. M10 — Bandeja del sistema

> Pedido explícito del usuario (17 dic 2026); solo planificado. Se planifica
> **después de M6 y antes de T7**. Quita las prohibiciones de bandeja de 0.11,
> 8.1 y la sección 14; T11 (overlay) sigue igual.

### 16.1 Comportamiento

- **Cerrar la ventana la deja en la bandeja** (ícono con tooltip "WZ Switch"):
  la app sigue funcionando y los atajos globales siguen activos. **La primera
  vez**, un aviso: "WZ Switch sigue funcionando en la bandeja. Doble clic para
  abrir; clic derecho para el menú."
- **Menú de clic derecho**: lista de perfiles (un clic aplica el perfil),
  interruptor "EQ encendido", "Abrir" y "Salir". **Doble clic** en el ícono
  abre la ventana principal.
- **Aplicar perfiles desde la bandeja pasa por `servicio.py`** con el flujo
  normal (5.1: respaldo, aviso de modificación externa, no-op). **Si hace falta
  confirmar**, la app **muestra la ventana principal** para que el usuario
  confirme ahí; la bandeja no resuelve confirmaciones por su cuenta.
- **"Salir"** cierra del todo (el ícono desaparece) y **libera los atajos
  globales**.
- **No arranca con Windows**: no se escribe ninguna clave Run/autoarranque. El
  RunOnce de 7.3 es un relanzamiento único tras el reinicio de la instalación
  y no es autoarranque.

### 16.2 Archivos y pruebas

- *Archivos probables:* `ui/ventana.py` (closeEvent), `ui/app.py`, `ui/iconos/`
  (ícono de bandeja propio), pruebas.
- *Pruebas:* con `servicio` simulado y carpetas temporales: cerrar ventana → la
  app sigue viva en la bandeja (no sale); el menú se construye con los perfiles
  reales; aplicar desde el menú pasa por el servicio y, si hay confirmación, se
  abre la ventana principal; "Salir" libera los atajos y termina el proceso. La
  presencia real del ícono en la bandeja se verifica a mano en Windows.
