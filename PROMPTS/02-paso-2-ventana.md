# Prompt 02 — Paso 2: ventana PySide6 (sin instalar APO todavía)

## Misión

Construir la interfaz de una sola ventana de WZ Switch, con tema oscuro y
acento rojo anaranjado, conectada a la lógica del Paso 1: selector de salida
(audífonos), tarjetas de perfiles que aplican con un clic, interruptor de EQ
encendido/apagado, fila de acciones, línea de estado y atajos globales. Se
incluye un **modo demo** para probar la interfaz sin tocar la configuración
real de Equalizer APO del usuario.

En este paso **no** se implementa la instalación/activación automática de APO
(es el Paso 4), ni el flujo completo de Importar/Editar/Eliminar/Deshacer
(es el Paso 3: en este paso esos botones existen, pero deshabilitados con un
tooltip claro). Los atajos `Ctrl+Alt+A/B/N` sí se implementan acá.

Antes de empezar: leé `PROMPTS\00-contexto-maestro.md` y `ESPECIFICACION.md`,
en especial las secciones 7.2, 8 y 5.4. Usá **solo** la fachada
`wzswitch.servicio` desde la UI; la UI no toca archivos ni el registro.

## Entregables

```
wzswitch\__main__.py        # actualizado: python -m wzswitch [--demo]
wzswitch\atajos.py          # atajos globales Win32
wzswitch\ui\__init__.py
wzswitch\ui\app.py          # QApplication, instancia única, carga de QSS, --demo
wzswitch\ui\ventana.py      # Ventana principal
wzswitch\ui\asistente.py    # asistente de primera vez (armazón; ver abajo)
wzswitch\ui\widgets.py      # TarjetaPerfil, SwitchEQ, PastillaEstado, etc.
wzswitch\ui\estilos.qss     # tema oscuro
pruebas\test_ui_humo.py     # prueba de humo offscreen
```

Instalá las dependencias: `.venv\Scripts\python.exe -m pip install -r requirements.txt`
(PySide6 ya debe estar en `requirements.txt` del Paso 1; si no está, agregalo).

## Requisitos de la ventana

Seguí ESPECIFICACIÓN 8.1 y 8.2 al pie de la letra en textos, estructura y
colores. Resumen operativo:

### `ui/app.py` y `__main__.py`

