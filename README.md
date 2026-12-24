# WZ Switch

WZ Switch es tu ecualizador fácil para Windows. Te deja cambiar el sonido de tus
audífonos con perfiles listos (Juego, Música, etc.) y con perfiles que importás
vos, todo con un clic y sin saber de audio. Funciona con **Equalizer APO**, el
ecualizador gratuito y de código abierto más usado, que la app instala y
configura por vos la primera vez.

## Requisitos

- Windows 10 (versión 2004 o posterior) o Windows 11, 64 bits.
- Conexión a internet solo para descargar `WZSwitch.exe`; después funciona sin
  internet (el instalador de Equalizer APO 1.4.2 va incluido en el programa).
- Un solo permiso de administrador de Windows (UAC) en la primera
  configuración. Después no hace falta (salvo que quieras activar el EQ en una
  salida de audio nueva, lo que hacés vos en el selector oficial).
- No hace falta instalar Python ni saber de audio.

## Primer uso (asistente)

1. Abrí `WZSwitch.exe`. Si Windows muestra el aviso de SmartScreen, mirá el
   punto [Aviso de SmartScreen](#aviso-de-smartscreen-importante).
2. El asistente te pide elegir **por dónde escuchás** (tus audífonos) y te
   muestra un resumen.
3. Al pulsar **Configurar**, Windows pide permiso de administrador **una sola
   vez**. La app instala Equalizer APO 1.4.2 en silencio si falta, deja los
   permisos de escritura para tu usuario y abre el **Device Selector** oficial
   de Equalizer APO.
4. En el Device Selector oficial, marcá la salida que elegiste en WZ Switch y
   cerralo. La app verifica en solo lectura que el EQ quedó activo en esa
   salida y te ofrece reiniciar:
   - **Reiniciar ahora**: reinicia Windows y vuelve a abrir WZ Switch una vez.
   - **Más tarde**: lo recuerda y retoma la comprobación la próxima vez que
     abras la app.
5. Con todo listo vas a ver **«¡Listo! Ya podés escuchar la diferencia»**.
   Probá el interruptor **EQ encendido** para escuchar el cambio. El perfil
   inicial es **Juego**.

Si cancelás el pedido de administrador o algo falla, no queda nada a mitad:
podés pulsar **Reintentar**. Si la salida no quedó marcada en el selector,
la app te indica qué salida marcar y te deja abrir el selector oficial de
nuevo.

## Aviso de SmartScreen (importante)

`WZSwitch.exe` **no está firmado digitalmente**. La firma digital es un trámite
pago que se deja para cuando el proyecto se distribuya oficialmente, así que es
posible que Windows muestre una pantalla azul con:

> **Windows protegió tu PC**
> Aplicación desconocida

No es porque la app haga algo malo: el aviso aparece por no tener firma digital.
Para ejecutarla:

1. Hacé clic en **Más información**.
2. Hacé clic en **Ejecutar de todas formas**.

El código de WZ Switch está disponible para revisarlo y el instalador de
Equalizer APO que se incluye es el oficial, sin modificar. WZ Switch no se
firma digitalmente y no se actualiza solo.

## La ventana, explicada

### Salida de audio (audífonos)

- **¿Por dónde escuchás?**: elegí tu salida. Al cambiarla, WZ Switch también la
  pone como salida predeterminada de Windows para **consola** y **multimedia**
  (no toca comunicaciones).
- **Actualizar**: volvé a consultar las salidas si reconectaste los audífonos o
  el dongle.
- Estado del EQ en la salida elegida. Según el caso aparece un botón:
  - **Instalar y activar EQ** / **Configurar**: abre el asistente.
  - **Marcar la salida en el selector**: abre el Device Selector oficial de
    Equalizer APO para que marques esa salida. La app nunca escribe la
    activación en el registro.
  - **Actualizar** y **Verificar instalación** también están siempre a mano.
- **Verificar instalación**: hace un diagnóstico completo en **solo lectura**,
  chequeo por chequeo: Equalizer APO instalado (archivos y versión), EQ activo
  en la salida elegida, `config.txt` válido y apuntando a un perfil existente,
  si `config.txt` coincide con el último cambio de WZ Switch, respaldos
  disponibles y cantidad de perfiles. No escribe nada.

### Perfiles de EQ

- Pestañas **Todos**, **Juego**, **Música**, **Importados** para filtrar la
  lista.
- Un clic en un perfil lo aplica al instante. El perfil activo queda resaltado
  con un tilde.
- Perfiles incluidos:
  - **Juego**
  - **Música** y sus variantes **Más graves**, **Voz y acústico**,
    **Electrónica**
  - **Plano** (sin EQ; aparece en Todos)
- Los perfiles incluidos son curvas **genéricas**: no corrigen según el modelo
  de tus audífonos. Los importados sí pueden guardar el modelo para el que
  son.
- **EQ encendido**: interruptor para comparar. Apagado aplica **Plano** (sin
  procesar audio) y recuerda el último perfil con filtros para volver a él.
  Atajo: `Ctrl+Alt+B`.
- **Volumen extra**: perilla global de **0 a +6 dB**, en pasos de 0,5, que se
  aplica a cualquier perfil (también a Plano) sin modificar los archivos de
  perfil. Se mueve arrastrando en vertical, con las flechas del teclado o con
  los botones **−** y **+**; **Volver a 0** lo reinicia. Se escribe al soltar
  la perilla o tras una pausa corta con el teclado/botones, nunca durante el
  arrastre. Avisos:
  - en 0: color del acento, sin aviso;
  - de 0,5 a 3 dB: ámbar, «Puede distorsionar en los sonidos más fuertes»;
  - más de 3 dB: rojo, «Riesgo alto de distorsión. Si cruje, bajalo».

### Acciones

- **Importar…**: elegí un archivo `.txt` de Equalizer APO o AutoEq. También
  podés arrastrar y soltar el `.txt` sobre la ventana.
  - Se valida el archivo y se avisa con el número de línea si algo está mal.
  - Si el perfil sube frecuencias, la app te propone bajar el volumen general
    (**preamp**) para que no distorsione: podés **Aplicar el ajuste
    recomendado** o **Dejarlo como está**. El preamp se calcula con la
    respuesta combinada de todos los filtros.
  - Campo opcional **¿Para qué audífonos es?** (se muestra como «Para: …» en la
    lista).
  - Importar **nunca** borra ni pisa otros perfiles existentes: si el nombre ya
    existe, agrega ` (2)`, ` (3)`, etc. Al terminar pregunta **¿Aplicar ahora?**.
  - Las líneas `Device:` del archivo se quitan con un aviso (un GUID de otra PC
    dejaría el perfil mudo); el archivo original no se modifica.
  - `Channel: all` se acepta; otros canales (por ejemplo `Channel: L`) se
    rechazan con un mensaje que indica la línea.
- **Editar**: abre el `.txt` del perfil seleccionado en el Bloc de notas. Al
  guardar, Equalizer APO lo recarga solo.
- **Eliminar**: solo para perfiles importados; pide confirmación. Si estaba en
  uso, pasa a **Plano**. El archivo no se borra definitivamente: queda en la
  papelera de WZ Switch (`%LocalAppData%\WZSwitch\papelera`). Los incluidos no
  se eliminan.
- **Deshacer**: restaura la configuración anterior de `config.txt` (y la
  perilla de volumen extra si corresponde). Se puede usar varias veces. Si
  otro programa modificó `config.txt` (por ejemplo Peace o el Editor de APO),
  la app avisa antes de pisarlo. El `config.txt` original de la primera vez se
  conserva siempre.

### Atajos globales

Funcionan incluso con la ventana oculta o minimizada:

- `Ctrl+Alt+A`: enciende el EQ si estaba apagado; si ya estaba encendido,
  vuelve a aplicar el perfil activo.
- `Ctrl+Alt+B`: enciende o apaga el EQ (Plano).
- `Ctrl+Alt+N`: pasa al siguiente perfil con filtros.

Si otra aplicación ya usa uno de esos atajos, WZ Switch te avisa una vez y los
demás siguen funcionando.

### Bandeja del sistema

Al cerrar la ventana con la X, WZ Switch sigue funcionando en la bandeja del
sistema (junto al reloj) y los atajos globales siguen activos. La primera vez
muestra un aviso explicándolo.

- **Doble clic** en el ícono: abre la ventana principal.
- **Clic derecho**: menú con tus perfiles (un clic aplica el perfil), **EQ
  encendido**, **Abrir** y **Salir**.
- Si una acción desde la bandeja necesita confirmación (por ejemplo
  `config.txt` cambió por fuera), la app abre la ventana principal para que
  confirmes ahí.
- **Salir** cierra del todo: quita el ícono, libera los atajos globales y
  termina el proceso.

WZ Switch **no arranca con Windows**: no escribe claves de autoarranque. El
único relanzamiento automático es el de una vez tras el reinicio de la
instalación inicial.

## Qué hace en tu PC (y qué no)

Qué hace:

- Instala **Equalizer APO 1.4.2** (instalador oficial sin modificar incluido en
  la app) si falta, en silencio.
- Deja permisos de escritura a tu usuario sobre `config.txt` y
  `config\wzswitch` (no cambia dueño ni permisos de toda la carpeta `config`).
- Abre el **Device Selector oficial** para que **vos** marques la salida de
  audífonos. La app nunca escribe `FxProperties` ni `Child APOs` y no reinicia
  el servicio de audio.
- Guarda el `config.txt` original y una copia con fecha antes de cada cambio en
  `%LocalAppData%\WZSwitch\backups` (se conservan hasta 50 respaldos fechados;
  los usados por Deshacer pasan a `backups\usados`).
- Aplica el perfil elegido escribiendo en `config.txt` solo las líneas
  necesarias: `Device: {<GUID>}` cuando hay una salida elegida, `Preamp: …`
  cuando hay volumen extra y `Include: wzswitch\<perfil>.txt`. Así el EQ queda
  acotado a esa salida.
- Los perfiles viven en `C:\Program Files\EqualizerAPO\config\wzswitch\`.
- La dirección única del registro que escribe la propia app es
  `HKCU\Software\Microsoft\Windows\CurrentVersion\RunOnce` para relanzar la app
  una sola vez si elegís «Reiniciar ahora» al terminar la instalación.
- El modo `--desinstalar` (M7) restaura `config.txt` y ejecuta el desinstalador
  oficial de Equalizer APO en silencio para que no se lleve otros perfiles.

Qué **no** hace:

- No toca otros programas, ni el micrófono, ni el sonido 3D, ni Sonar.
- No toca tu script viejo de Warzone 4/Sonar ni los accesos directos del
  escritorio: siguen ahí para tu uso personal.
- No se ejecuta como administrador al abrirse; solo el asistente de
  configuración (o la desinstalación segura) pide permiso una vez.
- No modifica el instalador de Equalizer APO ni adapta código del Device
  Selector.
- No incluye autoactualización, telemetría ni base de datos de audífonos.

## Dónde están mis datos

- `%LocalAppData%\WZSwitch`:
  - `estado.json`: estado de la app (perfil activo, salida, volumen extra, etc.).
  - `catalogo.json`: metadatos de los perfiles.
  - `backups\`: `config_original.txt` y respaldos con fecha de `config.txt`;
    `backups\usados\` guarda los ya consumidos por Deshacer.
  - `papelera\`: perfiles importados eliminados.
  - `registro.log`: log simple de errores.
- Perfiles: `C:\Program Files\EqualizerAPO\config\wzswitch\`.
- `config.txt` de Equalizer APO: `C:\Program Files\EqualizerAPO\config\config.txt`.

## Dejar todo como estaba / desinstalar (seguro)

Podés hacerlo a mano siguiendo estos pasos o usar el modo de desinstalación
segura incluido.

### Opción A: desinstalación segura con el helper (M7)

1. Cerrá WZ Switch del todo (ícono de la bandeja → **Salir**).
2. Abrí una consola en la carpeta donde está `WZSwitch.exe` y ejecutá:

   ```powershell
   .\WZSwitch.exe --desinstalar
   ```

   (En desarrollo, sin `.exe`: `python -m wzswitch.cli desinstalar`.)
3. Windows pide permiso de administrador una sola vez. El helper:
   - restaura `%LocalAppData%\WZSwitch\backups\config_original.txt` sobre
     `config.txt` (si existe; si no, avisa y no lo pisa);
   - ejecuta el desinstalador oficial de Equalizer APO en silencio
     (`Uninstall.exe /S _?=<carpeta>`);
   - verifica en solo lectura que Equalizer APO ya no esté instalado, que no
     queden dispositivos con EQ activo ni claves de registro huérfanas.
4. Al terminar, la app te pregunta **si querés borrar también** la carpeta de
   datos `%LocalAppData%\WZSwitch` (respaldos, papelera, catálogo). Por defecto
   **se conserva**; elegí **Sí** solo si querés borrarla. No borra otros
   perfiles ni modifica el registro para limpiar claves huérfanas.

Si queda una clave de registro huérfana o un dispositivo con APO activo, el
helper lo informa sin borrar nada a la fuerza.

### Opción B: a mano

1. Cerrá WZ Switch.
2. Opcional: aplicá **Plano** o usá **Deshacer** hasta donde quieras.
3. Restaurá `config.txt`: copiá
   `%LocalAppData%\WZSwitch\backups\config_original.txt` sobre
   `C:\Program Files\EqualizerAPO\config\config.txt` (requiere permisos de
   administrador). Si no existe, usá el respaldo con fecha que corresponda.
4. Desmarcá tu salida en
   `C:\Program Files\EqualizerAPO\DeviceSelector.exe` o desinstalá
   **Equalizer APO** desde Configuración → Aplicaciones (el desinstalador
   oficial restaura los efectos originales del driver). Reiniciá Windows.
5. Si querés dejar todo limpio, borrá
   `C:\Program Files\EqualizerAPO\config\wzswitch` (si quedó) y, de forma
   **opcional**, `%LocalAppData%\WZSwitch` (si querés conservar respaldos y
   papelera, no la borres) y `WZSwitch.exe`.

> **Importante:** WZ Switch nunca borra automáticamente
> `%LocalAppData%\WZSwitch`: ahí están tus respaldos y perfiles eliminados.

## Solución de problemas

- **«El EQ no está activo en esta salida»**: pulsá **Marcar la salida en el
  selector** o abrí `C:\Program Files\EqualizerAPO\DeviceSelector.exe`, marcá
  la salida correcta y reiniciá si hace falta.
- **No se escucha el cambio**: revisá que la salida elegida en WZ Switch sea la
  misma que usa el juego o la música (en el juego suele ser «Windows
  Default»/«Predeterminado del sistema»). Verificá que **EQ encendido** esté
  activo y que no esté **Plano**. Si usás Windows Sonic, Atmos o DTS en esos
  audífonos, apagalos para usar Equalizer APO.
- **«No se pudo usar Ctrl+Alt+X»**: otra aplicación tiene tomado ese atajo;
  los demás siguen funcionando.
- **«Otro programa cambió config.txt»**: WZ Switch te avisa antes de pisarlo.
  Podés elegir **Guardar copia y continuar** (guarda un respaldo con fecha y
  reemplaza) o **Cancelar**.
- **Equalizer APO no es 1.4.x**: WZ Switch está probado con 1.4.2; avisa y
  funciona en modo limitado.
- **No se escucha nada después de configurar**: usá **Verificar instalación**
  y revisá el paso 7.3/documentación de diagnóstico; si ya marcaste la salida,
  probá reiniciar Windows.
- **Algo falla**: mirá `%LocalAppData%\WZSwitch\registro.log`; ahí está el
  detalle técnico sin datos de audio.

## Créditos y licencias

- **WZ Switch** se distribuye bajo **GNU GPL v2**. El texto completo está en
  `LICENCIA.txt` (también empaquetado dentro del `.exe`).
- **Equalizer APO** 1.4.2 es de **Jonas Thedering** y contribuidores, bajo
  **GNU GPL v2**. Sitio oficial y código fuente:
  <https://sourceforge.net/projects/equalizerapo/>. El instalador incluido en
  `vendor\EqualizerAPO-x64-1.4.2.exe` es el oficial, sin modificar. El aviso y
  la licencia están en `vendor\LICENCIA-EqualizerAPO.txt` (también empaquetado
  dentro del `.exe`).
- **AutoEq** de Jaakko Pasanen es mencionado solo como formato compatible de
  perfiles; WZ Switch no incluye su base de datos ni su código.
- Sin código de **WZ Audio**; WZ Audio fue solo referencia visual/funcional.

## Para desarrollar

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.venv\Scripts\python.exe -m wzswitch --demo
.venv\Scripts\python.exe -m pytest -q
powershell -ExecutionPolicy Bypass -File scripts\compilar.ps1
```

- El resultado del empaquetado es `dist\WZSwitch.exe` (PyInstaller onefile,
  sin consola, con ícono, `estilos.qss`, `LICENCIA.txt` y el instalador oficial
  de Equalizer APO incluidos).
- `scripts\compilar.ps1` verifica que exista el instalador en `vendor\`, muestra
  su SHA-256 (y lo compara con `vendor\SHA256SUMS.txt` si existe) y no lo
  descarga.
- En desarrollo: `python -m wzswitch.cli ...` para la línea de comandos. El
  modo `--demo` usa una carpeta temporal y no toca la salida ni la
  configuración real de Equalizer APO.
- Documentación de referencia: `ESPECIFICACION.md` y `LEEME-PROMPTS.md`.
