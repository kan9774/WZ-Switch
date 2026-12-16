# Prompt 05 — Paso 5: `WZSwitch.exe` con PyInstaller + README

## Misión

Empaquetar WZ Switch como un único `WZSwitch.exe` para Windows 10/11 x64 que
funcione sin Python instalado, y escribir el `README.md` en español claro para
cualquier usuario (requisitos, uso, qué cambia en la PC, aviso de SmartScreen,
respaldos, cómo desinstalar/dejar todo como estaba, créditos y licencias).

Antes de empezar: leé `PROMPTS\00-contexto-maestro.md` y `ESPECIFICACION.md`
(secciones 2.2, 7.3, 11 y 12). Revisá cómo el código resuelve rutas de
recursos, cómo se lanza el helper elevado (`--configurar`) y dónde busca
`vendor\EqualizerAPO64-1.4.2.exe`.

## Entregables

```
recursos\wzswitch.ico           # ícono de la app (si falta, generarlo; ver abajo)
LICENCIA.txt                    # GPLv2 completa (ver licencias)
vendor\LICENCIA-EqualizerAPO.txt# GPLv2 / aviso de Equalizer APO
scripts\compilar.ps1            # build reproducible con PyInstaller
scripts\generar_icono.py        # genera recursos\wzswitch.ico si falta (PySide6)
WZSwitch.spec  (o el .spec que genere/use compilar.ps1)
README.md                       # manual de usuario
```

`dist\WZSwitch.exe` es el resultado del build (no se versiona).

## 1. Ícono (`recursos\wzswitch.ico`)

- Si ya existe un `.ico` provisto por el usuario, usarlo y no pisarlo.
- Si no existe, crear `scripts\generar_icono.py` que, usando solo PySide6
  (`QImage`, `QPainter`, `QByteArray`) y la biblioteca estándar, dibuje un
  ícono simple y profesional de 256×256: fondo redondeado oscuro `#1b1b20`
  con borde sutil, y 3–5 barras verticales de ecualizador en acento rojo
  anaranjado `#ff5a36` (la app se llama "Switch": podés usar dos tonos o una
  barra central más alta). Guardar el PNG dentro de un `.ico` con cabecera
  ICO (1 imagen 256×256 en formato PNG embebido: `ICONDIR` + `ICONDIRENTRY` +
  bytes PNG; es válido en Windows Vista+). El script debe poder ejecutarse
  con `.venv\Scripts\python.exe scripts\generar_icono.py` y ser idempotente
  (no sobrescribir si ya existe salvo `--forzar`).
- `compilar.ps1` lo ejecuta si falta `recursos\wzswitch.ico`.
- Verificar que el `.ico` se ve bien como ícono de la ventana y del `.exe`
  (prueba manual).

## 2. Licencias

- `LICENCIA.txt`: texto completo de la **GNU GPL v2** (el proyecto se
  distribuye bajo GPLv2 porque el mecanismo de activación se basa en
  Equalizer APO / su Device Selector, GPLv2; ver ESPECIFICACIÓN 12). Si en el
  Paso 4 el código indicó otra cosa, respetar esa indicación y dejarlo
  coherente en README y "Acerca de".
- `vendor\LICENCIA-EqualizerAPO.txt`: aviso de copyright de Equalizer APO
  (Jonas Thedering y contribuidores) + GPLv2 + enlace al proyecto
  (`https://sourceforge.net/projects/equalizerapo/`). No modificar el
  instalador oficial.
- Si el proyecto no tiene aún un texto de "Acerca de" en la UI, no hace falta
  agregar ventana nueva: alcanza con el README. (Opcional: una línea en el pie
  de la ventana "Hecho con Equalizer APO (GPLv2)" si no desordena.)

## 3. `scripts\compilar.ps1`

Requisitos del script:

- `$ErrorActionPreference = 'Stop'`; verificar `$LASTEXITCODE` después de
  cada comando externo y abortar con mensaje claro si algo falla.
- Ubicarse en la raíz del proyecto a partir de `$PSScriptRoot\..` (no asumir
  el directorio actual).
- Verificar que existe `.venv\Scripts\python.exe`; si no, indicar cómo crearlo
  e instalar `requirements.txt` + `requirements-dev.txt`.