- `python -m wzswitch` abre la ventana normal.
- `python -m wzswitch --demo` abre en **modo demo**:
  - Crea un directorio temporal nuevo por ejecución (bajo `%TEMP%`, prefijo
    `wzswitch_demo_`) con `config\config.txt` inicial
    (`# config de demostracion\n`) y `datos\`.
  - Resuelve `Rutas` con esos directorios, siembra los incluidos, aplica
    `Juego.txt` (para que se vea una tarjeta activa) y **no** llama a
    `elegir_salida` ni escribe nada real. El selector de salida muestra las
    salidas reales en modo lectura (con nota "Demo: no cambia la salida de
    Windows"); al elegir otra, no se cambia la salida real.
  - Puede borrar la carpeta temporal al salir (o dejarla; si la deja, que no
    moleste).
  - En demo los atajos globales funcionan igual (aplican sobre la carpeta
    temporal).
- `--config-dir` y `--data-dir` opcionales también aceptados por `__main__`
  para pruebas (se pasan a `resolver_rutas`).
- **Instancia única** (en modo real): si ya hay una ventana abierta, la
  segunda ejecución la trae al frente y termina. Usá `QLocalServer` /
  `QLocalSocket` (nombre `WZSwitch-Instancia`) o `QSharedMemory`; limpiá el
  servidor al salir.
- Carga `estilos.qss` con un helper de rutas que funcione tanto en desarrollo
  como dentro del `.exe` de PyInstaller (`sys._MEIPASS` si existe).
- Aplica `QApplication.setStyle("Fusion")` como base y el QSS encima.
- Ícono: si existe `recursos\wzswitch.ico`, usalo; si no, seguí sin ícono (no
  fallar).
- En modo real, al abrir:
  - Si no hay APO instalado, o la salida elegida no tiene APO activo, o
    `primer_uso_completo` es falso: mostrar el asistente (`ui/asistente.py`).
  - En este paso el asistente es el **armazón visual** del flujo:
    1. Bienvenida ("Bienvenido a WZ Switch. Vamos a dejar tu EQ listo.").
    2. "¿Por dónde escuchás?" con las salidas reales en una lista/combos
       (preseleccionada la guardada o la predeterminada).
    3. Resumen de lo que hará (instalar Equalizer APO si falta, activar el EQ
       en esa salida, dar permiso de escritura y aplicar Juego) y la nota
       "Windows va a pedir permiso de administrador una sola vez."
    4. Al pulsar `Configurar`, como el Paso 4 todavía no existe, mostrar un
       aviso honesto: "La instalación y activación automáticas se habilitan en
       el Paso 4. Por ahora podés probar la app con: python -m wzswitch --demo".
       **No** marcar `primer_uso_completo` ni escribir nada. Cerrar el
       asistente deja la ventana principal abierta en estado limitado, con el
       botón `Configurar` visible.
  - Si el usuario ya tiene APO y la salida activa (no es el caso normal antes
    del Paso 4), igual el botón `Configurar` muestra el aviso del Paso 4; no
    intentar instalar ni activar nada.
- Dejá en `asistente.py` una función/Clase con una interfaz clara para que el
  Paso 4 conecte la llamada real al helper elevado sin rehacer la UI (por
  ejemplo `AsistenteConfiguracion(rutas, demo=False)` con señal
  `configuracion_solicitada(str guid)` que en este paso muestra el aviso).

### `ui/ventana.py` — composición

Ventana única `QMainWindow` (widget central), mínimo 900×640, título
`WZ Switch`. De arriba a abajo:

1. **Encabezado**: título "WZ Switch" (grande, negrita) y subtítulo "Tu
   ecualizador, simple". A la derecha, pastilla de estado general:
   - "EQ activo" (verde) si APO instalado + activo en la salida + EQ encendido.
   - "EQ apagado" (gris) si APO activo pero EQ apagado/Plano.
   - "Falta activar el EQ" (ámbar) si APO instalado pero la salida no lo tiene.
   - "Falta instalar Equalizer APO" (rojo suave) si no hay APO.
   - "APO no es 1.4.x" (ámbar) si la versión no es 1.4.x (el servicio ya lo
     informa en `obtener_estado()["apo"]`).
2. **Tarjeta "Salida de audio (audífonos)"**:
   - Etiqueta "¿Por dónde escuchás?" y combo con las salidas activas
     (`nombre` + " (Predeterminada)" si corresponde). Ancho suficiente para
     nombres largos; tooltip con el nombre completo.
   - Botón/ícono "Actualizar" (re-consulta `listar_salidas` y refresca sin
     aplicar nada).
   - Línea de estado de APO de la salida elegida (según 7.2) y botón de
     acción:
     - Sin APO → botón "Instalar y activar EQ" (abre el asistente).
     - APO sin activar en la salida → botón "Activar EQ aquí" (abre el
       asistente en el paso de resumen) + enlace/botón secundario "Abrir
       selector de dispositivos" que abre `<InstallPath>\DeviceSelector.exe`
       con `QProcess.startDetached` (si no existe, mensaje claro).
     - Activo → texto "EQ activo en esta salida" (verde).
   - Cambiar el combo llama a `servicio.elegir_salida(rutas, guid)` (salvo en
     demo): si ok, guarda y muestra "Salida cambiada a …"; si falla, revertir
     el combo a la selección anterior y mostrar el error en la línea de
     estado. Mientras tanto deshabilitar el combo.
   - Si `rutas.config_dir` es `None` o no hay APO, el combo igual lista las
     salidas reales (lectura) pero las acciones de configuración abren el
     asistente.
3. **Tarjeta "Perfiles de EQ"**:
   - Encabezado "Perfiles de EQ" + texto de ayuda "Elegí uno y se aplica al
     instante".
   - Interruptor "EQ encendido" (widget propio `SwitchEQ`, tipo pastilla
     deslizante, accesible con teclado, colores acento/gris) a la derecha del
     encabezado, con tooltip "Apagalo para escuchar la diferencia". Estado
     inicial: `estado.eq_encendido`.
     - Al cambiarlo: si se enciende → `servicio.encender_eq`; si se apaga →
       `servicio.apagar_eq`. Si la operación pide confirmación (config
       modificado por fuera) → diálogo de modificación externa (ver abajo);
       si el usuario cancela, revertir el switch sin escribir.
     - Reflejar siempre el estado real después de refrescar (no confiar solo
       en el widget).
   - Grilla de tarjetas en 3 columnas (QGridLayout dentro de un QScrollArea
     sin marco, por si hay muchos perfiles importados; con 6 se ve todo sin
     scroll). Cada tarjeta (`TarjetaPerfil` en `widgets.py`):
     - Nombre visible grande (16–18 px, negrita).
     - Etiqueta de categoría con color suave (`Juego` rojo/naranja, `Música`
       violeta/azul, `Plano` gris, `Importado` verde/azul).
     - Línea chica gris con `descripcion` que da el servicio
       (`Genérico · sin corrección por modelo`, `Para: <modelo>`, o
       `Perfil importado`).
     - Estado activo: borde acento 2 px + tilde "✓" a la derecha; hover con
       fondo un poco más claro y cursor de mano. Foco visible para teclado.
     - Clic en cualquier parte de la tarjeta = aplicar ese perfil. También
       Enter/Espacio con foco.
     - Un clic en un perfil ya activo no reescribe si no hace falta (podés
       llamar igual a `aplicar_perfil`; si ya activo y `eq_encendido`, es un
       no-op que muestra "Ya está activo «X»"). No aplicar dos veces por doble
       clic rápido: deshabilitar tarjetas mientras se aplica (el servicio es
       rápido, pero evitá reentradas).
   - Aplicar una tarjeta: `servicio.aplicar_perfil(rutas, archivo)`. Si
     devuelve `requiere_confirmacion` → diálogo "Otro programa cambió
     config.txt" con botones `Guardar copia y continuar` / `Cancelar`; si
     acepta, reintentar con `forzar=True`. Si ok: refrescar todo (tarjetas,
     switch, encabezado, estado) y mostrar en la línea de estado
     `Perfil «X» aplicado · Salida: <nombre>`. Si error: mostrarlo en rojo en
     la línea de estado (sin trazas) y refrescar.
4. **Fila de acciones**:
   - `Importar…`, `Editar`, `Eliminar`, `Deshacer`.
   - En este paso quedan **deshabilitados** con tooltip "Se habilita en el
     Paso 3" (dejalos creados con `objectName` claros: `btnImportar`,
     `btnEditar`, `btnEliminar`, `btnDeshacer`, y métodos `_accion_importar`
     etc. para que el Paso 3 los conecte). `Eliminar` en el Paso 3 solo se
     habilita para importados; dejá el método de habilitación preparado.
5. **Línea de estado** (pie): QLabel con `objectName="lineaEstado"`, texto
   inicial con el estado general (ej. `Perfil «Juego» activo · Salida:
   Auriculares (Arctis Nova 7P)` o `Falta configurar el EQ`). API interna:
   `mostrar_estado(texto, tipo="info")` con tipos `info`, `ok`, `error`,
   `aviso`. Los `ok`/`info` vuelven al estado general después de 4 s con
   `QTimer` de un solo disparo; los `error` quedan hasta la próxima acción.
   Colores del QSS (rojo/ámbar/verde).

- **Refresco**: un método `refrescar()` que re-consulta `obtener_estado`,
  `listar_perfiles` y `listar_salidas`, y actualiza encabezado, combo,
  estado de APO, tarjetas, switch y línea de estado. Llamarlo al iniciar,
  después de cada acción, al volver de un diálogo y con el botón Actualizar.
  Cuidado con reentradas al cambiar el combo programáticamente
  (`blockSignals(True)`).
- **Errores**: cualquier `Resultado` con `ok=False` se muestra en la línea de
  estado (mensaje del servicio); nunca tracebacks. Si falta `config_dir`,
  `listar_perfiles` puede devolver error: mostrar "Falta configurar el EQ" y
  dejar la ventana usable (el combo de salidas funciona).

### `ui/widgets.py`

- `TarjetaPerfil(QFrame)`: señal `clicked(str archivo)`, propiedad `activa`,
  `seleccionada`; actualiza estilos por propiedades dinámicas QSS
  (`[activa="true"]`, `[hover="true"]` o `:hover`); `setCursor(PointingHandCursor)`;
  `keyPressEvent` para Enter/Espacio; `mouseReleaseEvent` emite si el clic
  fue dentro. No usar doble clic.
- `SwitchEQ(QAbstractButton)`: checkable, `setChecked`, señal `toggled(bool)`.
  Dibujar con `paintEvent` (pastilla 46×26, círculo deslizante, animación
  simple opcional) o con estilos; debe verse claro encendido (acento) y
  apagado (gris).
- `PastillaEstado(QLabel)`: colores por propiedad `tono`
  (`ok`, `aviso`, `error`, `neutro`).

### `atajos.py`

- `GestorAtajos(QObject)`:
  - `iniciar(ventana)`: registra los tres atajos globales con
    `RegisterHotKey(None, id, MOD_CONTROL|MOD_ALT|MOD_NOREPEAT, vk)`:
    `Ctrl+Alt+A` (vk 0x41), `Ctrl+Alt+B` (0x42), `Ctrl+Alt+N` (0x4E).
  - Instala un `QAbstractNativeEventFilter` en `QCoreApplication` para
    `WM_HOTKEY` (0x0312) y emite señales `activarEq()`, `alternarEq()`,
    `siguientePerfil()` según el id.
  - `detener()`: `UnregisterHotKey` de cada id y quita el filtro. Llamarlo al
    cerrar la ventana (`closeEvent`).
  - Si `RegisterHotKey` falla para alguno (otra app lo usa), no es error
    fatal: registrarlo, seguir con los demás y devolver la lista de fallidos
    para que la ventana muestre una vez el aviso en la línea de estado
    ("No se pudo usar Ctrl+Alt+X: otra app lo tiene tomado").
  - En la ventana, las señales llaman a los mismos métodos que los controles:
    - `activarEq`: si EQ apagado → `servicio.encender_eq`; si encendido →
      `servicio.aplicar_perfil` del perfil activo (si `perfil_activo` es
      válido y no Plano; si es Plano → `encender_eq`).
    - `alternarEq`: `servicio.alternar_eq` (con el manejo de confirmación de
      configuración externa igual que el switch).
    - `siguientePerfil`: `servicio.siguiente_perfil`; mostrar
      `Perfil «X» aplicado`.
  - Mientras haya un diálogo modal abierto, los atajos de perfil/toggle pueden
    disparar; ignorar si `QApplication.activeModalWidget()` no es None.
  - Implementar el filtro nativo con `ctypes` (`user32.RegisterHotKey`,
    `UnregisterHotKey`) y `QAbstractNativeEventFilter.nativeEventFilter`
    desempaquetando `message` con `ctypes.wintypes.MSG` (en PySide6 el
    argumento es un `voidptr`/`sip.voidptr`; convertirlo con
    `int(message)` → `ctypes.cast` o `MSG.from_address(int(message))`).
    Verificá que funcione en la prueba manual.

### `ui/asistente.py`

- `AsistenteConfiguracion(QDialog)`: modal, tamaño ~620×480, mismo tema.
  Páginas con `QStackedWidget`: bienvenida → elegir salida → resumen.
  - Página 1: título "Bienvenido a WZ Switch", texto corto, botón
    "Empezar".
  - Página 2: "¿Por dónde escuchás?" con `QListWidget`/radios de salidas
    reales; "Atrás"/"Siguiente".
  - Página 3: resumen de lo que hará (instalar APO si falta, activar EQ en la
    salida elegida, dar permisos, aplicar Juego) + aclaración de un solo UAC.
    Botones "Atrás" y "Configurar" (principal). Al pulsar "Configurar" en
    este paso, emitir `configuracion_solicitada(guid)`; la ventana muestra el
    aviso del Paso 4 (QMessageBox informativo) y cierra el asistente. En el
    Paso 4 esta señal se conectará al helper elevado.
  - Cerrar con X o "Cancelar" no modifica nada.
- La ventana principal abre el asistente automáticamente al iniciar en modo
  real si falta configuración; no abrirlo en modo demo (en demo se muestra la
  ventana directamente). En la ventana puede haber un botón "Configurar" en
  la tarjeta de salida cuando falta APO/activación, que abre el asistente.

### `ui/estilos.qss`

Tema oscuro completo según la paleta de ESPECIFICACIÓN 8.1. Definí estilos
para: `QMainWindow`, `QWidget`, `QLabel`, `QFrame#tarjeta` (fondo, borde
redondeado 12–14 px, padding), `QLabel#tituloApp`, `QLabel#subtitulo`,
etiquetas secundarias, `QComboBox` (fondo, borde, flecha, popup),
`QPushButton` (primario acento/texto oscuro, secundario borde, deshabilitado),
`QToolTip`, `QScrollArea`, `QListWidget`, `QRadioButton`, `QCheckBox`,
`QDialog`, `QMessageBox`, foco (`:focus` borde acento), y `TarjetaPerfil`.
Sin dependencias de imágenes externas. Asegurarse de que los colores de texto
tengan buen contraste.

