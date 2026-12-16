# Prompt 04 — Paso 4: instalación automática de APO, activación del EQ y asistente real

## Misión

Que WZ Switch deje de ser un cascarón en modo real: al abrir en una PC con
Windows 10/11 x64, el asistente debe poder:

1. Instalar **Equalizer APO 1.4.2** en silencio con el instalador oficial
   incluido en `vendor\` (sin descargar nada, sin "siguiente, siguiente",
   sin abrir el selector de dispositivos).
2. Dar permiso de escritura al usuario actual sobre `config.txt` y
   `config\wzswitch\` (para que después no haga falta administrador).
3. Activar Equalizer APO en la **salida de audio elegida** (el endpoint real
   de Windows) usando el mismo mecanismo de registro que el Device Selector
   oficial 1.4.2, respaldando los valores originales.
4. Guardar el `config.txt` original antes de tocar nada.
5. Todo con **un solo UAC**. Después, el proceso normal (sin administrador)
   aplica `Juego` y deja la app lista.

Además: `Ctrl+Alt`… ya existe; el botón "Abrir selector de dispositivos" sigue
disponible como alternativa manual si la activación automática falla en un
driver.

Antes de empezar: leé `PROMPTS\00-contexto-maestro.md` y `ESPECIFICACION.md`
(secciones 2, 5.1, 7.3, 8.3, 10 y 12). Revisá `wzswitch\dispositivos.py`,
`wzswitch\config_apo.py`, `wzswitch\servicio.py` y `wzswitch\ui\asistente.py`
de los pasos anteriores.

## Advertencia importante sobre pruebas y seguridad

- **Nada de esto se prueba con pytest contra el registro real, el instalador
  real ni el servicio de audio real.** Las pruebas automáticas cubren
  funciones puras (decisiones, transformación de diccionarios, comandos). Las
  pruebas reales son manuales y las hace el usuario.
- **No ejecutes el instalador ni `configurar` por tu cuenta** durante el
  desarrollo. Si necesitás probar algo real, pedile permiso al usuario y
  explicá exactamente qué va a cambiar.
- Este paso modifica el registro de Windows y el audio del sistema: el código
  debe ser conservador (respaldar antes de escribir, tocar solo el endpoint
  elegido, no borrar claves ajenas).
- **El helper elevado no debe escribir archivos dentro de `config\`** (salvo
  crear la carpeta `wzswitch` y aplicar `icacls`). Si el helper reemplazara
  `config.txt`, el archivo nuevo quedaría con permisos de administrador y el
  usuario volvería a necesitar UAC. El helper solo instala, activa, da
  permisos y guarda el respaldo del original en `data_dir\backups\`; el
  proceso normal (sin admin) escribe `config.txt` y siembra los perfiles
  después.

## Entregables

```
wzswitch\registro_apo.py      # detección fina y activación de APO en un endpoint (amplía lo que haya)
wzswitch\instalacion.py       # instalación silenciosa, permisos, helper, configurar_sistema
wzswitch\servicio.py          # función configurar_equipo(...) / integración con el asistente
wzswitch\cli.py               # subcomando configurar --guid <guid>
wzswitch\__main__.py          # detecta --configurar (modo helper GUI)
wzswitch\ui\helper.py         # ventana chica de progreso del helper elevado (PySide6)
wzswitch\ui\asistente.py      # flujo real conectado al helper
wzswitch\ui\ventana.py        # refresco y mensajes tras configurar
pruebas\test_registro_apo.py
pruebas\test_instalacion.py
pruebas\datos\fx_arctis.json  # datos simulados (NO copiar del registro en tiempo de ejecución)
```

`vendor\EqualizerAPO64-1.4.2.exe` lo consigue el usuario: descargarlo de la
página oficial (SourceForge, Files / 1.4) y ponerlo en `vendor\`. **No lo
inventes ni lo descargues de terceros.** Si el archivo no está, el código
debe mostrar el mensaje "Falta el instalador de Equalizer APO en la app" con
el enlace oficial, y las pruebas manuales de instalación quedan pendientes
hasta que el usuario lo agregue. Podés escribir todo el código igual y
verificar el resto.

## 1. `registro_apo.py` — activación según el Device Selector 1.4.2

Implementación independiente del comportamiento documentado del Device
Selector 1.4.2 de Equalizer APO (GPLv2). Si adaptás código de su fuente,
dejá la atribución y cumplí GPLv2 (ver ESPECIFICACIÓN 12).

### Constantes (valores exactos)

- Base de endpoints: `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render\{guid}`
- Respaldo de APOs originales: `HKLM\SOFTWARE\EqualizerAPO\Child APOs\{guid}`
- Nombres de valores en `FxProperties`, prefijo `P = {d04e05a6-594b-4fb6-a80d-01af5eed7d1d}`:
  - `LFX = P,1`, `GFX = P,2`, `SFX = P,5`, `MFX = P,6`, `EFX = P,7`
  - `MULTI_SFX = P,13`, `MULTI_MFX = P,14`, `MULTI_EFX = P,15`
- Modos de procesamiento (prefijo `M = {d3993a3f-99c2-4402-b5ec-a92a0367664b}`):
  `MODO_SFX = M,5`, `MODO_MFX = M,6`, `MODO_EFX = M,7`;
  valor por defecto `{C18E2F7E-933D-4965-B7D1-1EEF228D2AF3}`.
- `FX_TITULO = {b725f130-47ef-101a-a5f1-02608c9eebac},10` → escribir
  `"Equalizer APO"` solo si se crea la clave `FxProperties`.
- `DESACTIVAR_MEJORAS = {1da5d803-d492-4edd-8c23-e0c0ffee7f0e},5` → borrar si
  existe (para forzar mejoras habilitadas).
- Propiedad de dispositivo combinado (Bluetooth en Windows 11):
  `Properties\{b3f8fa53-0004-438e-9003-51a46e139bfc},41`.
- En la clave hija: valores `PreMixChild`, `PostMixChild`,
  `AllowSilentBufferModification` = `"false"`, `Version` = `"2"`; borrar
  `DisableAutomaticAdjustment` si existe.
- CLSID de APO: `PRE = {EACD2258-FCAC-4FF4-B36D-419E924A6D79}` (pre-mix),
  `POST = {EC1CC9CE-FAED-4822-828A-82A81A6F018F}` (post-mix).
- Centinelas: `SIN_CLAVE = "!KEY"`, `SIN_VALOR = "!VALUE"`.
- Comparar GUID sin distinguir mayúsculas/minúsculas y normalizando llaves.

### Funciones puras (testeables, sin registro)

- `es_apo_instalado(fx: dict[str, str]) -> bool`: algún valor de
  `LFX/GFX/SFX/MFX/EFX` es `PRE` o `POST`.
- `elegir_modo(fx: dict[str, str], propiedades: dict[str, str]) -> str`:
  - Si ya está instalado: por los valores APO presentes → `LFX_GFX` si
    `LFX`/`GFX` es de APO; `SFX_EFX` si `EFX` es de APO; si no `SFX_MFX`.
  - Si no está instalado (reglas de Windows 8.1+): si `FxProperties` tiene
    solo APOs originales en `LFX`/`GFX` (no vacío, sin `SFX`/`MFX`/`EFX` ni
    valores múltiples `MULTI_*`) → `"LFX_GFX"`. Si no, si
    `propiedades.get(COMBINADO)` existe y no está vacío → `"SFX_MFX"`. Si no
    → `"SFX_EFX"`.
- `plan_de_instalacion(fx: dict[str, str], propiedades: dict[str, str]) -> dict`:
  devuelve el plan completo sin tocar el registro:
  ```
  {
    "ya_instalado": bool,
    "modo": "LFX_GFX" | "SFX_MFX" | "SFX_EFX",
    "crear_fx_properties": bool,      # True si fx está vacío y no existía la clave
    "fx_a_escribir": {nombre: valor}, # incluye valores de modo y de modos de procesamiento faltantes
    "fx_a_borrar": [nombres],         # valores presentes que hay que borrar según el modo
    "hijos": {nombre: valor},         # los 5 nombres LFX..EFX con original o SIN_VALOR/SIN_CLAVE
    "pre_mix_child": str,             # GUID original del índice pre o ""
    "post_mix_child": str,            # GUID original del índice post o ""
    "valores_hijos_extra": {"PreMixChild": ..., "PostMixChild": ...,
                             "AllowSilentBufferModification": "false", "Version": "2"},
  }
  ```
  Reglas:
  - `hijos[nombre]` = valor actual si existe y no es de APO; si es de APO o
    falta → `SIN_VALOR`. Si `crear_fx_properties` (no existía la clave
    `FxProperties`; usar `fx is None` o un parámetro explícito): los 5 son
    `SIN_CLAVE`.
  - Índices pre/post según modo: `LFX_GFX → (LFX, GFX)`, `SFX_MFX → (SFX, MFX)`,
    `SFX_EFX → (SFX, EFX)`.
  - `pre_mix_child` = `hijos[índice_pre]` si no es centinela, si no `""`;
    ídem `post_mix_child`.
  - Valores a escribir por modo (solo si no está ya instalado, o si ya está y
    el plan se usa para reinstalar; en este paso si `ya_instalado` es True no
    se escribe nada):
    - `SFX_EFX`: `SFX = PRE`, `EFX = POST`; si `MODO_SFX` no existe →
      `MODO_SFX = MODO_DEFECTO`; si `MODO_EFX` no existe → `MODO_EFX =
      MODO_DEFECTO`; a borrar: `LFX`, `GFX` si existen; no tocar `MFX` ni sus
      modos.
    - `SFX_MFX`: `SFX = PRE`, `MFX = POST`; `MODO_SFX`/`MODO_MFX` si faltan;
      a borrar `LFX`, `GFX`; no tocar `EFX`.
    - `LFX_GFX`: `LFX = PRE`, `GFX = POST`; a borrar `SFX`, `MFX`, `EFX` si
      existen.
- `comandos_icacls(config_dir: Path, usuario: str) -> list[list[str]]`:
  `[["icacls", "<config_dir>\\config.txt", "/grant", f"{usuario}:(M)"],
  ["icacls", "<config_dir>\\wzswitch", "/grant", f"{usuario}:(OI)(CI)M"]]`.
  (La carpeta `wzswitch` se crea antes, si falta.)
- `comando_instalacion_silenciosa(ruta_exe: Path) -> list[str]`:
  `[str(ruta_exe), "/S"]`.
- `comandos_matar_selector() -> list[list[str]]`: `taskkill /F /IM
  DeviceSelector.exe` y `taskkill /F /IM Configurator.exe`.

### Funciones con registro (solo se ejecutan elevadas en la vida real)

- `leer_endpoint(guid) -> (fx: dict | None, propiedades: dict)`: lee la clave
  del endpoint (vista 64 bits). `fx is None` si no existe la subclave
  `FxProperties`. Devuelve además `fx_existe: bool` si te sirve (o distinguí
  `None` de `{}`).
- `activar_en_endpoint(guid) -> Resultado`:
  1. Leer `fx`/`propiedades`; calcular `plan_de_instalacion`.
  2. Si `ya_instalado` → `resultado_ok("El EQ ya estaba activo en esta
     salida")` sin escribir.
  3. Requiere administrador (chequear; si no → error claro).
  4. Si `crear_fx_properties`: crear la clave `FxProperties`, escribir
     `FX_TITULO = "Equalizer APO"`.
  5. Crear la clave hija `Child APOs\{guid}` y escribir los 5 valores
     `hijos`; escribir `PreMixChild`, `PostMixChild`,
     `AllowSilentBufferModification = "false"`, `Version = "2"`; borrar
     `DisableAutomaticAdjustment` si existe.
  6. Aplicar `fx_a_borrar` (si existen) y `fx_a_escribir`.
  7. Borrar `DESACTIVAR_MEJORAS` si existe en `FxProperties`.
  8. Reiniciar el servicio de audio:
     `powershell -NoProfile -NonInteractive -Command "Restart-Service -Name audiosrv -Force"`
     (timeout 60 s). Si falla, **no** consideres fallida la activación:
     devolvé `resultado_ok` con `datos={"requiere_reinicio": True}` y mensaje
     "Reiniciá Windows para que el EQ se active en esta salida."
  9. Verificar releyendo: `es_apo_instalado` debe ser True. Si no, error
     "No se pudo activar el EQ en esta salida."
  - Cualquier `PermissionError`/`OSError` de registro → `Resultado` error con
    mensaje claro ("Windows no permitió modificar el registro de audio. Hacé
    clic en Configurar y aceptá el permiso de administrador.").
- No implementar desactivación ni desinstalación desde la app en v1 (el README
  del Paso 5 explica cómo dejar todo como estaba con las herramientas
  oficiales). El respaldo en `Child APOs` es el que usa el Device Selector
  oficial.

## 2. `instalacion.py` — instalar, permisos, helper y flujo completo

Sin PySide6 en este módulo.

- `es_admin() -> bool` con `ctypes.windll.shell32.IsUserAnAdmin()`.
- `ruta_instalador() -> Path`: busca `EqualizerAPO64-1.4.2.exe` en
  `vendor\` (en desarrollo: raíz del proyecto; en el `.exe`: `sys._MEIPASS
  / "vendor"`). Helper `directorio_recursos()` reutilizable.
- `verificar_instalador() -> Resultado`: existe, es archivo, tamaño > 1 MB.
  Si existe `vendor\SHA256SUMS.txt` con una línea `<sha256>  <nombre>`,
  comparar; si no coincide → error "El instalador no coincide con la suma de
  verificación". Devolver `datos={"ruta": ..., "sha256": ...}`. **No** falla si
  no hay archivo de sumas.
- `instalar_apo_silencioso(progreso=None) -> Resultado`:
  1. `detectar_apo()`: si ya está instalado, devolver ok "Equalizer APO ya
     está instalado" sin ejecutar nada (el flujo sigue con permisos/activación).
  2. Verificar instalador. Si falta → error con mensaje y enlace oficial
     (`https://sourceforge.net/projects/equalizerapo/`).
  3. Ejecutar `[exe, "/S"]` con `subprocess.Popen`, esperar hasta 5 minutos
     (si expira, error). Notificar progreso si se pasó un callback.
  4. Esperar 1–2 s y cerrar `DeviceSelector.exe` / `Configurator.exe` que el
     instalador abre al final (los dos `taskkill`, ignorando errores; podés
     reintentar una vez si aparecen).
  5. Verificar con `detectar_apo()` que quedó instalado y la versión; si no →
     error con el código de salida. Aceptar códigos 0 y 3010 (reinicio
     pendiente).
- `otorgar_permisos(config_dir: Path, progreso=None) -> Resultado`:
  - Verificar que existe `config_dir\config.txt` (si no, error).
  - Crear `config_dir\wzswitch` si no existe.
  - `usuario = subprocess.check_output(["whoami"]).decode().strip()`
    (formato `EQUIPO\usuario`).
  - Ejecutar los `icacls` de `comandos_icacls`; si alguno devuelve código
    distinto de 0 → error con salida.
  - No cambiar permisos de otra cosa.
- `guardar_config_original(rutas) -> Resultado`: si no existe
  `data_dir\backups\config_original.txt`, copiar los bytes actuales de
  `config.txt`; si ya existe, no pisarlo. (El estado y los respaldos con fecha
  los sigue manejando `config_apo.py` en el proceso normal.)
- `configurar_sistema(rutas, guid, progreso=None) -> Resultado`: es lo único
  que corre **elevado**:
  1. Verificar `es_admin()`; si no → error "Esta acción necesita permiso de
     administrador."
  2. Verificar que `guid` existe en `listar_salidas()` (si no, error).
  3. Si APO no está instalado: `instalar_apo_silencioso`. Si hay APO con
     versión distinta de 1.4.x → error "WZ Switch está probado con Equalizer
     APO 1.4.2." (no seguir).
  4. Resolver `rutas.config_dir` real (registro, no el override de pruebas; en
     el helper se pasa `--config-dir` solo si es una prueba controlada; en
     uso real no se pasa y se detecta del registro).
  5. `otorgar_permisos(config_dir)`.
  6. `guardar_config_original(rutas)` (antes de cualquier cambio de config).
  7. Si el endpoint no tiene APO activo: `activar_en_endpoint(guid)`.
  8. No escribir `config.txt`, no sembrar perfiles, no escribir `estado.json`
     (eso lo hace el proceso normal después).
  9. `progreso` es un callback opcional `(paso: str, detalle: str) -> None`
     con textos como "Instalando Equalizer APO…", "Dando permisos…",
     "Activando el EQ en tus audífonos…".
- `ejecutar_helper_elevado(rutas, guid) -> Resultado` (lo llama la app normal,
  sin admin):
  1. Borrar `setup_resultado.json` si existe.
  2. Armar argumentos: si `getattr(sys, "frozen", False)`:
     `[sys.executable, "--configurar", "--guid", guid, "--data-dir", str(rutas.data_dir)]`;
     si no (desarrollo): `[sys.executable, "-m", "wzswitch.cli", "configurar",
     "--guid", guid, "--data-dir", str(rutas.data_dir)]`.
     No pasar `--config-dir` en uso real (el helper detecta APO del registro).
  3. Lanzar con `ShellExecuteExW` (`lpVerb="runas"`, `fMask=SEE_MASK_NOCLOSEPROCESS`)
     y esperar el proceso (`WaitForSingleObject` con timeout amplio, por ej.
     10 minutos). Si el usuario cancela el UAC (`GetLastError() == 1223` o
     `ShellExecuteEx` falla) → `Resultado` con código `"cancelado"` y mensaje
     "No se hizo ningún cambio. Podés intentarlo de nuevo."
     Importante: si `ShellExecuteExW` se llama desde el hilo de UI, la ventana
     se congela; usalo desde un `QThread`/worker o `QtConcurrent` en la UI
     (ver sección 4).
  4. Al terminar, leer `setup_resultado.json` (formato
     `{"ok": bool, "paso": str, "mensaje": str, "requiere_reinicio": bool}`).
     Si no existe o está corrupto → error genérico.
  5. Devolver el `Resultado`.
- `configurar_equipo(rutas, guid, progreso=None) -> Resultado` (proceso
  normal, sin admin, lo llama la UI después de que el helper terminó bien):
  1. `servicio.elegir_salida(rutas, guid)` (pone la salida como predeterminada
     de Windows, roles consola y multimedia; si falla, avisar pero seguir si
     el endpoint era el elegido).
  2. Sembrar incluidos / listar perfiles (ya con permisos).
  3. Si `config.txt` original no estaba respaldado, `aplicar_include` se
     encarga de guardar `config_original.txt`; aplicar `Juego.txt` con
     `config_apo.aplicar_include(rutas, "Juego.txt", forzar=False)` (no hay
     hash previo, así que no pide confirmación; si pidiera por un estado
     viejo, reintentar con `forzar=True`). Si falla por permisos → error claro
     ("No se pudo escribir config.txt…").
  4. Guardar estado: `primer_uso_completo = True`,
     `version_apo_configurada = "1.4.2"`, `salida` actual; además
     `perfil_activo = "Juego.txt"` (ya lo deja `aplicar_include`).
  5. Devolver ok con `datos={"perfil_inicial": "Juego.txt"}`.
- **CLI `configurar`**: `python -m wzswitch.cli configurar --guid <guid>
  [--json]` corre `configurar_sistema` en el proceso actual (el usuario lo
  ejecuta desde una consola de administrador). Si no es admin → error claro
  (código 1). Escribe `setup_resultado.json` en `data_dir` igual que el helper
  GUI (lo hace `configurar_sistema` o el wrapper). No llama a
  `configurar_equipo` (eso es del proceso normal/UI).

## 3. Helper GUI (`ui/helper.py`) y `__main__.py`

- `WZSwitch.exe --configurar --guid <guid> [--data-dir ...]` (o
  `python -m wzswitch --configurar --guid ...` en desarrollo): en vez de abrir
  la ventana principal, muestra un diálogo pequeño (420×180) con título
  "WZ Switch — Configurando", una barra de progreso indeterminada y el texto
  de cada paso; llama a `configurar_sistema` en un hilo (o `QTimer` + worker)
  para que la ventana se repinte; al terminar escribe
  `setup_resultado.json` (ok/fallo, mensaje) y cierra con código 0 o 1.
- El helper **no** debe usar `--config-dir` ni tocar `estado.json`; el
  `config_dir` lo detecta del registro. Si el proceso normal le pasó
  `--data-dir`, lo usa para `setup_resultado.json` y para
  `backups\config_original.txt`.
- Si se lanza `--configurar` sin GUID → salir con error mostrando mensaje.
- `setup_resultado.json` se escribe con `json_atomico_escribir` de `util.py`.

## 4. Asistente real (`ui/asistente.py` + `ui/ventana.py`)

- Reemplazar el aviso "llega en el Paso 4" por el flujo real:
  - Al pulsar `Configurar` en la página de resumen (con el GUID elegido):
    1. Mostrar estado "Windows va a pedir permiso de administrador…".
    2. Lanzar `ejecutar_helper_elevado` desde un `QThread` (o `QThreadPool`)
       para no congelar la UI, con un diálogo/página de progreso
       ("Instalando Equalizer APO…", "Activando el EQ…", "Dando permisos…",
       barra indeterminada). Mientras corre, no permitir cerrar el asistente
       con la X (o preguntar); el UAC lo maneja Windows.
    3. Si el resultado es `cancelado`: mensaje "No se hizo ningún cambio.
       Podés intentarlo de nuevo." y volver al resumen.
    4. Si el helper falló: mostrar el mensaje del resultado (en la página,
       no solo en un popup) y botón `Reintentar` / `Cerrar`. Si el fallo es
       por la activación del driver, ofrecer el enlace "Abrir selector de
       dispositivos" además de explicar. No borrar nada.
    5. Si el helper terminó ok: en el proceso normal llamar a
       `configurar_equipo(rutas, guid)` (sección 2). Si ok: página final
       "¡Listo! Ya podés escuchar la diferencia" con el interruptor "EQ
       encendido" (usa los mismos métodos de la ventana) y botón `Terminar`.
       Al terminar: cerrar asistente, refrescar la ventana principal, línea de
       estado "EQ configurado en <salida>. Perfil «Juego» activo."
       Si `requiere_reinicio` vino del helper: mostrar además "Reiniciá Windows
       para que el EQ se active en esta salida." y no prometer que ya suena.
    6. Si `configurar_equipo` falla (por ejemplo, permisos): mostrar el error
       y dejar la app abierta con el botón `Configurar` para reintentar. El
       helper ya dejó APO instalado/activado; el siguiente intento no
       reinstala.
  - Marcador `primer_uso_completo` ahora sí se pone en True (solo tras éxito
    de `configurar_equipo`). En modo demo nunca se abre el asistente ni se
    pide UAC.
- Botón "Configurar" del encabezado/tarjeta de salida: abre el asistente
  directamente en la página de resumen si ya hay una salida elegida; si no,
  desde la página 1.
- Botón "Activar EQ aquí" (APO instalado pero endpoint sin APO): abre el
  asistente con la salida ya seleccionada; al completar, sigue el mismo flujo
  (permisos ya otorgados, guardar original si falta, activar, aplicar Juego).
- El botón/enlace "Abrir selector de dispositivos" ya existe del Paso 2:
  comprobar que abre `<InstallPath>\DeviceSelector.exe`.
- En `ui/ventana.py`, la pastilla del encabezado debe reflejar el estado real
  después del setup (APO activo, EQ activo, "EQ activo").

## 5. Pruebas automáticas exigidas

Todas puras, sin registro real ni procesos elevados:

- `pruebas\datos\fx_arctis.json`: fixture con un `FxProperties` estilo Arctis
  antes de APO (`SFX = {C9453E73-8C5C-4463-9984-AF8BAB2F5447}`,
  `MFX = {13AB3EBD-137E-4903-9D89-60BE8277FD17}`, sin LFX/GFX/EFX, más
  `propiedades` sin dispositivo combinado) y uno ya instalado (como el estado
  actual tras el Device Selector: `SFX = PRE`, `EFX = POST`, `MFX` original).
- `test_registro_apo.py`:
  - `es_apo_instalado`: True con PRE/POST en cualquiera de los 5; False con el
    fixture previo; ignora mayúsculas/llaves.
  - `elegir_modo`: fixture previo → `SFX_EFX`; con `COMBINADO` presente →
    `SFX_MFX`; solo `LFX`/`GFX` originales → `LFX_GFX`; ya instalado con
    EFX=POST → `SFX_EFX`; con MFX=POST → `SFX_MFX`; con GFX=POST → `LFX_GFX`.
  - `plan_de_instalacion` para el fixture previo: `crear_fx_properties=False`;
    `hijos` = `{LFX: "!VALUE", GFX: "!VALUE", SFX: C945…, MFX: 13AB…,
    EFX: "!VALUE"}`; `pre_mix_child = C945…`; `post_mix_child = ""`;
    `fx_a_escribir` incluye `SFX=PRE`, `EFX=POST`, `MODO_SFX` y `MODO_EFX` con
    el modo por defecto; `fx_a_borrar` no incluye `MFX`; no incluye `LFX`
    (no estaba). Verificar que `MFX` no se toca.
  - `plan_de_instalacion` con `fx=None` (sin clave): `crear_fx_properties=True`;
    los 5 hijos = `!KEY`; `pre_mix_child=""`; `post_mix_child=""`; se
    escriben SFX/EFX y modos.
  - `elegir_modo`/plan con `SFX_MFX` y `LFX_GFX`: valores escritos/borrados
    correctos.
  - `ya_instalado=True` con el fixture ya instalado: `fx_a_escribir == {}`,
    `fx_a_borrar == []`.
  - `comandos_icacls`, `comando_instalacion_silenciosa`,
    `comandos_matar_selector`.
- `test_instalacion.py`:
  - `verificar_instalador` con un archivo falso de más de 1 MB en `tmp_path`
    (crear con `truncate`): ok, devuelve sha256; con archivo faltante → error
    con enlace oficial; con `SHA256SUMS.txt` incorrecto → error (probarlo con
    una función que reciba la ruta del instalador y la del archivo de sumas,
    o parámetro `vendor_dir` para no depender del proyecto real).
  - `configurar_sistema` sin admin (simulado con monkeypatch de `es_admin` a
    False) → error de administrador, sin tocar nada.
  - `configurar_sistema` con `instalar_apo_silencioso`, `otorgar_permisos`,
    `guardar_config_original` y `activar_en_endpoint` simulados (monkeypatch)
    → orden de llamadas correcto (no reinstala si ya hay APO; falla si la
    versión no es 1.4.x; si la activación falla, propaga error) y **no**
    escribe `config.txt` ni `estado.json`.
  - `configurar_equipo` con `Rutas` temporales y `elegir_salida` simulado:
    deja `primer_uso_completo=True`, `Juego.txt` activo en `config.txt`,
    `config_original.txt` guardado con el contenido previo, perfiles
    sembrados. (No usa registro.)
  - `ejecutar_helper_elevado`: probar solo la construcción de argumentos con
    una función pura (`argumentos_helper(rutas, guid, frozen: bool) ->
    list[str]`) y el manejo de UAC cancelado con una función inyectable
    (monkeypatch de `lanzar_elevado` que devuelva "cancelado"); no invocar
    `ShellExecuteEx` real.
  - No probar `icacls` real ni `Restart-Service` real.
- Pruebas existentes: siguen en verde. Ajustar `test_ui_humo.py` si cambia el
  texto del asistente.

## 6. Prueba manual del usuario (documentar en el resumen)

Requisitos: `vendor\EqualizerAPO64-1.4.2.exe` presente (si no, la app avisa).

En **tu PC actual** (ya tiene APO 1.4.2 activo en Arctis Nova 7P):
1. Cerrar Sonar/ojalá suspensiones de audio; abrir
   `.venv\Scripts\python.exe -m wzswitch` (sin `--demo`).
2. Elegir "Auriculares (Arctis Nova 7P)" → `Configurar` → aceptar el UAC.
3. Verificar: no se reinstala APO (ya está), se otorgan permisos, se guarda
   el `config.txt` original (que hoy está en modo Sonar: queda respaldado en
   `%LocalAppData%\WZSwitch\backups\config_original.txt`), se aplica `Juego`.
   El `config.txt` real pasa a `Include: wzswitch\Juego.txt`.
4. Probar interruptor EQ encendido/apagado y que se escuche el cambio.
5. Verificar que se puede aplicar Música, importar un AutoEq, eliminar y
   deshacer sin UAC.

En una **máquina virtual limpia** (recomendado, no obligatorio para cerrar el
paso): copiar el proyecto, instalar dependencias, correr la app y hacer el
flujo completo: instalar APO en silencio (un UAC), activar EQ en la salida
elegida, aplicar Juego, escuchar el cambio; después reiniciar y comprobar que
sigue activo y que se puede cambiar de perfil sin admin.

CLI de administrador (opcional):
`python -m wzswitch.cli configurar --guid "<guid>" --json` desde consola
elevada; debe hacer lo mismo que el helper y escribir
`setup_resultado.json`.

## Prohibido en este paso

- Descargar el instalador automáticamente o desde otro sitio.
- Pedir administrador en cada cambio de perfil o al abrir la app.
- Tocar endpoints distintos del elegido.
- Escribir `config.txt` desde el proceso elevado.
- Implementar desinstalación, modo Sonar, microfono, etc.
- Probar el UAC/registro real desde pytest.

## Definición de terminado

- [ ] `python -m pytest -q` en verde con las pruebas nuevas puras.
- [ ] Con `vendor\EqualizerAPO64-1.4.2.exe` presente, el flujo real funciona
      en tu PC y (si se probó) en una VM limpia: un solo UAC para instalar +
      activar + permisos; después, aplicar perfiles sin admin.
- [ ] La app detecta APO ya instalado y no lo reinstala; detecta si el endpoint
      ya tiene APO y no lo reescribe.
- [ ] El `config.txt` original queda respaldado antes de cualquier cambio.
- [ ] El asistente se ve y se entiende, con mensajes de error claros y
      alternativas manuales si algo falla.
- [ ] Resumen final con resultados de las pruebas manuales (o "pendiente de
      probar en VM") y **parar**.