- Verificar que existe `vendor\EqualizerAPO64-1.4.2.exe` y que pesa más de
  1 MB; si falta, abortar con instrucciones para descargarlo de la página
  oficial y ponerlo en `vendor\`. Mostrar su SHA-256 (y si existe
  `vendor\SHA256SUMS.txt`, verificar que coincida).
- Si falta `recursos\wzswitch.ico`, ejecutar `scripts\generar_icono.py`.
- Ejecutar PyInstaller con:
  - modo **onefile**, **windowed** (`--noconsole`), nombre `WZSwitch`,
    `--noconfirm --clean`, ícono `recursos\wzswitch.ico` si existe.
  - datos incluidos (`--add-data "origen;destino"` en Windows):
    - `wzswitch\ui\estilos.qss` → `wzswitch\ui`
    - `wzswitch\ui\iconos\*` si existe → `wzswitch\ui\iconos`
    - `recursos\wzswitch.ico` → `recursos`
    - `vendor\EqualizerAPO64-1.4.2.exe` → `vendor`
    - `vendor\LICENCIA-EqualizerAPO.txt` → `vendor`
    - `LICENCIA.txt` → `.`
  - `--hidden-import wzswitch.ui.helper` (se importa condicionalmente para
    `--configurar`; asegurarse de que PyInstaller lo incluya).
  - Excluir pruebas y archivos de desarrollo (`--exclude-module pytest`,
    `--exclude-module tkinter` si aplica; no incluir `pruebas\`, `PROMPTS\`,
    `ESPECIFICACION.md`, `.venv`).
  - Salida por defecto `dist\WZSwitch.exe`.
- Al terminar: verificar que `dist\WZSwitch.exe` existe; mostrar tamaño y
  SHA-256; mensaje final claro.
- No debe requerir administrador para compilar.
- Un `.spec` propio es opcional; si lo usan, que `compilar.ps1` lo invoque y
  que las rutas de datos/hidden imports queden ahí.

### Cosas que deben funcionar dentro del `.exe`

Revisá y corregí el código si hace falta antes de compilar:

1. **Recursos**: `estilos.qss`, íconos, `recursos\wzswitch.ico`, `vendor\...`
   deben encontrarse cuando `sys.frozen` es True (`sys._MEIPASS`). Unificá en
   un helper `directorio_recursos()` si hay varias implementaciones.
2. **Helper elevado**: en modo frozen, `ejecutar_helper_elevado` debe lanzar
   `sys.executable` (que es `WZSwitch.exe`) con `--configurar --guid ...` y
   `--data-dir ...`. `wzswitch\__main__.py` debe detectar `--configurar` antes
   de crear la ventana principal y mostrar `ui/helper.py`; al terminar, salir
   con el código correcto. Verificar que `runas` + `ShellExecuteExW` funciona
   desde el `.exe` (la app no debe necesitar consola).
3. **Instancia única**: sigue funcionando; la instancia del helper elevado
   (`--configurar`) **no** debe chocar con la instancia única de la ventana
   principal (el chequeo de instancia única solo aplica al modo ventana
   normal, no a `--configurar`).
4. **Modo demo**: `WZSwitch.exe --demo` funciona (útil para probar sin tocar
   nada).
5. **Rutas**: `rutas.py` detecta APO del registro y `%LocalAppData%\WZSwitch`
   en el `.exe` igual que en desarrollo; el `vendor\EqualizerAPO64-1.4.2.exe`
   extraído en `_MEIPASS` se puede ejecutar (tiene permisos de lectura y
   ejecución). Si Windows Defender/SmartScreen bloquea la extracción, el
   error debe mostrarse claro ("No se pudo iniciar el instalador incluido…").
6. **`--config-dir`/`--data-dir`** en desarrollo siguen funcionando; en el
   `.exe` no son necesarios para el usuario final.
7. **Log**: si algo falla, `registro.log` en `%LocalAppData%\WZSwitch` debe
   tener el detalle técnico.

## 4. `README.md` (español claro, para cualquiera)

Estructura y contenido mínimos (podés mejorar la redacción, no omitir nada):

1. **Título y qué es**: WZ Switch, tu ecualizador fácil para Windows. Cambia
   el sonido de tus audífonos con perfiles listos (Juego, Música, etc.) y
   perfiles que importás. Funciona con **Equalizer APO** (el ecualizador
   gratuito y de código abierto más usado), que la app instala y configura por
   vos la primera vez.
2. **Requisitos**:
   - Windows 10 (versión 2004 o posterior) o Windows 11, 64 bits.
   - Conexión a internet solo para descargar `WZSwitch.exe`; después funciona
     sin internet (el instalador de Equalizer APO 1.4.2 va incluido).
   - Un solo permiso de administrador de Windows (UAC) en la primera
     configuración. Después no hace falta (salvo que actives el EQ en una
     salida de audio nueva).
   - No hace falta instalar Python ni saber de audio.
3. **Primer uso (asistente)**:
   - Abrí `WZSwitch.exe`.
   - Aviso de SmartScreen (ver punto 4).
   - El asistente te pide elegir por dónde escuchás (tus audífonos) y muestra
     un resumen. Al pulsar `Configurar`, Windows pide permiso de administrador
     una vez; la app instala Equalizer APO 1.4.2 si falta, activa el EQ en esa
     salida, da permiso de escritura a tu usuario y deja el perfil Juego
     activo.
   - Si Windows pidiera reiniciar, la app lo indica; después de reiniciar
     abrí WZ Switch de nuevo.
   - Probá el interruptor "EQ encendido" para escuchar la diferencia.
4. **Aviso de SmartScreen (importante)**:
   - `WZSwitch.exe` no está firmado digitalmente (la firma es un trámite pago
     que se deja para cuando el proyecto se distribuya oficialmente).
   - Es posible que Windows muestre una pantalla azul: "Windows protegió tu
     PC" con "Aplicación desconocida".
   - Pasos: hacer clic en **"Más información"** → **"Ejecutar de todas
     formas"**.
   - Explicar que el aviso aparece por no tener firma, no porque la app haga
     algo malo; el código está disponible para revisarlo y el instalador de
     Equalizer APO es el oficial sin modificar.
5. **La ventana, explicada**:
   - **Salida de audio (audífonos)**: elegí por dónde escuchás. Cambiarla
     también la pone como salida predeterminada de Windows (consola y
     multimedia; no toca comunicaciones). Botón Actualizar si reconectás
     audífonos. Estado de APO y botones `Instalar y activar EQ`, `Activar EQ
     aquí` o `Abrir selector de dispositivos`.
   - **Perfiles de EQ**: tarjetas; un clic aplica al instante. Incluidos:
     Juego, Música (y variantes Más graves, Voz y acústico, Electrónica) y
     Plano (sin EQ). Los incluidos son curvas genéricas (no corrigen por
     modelo de audífonos).
   - **EQ encendido**: interruptor para comparar; apagado = Plano.
   - **Importar…**: archivo `.txt` de Equalizer APO o AutoEq; también se puede
     arrastrar y soltar. Explicar el preamp: "si el perfil sube frecuencias,
     la app te propone bajar el volumen general (preamp) para que no
     distorsione; podés aceptarlo o mantenerlo". Campo opcional de modelo de
     audífonos ("Para: …"). Importar no borra ni pisa perfiles existentes.
     Pregunta "¿Aplicar ahora?".
   - **Editar**: abre el perfil en el Bloc de notas; al guardar, Equalizer APO
     lo recarga solo.
   - **Eliminar**: solo perfiles importados; pide confirmación; si estaba en
     uso pasa a Plano; el archivo queda en la papelera de WZ Switch
     (`%LocalAppData%\WZSwitch\papelera`). Los incluidos no se eliminan.
   - **Deshacer**: vuelve a la configuración de `config.txt` anterior; se
     puede usar varias veces. Si otro programa (Peace, el Editor de APO, etc.)
     modificó `config.txt`, la app avisa antes de pisarlo.
   - **Atajos globales** (funcionan con la ventana minimizada): `Ctrl+Alt+N`
     siguiente perfil (rota entre los perfiles con filtros), `Ctrl+Alt+B`
     encender/apagar EQ, `Ctrl+Alt+A` activar EQ / reaplicar el perfil activo.
     Si otra app usa el mismo atajo, WZ Switch avisa y los demás siguen
     funcionando.
6. **Qué hace en tu PC (y qué no)**:
   - Instala Equalizer APO 1.4.2 (oficial) si falta y lo activa en la salida
     elegida.
   - Da permiso de escritura a tu usuario sobre `config.txt` y
     `config\wzswitch`.
   - Guarda el `config.txt` original y una copia con fecha antes de cada
     cambio en `%LocalAppData%\WZSwitch\backups`.
   - Los perfiles viven en `C:\Program Files\EqualizerAPO\config\wzswitch\`.
   - No toca otros programas, ni el micrófono, ni el sonido 3D, ni Sonar.
   - No toca tu script viejo de Warzone 4/Sonar ni los accesos directos del
     escritorio; siguen ahí para uso personal.
   - No se ejecuta como administrador al abrirse; solo el asistente de
     configuración pide permiso una vez.
7. **Dónde están mis datos**: `%LocalAppData%\WZSwitch` (estado, catálogo,
   respaldos, papelera, log). `config\wzswitch` dentro de APO.
8. **Dejar todo como estaba / desinstalar** (pasos claros):
   - Cerrar WZ Switch.
   - Opcional: aplicar Plano o `Deshacer` hasta donde quieras.
   - Restaurar `config.txt`: copiar
     `%LocalAppData%\WZSwitch\backups\config_original.txt` sobre
     `C:\Program Files\EqualizerAPO\config\config.txt` (requiere permisos de
     administrador). Si no existe, usar el respaldo con fecha que corresponda.
   - Quitar APO de los audífonos: abrir
     `C:\Program Files\EqualizerAPO\DeviceSelector.exe` y desmarcar la salida;
     o desinstalar Equalizer APO desde Configuración → Aplicaciones (eso
     restaura los efectos originales del driver usando el respaldo que APO
     guarda). Reiniciar Windows.
   - Borrar `C:\Program Files\EqualizerAPO\config\wzswitch` (si queda).
   - Borrar `%LocalAppData%\WZSwitch` (opcional; si querés conservar
     respaldos, no lo borres) y `WZSwitch.exe`.
9. **Solución de problemas**:
   - "El EQ no está activo en esta salida": botón `Activar EQ aquí` o
     `DeviceSelector.exe`; si el driver no acepta la activación automática,
     marcar la salida en el selector oficial y reiniciar.
   - "No se escucha el cambio": verificar que la salida elegida en WZ Switch
     sea la misma que usa el juego/la música; en el juego elegir "Windows
     Default"/"Predeterminado del sistema". Revisar que "EQ encendido" esté
     activo y no Plano. Revisar que Windows Sonic/Atmos/DTS estén apagados en
     los audífonos si usás APO.
   - "No se pudo usar Ctrl+Alt+X": otra app tiene el atajo.
   - "Otro programa cambió config.txt": explicación del aviso y de las
     opciones.
   - APO no es 1.4.x: WZ Switch está probado con 1.4.2.
   - Dónde mandar el `registro.log` si algo falla.
10. **Créditos y licencias**: WZ Switch bajo GPLv2 (ver `LICENCIA.txt`);
    Equalizer APO de Jonas Thedering y contribuidores (GPLv2, sitio oficial,
    instalador incluido sin modificar); AutoEq de Jaakko Pasanen (mencionado
    como formato compatible, sin incluir su base de datos). Sin código de WZ
    Audio.
11. **Para desarrollar** (breve, al final): `python -m venv .venv`,
    `pip install -r requirements.txt -r requirements-dev.txt`,
    `python -m wzswitch --demo`, `python -m pytest -q`,
    `powershell -ExecutionPolicy Bypass -File scripts\compilar.ps1`.
    Enlace a `ESPECIFICACION.md` y `LEEME-PROMPTS.md`.

## 5. Pruebas y verificación

- `python -m pytest -q` en verde. No debería hacer falta cambiar lógica; si
  el empaquetado obliga a tocar rutas de recursos, agregá o ajustá pruebas
  puras de `directorio_recursos`/`ruta_instalador` (simulando `sys._MEIPASS`
  con monkeypatch).
- Compilar con `scripts\compilar.ps1` y verificar:
  - `dist\WZSwitch.exe` se crea, pesa razonablemente (PySide6 onefile suele
    pesar ~60–100 MB; no es error si es más grande; el instalador de APO suma
    ~3 MB).
  - **Prueba en una PC/VM limpia sin Python** (si no es posible, al menos en
    tu PC): abrir el `.exe`, ver el aviso de SmartScreen documentado, aceptar,
    ver la ventana; probar `--demo`; en modo real, hacer el flujo completo
    del asistente (instalar/activar/permisos) o verificar que si ya está
    configurado abre directo; aplicar perfiles, importar, eliminar, deshacer,
    atajos; cerrar y reabrir.
  - Verificar que el helper elevado funciona desde el `.exe` (UAC + ventana de
    progreso) y que el instalador incluido se ejecuta en silencio.
  - Verificar que el `.exe` no depende de archivos del proyecto (copiarlo
    solo a una carpeta limpia).
- Si no podés probar en VM limpia, dejalo dicho en el resumen con los pasos
  exactos para que el usuario lo haga.

## Prohibido en este paso

- Firmar digitalmente el `.exe`, agregar autoactualizador o instalador MSI
  (fuera de alcance).
- Agregar dependencias nuevas de runtime (PyInstaller es solo de desarrollo).
- Modificar el instalador de Equalizer APO.
- Omitir el aviso de SmartScreen o prometer que no va a aparecer.

## Definición de terminado

- [ ] `dist\WZSwitch.exe` generado por `scripts\compilar.ps1`, con ícono y
      recursos incluidos.
- [ ] `python -m pytest -q` en verde.
- [ ] Prueba manual del `.exe` (ventana, demo, modo real, helper elevado)
      hecha o explícitamente listada como pendiente con pasos.
- [ ] `README.md` completo con todos los puntos, en español claro, con el
      aviso de SmartScreen destacado.
- [ ] `LICENCIA.txt` y `vendor\LICENCIA-EqualizerAPO.txt` presentes.
- [ ] Resumen final y **parar**.