## Prueba de humo (`pruebas\test_ui_humo.py`)

- Usar `QT_QPA_PLATFORM=offscreen` (setear en `conftest.py` antes de importar
  PySide6 o en el entorno al correr pytest). Un único `QApplication` por
  proceso (fixture de sesión).
- Construir `Ventana` con `Rutas` temporales (config y data en `tmp_path`),
  sembrar perfiles y aplicar `Juego`; sin atajos globales (o con ellos
  desactivados por parámetro) para no interferir.
- Verificar: título `WZ Switch`; existen 6 `TarjetaPerfil` con los nombres
  visibles de la tabla (Juego, Música, Más graves, Voz y acústico,
  Electrónica, Plano); la de Juego está activa; simular clic en la tarjeta
  `Musica.txt` y comprobar que `config.txt` pasa a
  `Include: wzswitch\Musica.txt\n` y que la tarjeta activa cambió; simular el
  switch de EQ apagado y comprobar que `config.txt` pasa a
  `Include: wzswitch\Plano.txt\n`; volver a encender y comprobar que vuelve a
  `Musica.txt`; llamar a `refrescar()` y verificar que no rompe.
- Verificar que los botones `Importar…`, `Editar`, `Eliminar`, `Deshacer`
  existen y están deshabilitados en este paso (`isEnabled() == False`).
- No probar `RegisterHotKey` en offscreen.

## Prohibido en este paso

- Implementar importación, edición, eliminación, deshacer desde la UI
  (botones deshabilitados; la lógica ya existe y se prueba en el Paso 3).
- Instalar APO, activar endpoints, pedir administrador, lanzar el instalador.
- Escribir en la configuración real de APO desde pruebas o desde `--demo`.
- Tocar Sonar o el script viejo.
- Agregar dependencias (nada de pytest-qt, pywin32, etc.).

## Prueba manual para el usuario

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m wzswitch --demo
```

En `--demo`: ver la ventana, cambiar de perfil con clic, apagar/prender el
switch, usar `Ctrl+Alt+N` y `Ctrl+Alt+B` con la ventana minimizada; cambiar la
salida en el combo no debe cambiar la salida real de Windows; cerrar y
reabrir. Después, en una terminal aparte, `Get-Content` del `config.txt`
temporal de demo no hace falta (es temporal). También probar
`.venv\Scripts\python.exe -m wzswitch` en modo real y confirmar que aparece el
asistente y que, al pulsar `Configurar`, avisa que la instalación llega en el
Paso 4 **sin tocar** `C:\Program Files\EqualizerAPO\config\config.txt`.

## Definición de terminado

- [ ] `python -m pytest -q` en verde (pruebas del Paso 1 + humo de UI).
- [ ] `python -m wzswitch --demo` se ve como pide la especificación, con tema
      oscuro y acento rojo anaranjado, textos claros y en español.
- [ ] Aplicar perfiles desde las tarjetas y el switch escribe solo en las
      rutas temporales de demo.
- [ ] Atajos globales `Ctrl+Alt+A`, `Ctrl+Alt+B`, `Ctrl+Alt+N` funcionan con
      la ventana minimizada (verificado a mano).
- [ ] El modo real no modifica nada todavía: el asistente es armazón y avisa
      del Paso 4.
- [ ] Resumen final y **parar**.
