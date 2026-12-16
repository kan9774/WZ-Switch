# Prompt 01 — Paso 1: lógica por línea de comandos + pruebas de parser y preamp

## Misión

Construir **toda la lógica de WZ Switch sin interfaz** y una CLI para probarla.
Al terminar, el usuario debe poder ejecutar comandos en una carpeta temporal y
ver: perfiles listados (incluidos sembrados), un perfil aplicado escribiendo
`Include: wzswitch\<archivo>.txt` en `config.txt`, un perfil AutoEq importado
con propuesta de preamp, un perfil importado eliminado y un cambio deshecho.

**No hay UI, ni instalación de APO, ni activación en endpoints, ni atajos
globales en este paso.** Eso es de los pasos 2 y 4.

Antes de empezar: leé `PROMPTS\00-contexto-maestro.md` y `ESPECIFICACION.md`
(secciones 1 a 7 y 9 a 11). Este prompt resume lo que tenés que entregar.

## Entregables

```
D:\WZ Audio Gral\
  requirements.txt              # PySide6 (se usará desde el Paso 2)
  requirements-dev.txt          # pytest, pyinstaller
  .venv\                        # crear si no existe (no versionar)
  wzswitch\__init__.py
  wzswitch\__main__.py          # por ahora: mensaje "La interfaz llega en el Paso 2"
  wzswitch\util.py
  wzswitch\modelos.py
  wzswitch\rutas.py
  wzswitch\estado.py
  wzswitch\perfiles.py
  wzswitch\catalogo.py
  wzswitch\config_apo.py
  wzswitch\importar.py
  wzswitch\eliminar.py
  wzswitch\dispositivos.py
  wzswitch\servicio.py
  wzswitch\cli.py
  pruebas\conftest.py
  pruebas\datos\*.txt           # fixtures de ejemplo (AutoEq, inválidos)
  pruebas\test_parser.py
  pruebas\test_preamp.py
  pruebas\test_perfiles_incluidos.py
  pruebas\test_catalogo.py
  pruebas\test_config_apo.py
  pruebas\test_importar.py
  pruebas\test_eliminar.py
  pruebas\test_dispositivos.py
  pruebas\test_cli.py
```

Creá el entorno, instalá `pytest` (y `PySide6` queda en `requirements.txt`
para el Paso 2; no lo importes en la lógica):

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

## Diseño obligatorio

### `util.py`

- `json_atomico_leer(ruta, por_defecto)`: si no existe → devuelve por defecto;
  si está corrupto → renombra a `.roto` (si se puede) y devuelve por defecto.
- `json_atomico_escribir(ruta, datos)`: crea la carpeta padre, escribe en
  `.tmp` en la misma carpeta y `os.replace`.
- `sha256_bytes(datos) -> str`.
- `sello_tiempo() -> str`: `AAAAMMDD_HHMMSS_mmm` (hora local, milisegundos).
- `sello_tiempo_iso() -> str`: ISO local sin zona (`2026-12-16T15:30:45`).
- `nombre_seguro(nombre) -> str`: deja solo el nombre base, reemplaza
  `<>:"/\|?*` y caracteres de control por `_`, recorta espacios y puntos,
  limita a 80 caracteres conservando `.txt`, y si queda vacío usa
  `Perfil importado.txt`. Sirve para importar.
- `validar_nombre_perfil(nombre) -> bool`: acepta solo `<algo>.txt` sin
  separadores, sin `..`, sin rutas absolutas, sin caracteres inválidos.
- `resolver_dentro(directorio, nombre) -> Path`: une y verifica que el
  resultado quede dentro de `directorio`; lanza `ValueError` si no.

### `modelos.py`

Dataclasses simples (sin lógica de archivos):

- `Filtro(indice, activo, tipo, fc, gain, q, linea, numero_linea)`
- `PerfilParseado(preamp, filtros, lineas_invalidas, directivas_desconocidas)`
- `ResultadoPreamp(pico_db, necesario, preamp_actual, propuesta, motivo, advertencias)`
- `Salida(guid, nombre, es_predeterminada, tiene_apo)`
- `Resultado(ok: bool, codigo: str, mensaje: str, datos: dict)` con códigos
  `"ok"`, `"requiere_confirmacion"`, `"no_encontrado"`, `"validacion"`,
  `"error"`. Constructores de ayuda `resultado_ok(...)`,
  `resultado_error(...)`.

### `rutas.py`

- `detectar_apo() -> dict`: lee SOLO el registro (vista 64 bits):
  `HKLM\SOFTWARE\EqualizerAPO` → `InstallPath`, `ConfigPath`; versión desde
  `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\EqualizerAPO` →
  `DisplayVersion`. Devuelve `{"instalado": bool, "install_dir": str|None,
  "config_dir": str|None, "version": str|None}`. Si no hay clave, no adivinar.
- `Rutas` (dataclass): `install_dir`, `config_dir`, `perfiles_dir`,
  `config_txt`, `data_dir`, `backups_dir`, `usados_dir`, `papelera_dir`,
  `catalogo_path`, `estado_path`, `log_path`.
- `resolver_rutas(config_dir=None, data_dir=None, detectar=True) -> Rutas`:
  - `config_dir`: argumento, o variable `WZSWITCH_CONFIG_DIR`, o
    `detectar_apo()["config_dir"]`. Si no hay y `detectar=True`, queda `None`.
  - `data_dir`: argumento, o `WZSWITCH_DATA_DIR`, o
    `%LocalAppData%\WZSwitch`.
  - Cuando se pasa `config_dir` explícito (pruebas, CLI con `--config-dir`) no
    hace falta que APO esté instalado; `install_dir=None`.
  - Deriva todas las subrutas: `backups\config_original.txt` es
    `backups_dir / "config_original.txt"`.
- Funciones de log simples: `registrar_error(rutas, texto)` agrega línea con
  fecha a `registro.log`; nunca lanza excepción si no puede escribir.

### `perfiles.py`

1. **Parser** según ESPECIFICACIÓN 3.1. Devolvé `PerfilParseado` con detalle.
   Reglas finas:
   - Líneas en blanco y comentarios (`#`) se ignoran. Comentarios al final de
     una línea de filtro (`Filter 1: ON PK ... # algo`) se permiten: cortar en
     el primer `#` antes de parsear (pero conservar la línea original).
   - `Preamp:` con coma decimal (`-6,2`) se acepta normalizando a punto.
   - Filtros: `PK` exige `Fc`, `Gain`, `Q`; `LS`/`HS` exigen `Fc`, `Gain` y
     `Q` opcional (`0.707` por defecto); `LP`, `LPQ`, `HP`, `HPQ`, `BP`, `NO`
     son válidos si tienen `Fc` numérico. Cualquier otro tipo es línea
     inválida. Valores: `0 < Fc <= 24000`, `0 < Q <= 100`, `|Gain| <= 24`.
   - `ON`/`OFF`: si no viene, es `ON`. Los filtros `OFF` no cuentan para el
     preamp ni para decir que un perfil tiene filtros.
2. **Preamp** según ESPECIFICACIÓN 3.2 (fórmulas RBJ para `PK`, `LS`, `HS`;
   fs=48000; grilla de 4096 puntos logarítmicos 20–20000 Hz; suma de dB;
   `necesario = floor(-pico*10 - 1e-9)/10`; propuesta solo si falta o es
   insuficiente; texto `Preamp: -6.0 dB`). Funciones:
   - `calcular_pico_db(filtros) -> float`
   - `evaluar_preamp(perfil: PerfilParseado) -> ResultadoPreamp`
   - `aplicar_preamp_al_texto(texto: str, valor: float) -> str` (reemplaza la
     primera línea `Preamp:` o la inserta al inicio; conserva el resto tal
     cual, normalizando saltos a `\n`).
   - `generar_perfil_incluido(ganancias: list[float]) -> str`: arma el texto
     con comentario, `Preamp:` calculado y las 10 líneas `Filter N: ON PK ...`
     con `Q 1.41` (incluye ganancias 0 como `Gain 0.0 dB`). Primero arma el
     texto sin preamp, parsea y calcula; si hay `necesario`, lo escribe.
   - `generar_plano() -> str`: `# WZ Switch - Plano (sin filtros)\n`.
3. **Incluidos**: constante con los 6 archivos, nombres visibles, categorías
   y ganancias de ESPECIFICACIÓN 3.3. Funciones:
   - `sembrar_incluidos(rutas) -> list[str]`: crea cada archivo que falte en
     `perfiles_dir` (nunca sobrescribe). Si no puede escribir, lanza
     `PermissionError` para que el servicio lo traduzca.
   - `es_incluido_conocido(nombre) -> bool` y datos de incluido por nombre.

### `catalogo.py`

- `cargar_catalogo(rutas)`, `guardar_catalogo(rutas, catalogo)`.
- `sincronizar_catalogo(rutas) -> dict`: carga, quita entradas sin archivo,
  agrega archivos desconocidos (incluidos conocidos por nombre → incluido;
  resto → importado con `nombre` = stem, `categoria="Importado"`,
  `modelo=None`), guarda si cambió y devuelve el catálogo.
- `listar_perfiles(rutas) -> list[dict]`: asegura incluidos (si falla por
  permisos, no corta: devuelve lista con lo que exista y `datos["aviso"]`),
  sincroniza y devuelve la lista ordenada (incluidos en orden de tabla,
  importados por `importado_en` y nombre) con:
  `archivo`, `nombre`, `categoria`, `origen`, `modelo`, `importado_en`,
  `descripcion` (para la UI: `"Genérico · sin corrección por modelo"`,
  `"Para: <modelo>"` o `"Perfil importado"`). El estado activo lo agrega el
  servicio.

### `estado.py`

- `cargar_estado(rutas) -> dict` con valores por defecto:
  `{"version": 1, "perfil_activo": None, "ultimo_perfil": "Juego.txt",
  "eq_encendido": False, "salida": None, "hash_config": None,
  "primer_uso_completo": False, "version_apo_configurada": None}`.
- `guardar_estado(rutas, estado)` atómico.

### `config_apo.py`

Implementa ESPECIFICACIÓN 5.1 a 5.4. Funciones principales:

- `leer_config(rutas) -> bytes` (error claro si no existe).
- `aplicar_include(rutas, archivo, forzar=False) -> Resultado`:
  1. `rutas.config_dir` debe existir; si no, error "Equalizer APO no está
     instalado o no se encontró su carpeta de configuración."
  2. Validar nombre (`validar_nombre_perfil`), que exista
     `perfiles_dir / archivo`, y que el perfil sea válido: Plano (sin filtros)
     o con al menos un filtro activo (`PerfilParseado`). Errores →
     `codigo="validacion"` con mensaje claro.
  3. Leer `config.txt` actual; si no existe → `codigo="error"`, mensaje "No se
     encontró config.txt de Equalizer APO en <ruta>".
  4. Aviso externo: si `estado.hash_config` existe y `sha256(config_actual)`
     es distinto y `forzar=False` → `codigo="requiere_confirmacion"`,
     `datos={"motivo": "config_modificado"}`, mensaje de la especificación.
  5. Guardar `backups\config_original.txt` si no existe (bytes actuales).
  6. Guardar respaldo con fecha (helper `crear_respaldo(rutas, bytes)`),
     reteniendo como máximo 50 archivos `config_*.txt` en `backups\` (no tocar
     `config_original.txt` ni `backups\usados\`).
  7. Escribir `config.txt` con `b"Include: wzswitch\\" + archivo.encode("ascii") + b"\n"`
     (temporal en `config_dir` + `os.replace`).
  8. Actualizar estado: `hash_config`, `perfil_activo=archivo`,
     `ultimo_perfil` si no es Plano, `eq_encendido = archivo != "Plano.txt"`.
  9. Devolver `resultado_ok` con `datos={"archivo": archivo, "respaldo": ...}`.
  - `PermissionError` → `codigo="error"` con el mensaje de permisos de la
    especificación.
- `deshacer(rutas, forzar=False) -> Resultado` según ESPECIFICACIÓN 5.3:
  respaldo con fecha más reciente (orden por nombre, solo `config_*.txt` en
  `backups\`), moverlo a `usados\`, restaurar bytes en `config.txt` con
  escritura atómica, actualizar `hash_config` y deducir `perfil_activo`,
  `eq_encendido` y `ultimo_perfil`. Aviso externo con `forzar`. Si no hay
  respaldos → `codigo="no_encontrado"` o `"ok"` con mensaje "No hay cambios
  para deshacer" (elegí y documentá; la UI debe mostrar el mensaje).
- `leer_include(config_bytes) -> str | None`: devuelve el nombre si el
  contenido es exactamente `Include: wzswitch\<archivo>.txt` (con o sin salto
  final), si no `None`.

### `importar.py`

`importar_perfil(rutas, ruta_origen, modelo=None, preamp="preguntar") -> Resultado`
según ESPECIFICACIÓN 4 y 3.2:

- `preamp` ∈ `{"preguntar", "aceptar", "mantener"}`.
- Validaciones: archivo existente, `.txt` no obligatorio pero recomendado
  (aceptar cualquier archivo de texto; destino siempre `.txt`), tamaño ≤ 2 MB,
  decodificación (`utf-8-sig` → `cp1252`), parser:
  - `directivas_desconocidas` → `validacion` con primera línea.
  - sin ningún filtro activo válido → `validacion`.
  - líneas de filtro inválidas: advertencia (no bloquea si hay al menos uno
    válido).
  - filtrar tipos no considerados para preamp → advertencia.
- Calcular `evaluar_preamp`. Si hay `propuesta` y `preamp == "preguntar"`:
  devolver `codigo="requiere_confirmacion"`,
  `datos={"motivo": "preamp", "propuesta": ..., "preamp_actual": ...,
  "pico_db": ..., "necesario": ..., "advertencias": [...],
  "archivo_sugerido": ...}`. No copiar nada todavía.
- Si `preamp == "aceptar"` y hay `propuesta`: transformar el texto con
  `aplicar_preamp_al_texto` antes de escribir.
- Nombre destino: `nombre_seguro(Path(ruta_origen).name)`; si existe, sufijo
  ` (2)`, ` (3)`, … antes de `.txt`. Nunca sobrescribir.
- Escribir UTF-8 sin BOM, `\n`. Agregar al catálogo: `nombre` = stem del
  archivo original (sin sufijo de colisión), `categoria="Importado"`,
  `origen="importado"`, `modelo = modelo.strip() or None`,
  `importado_en = sello_tiempo_iso()`.
- Devolver `datos={"archivo": destino, "nombre": ..., "propuesta_aplicada":
  bool, "advertencias": [...]}`. **No aplicar** el perfil (eso lo decide quien
  llama; la CLI tiene `--aplicar`).

### `eliminar.py`

`eliminar_perfil(rutas, archivo, forzar=False) -> Resultado` según
ESPECIFICACIÓN 6:

- Validar nombre; buscar en catálogo sincronizado. Si no está → `no_encontrado`.
- Si `origen != "importado"` → `validacion` con "Los perfiles incluidos no se
  eliminan."
- Si es el activo o `ultimo_perfil` (o `eq_encendido` y `perfil_activo ==
  archivo`): primero `aplicar_include(rutas, "Plano.txt", forzar=forzar)`.
  Si devuelve `requiere_confirmacion` → devolverlo tal cual sin borrar nada.
  Si falla → devolver error sin borrar.
- Mover el archivo a `papelera\<sello>_<archivo>` con `shutil.move` (crear la
  carpeta; evitar colisiones). Si el archivo ya no está en disco, seguir: es
  éxito.
- Quitar del catálogo; si `ultimo_perfil == archivo` → `"Plano.txt"`. Guardar.
- Devolver `resultado_ok` con `datos={"archivo": archivo, "estaba_activo":
  bool, "papelera": ruta|None}`.

### `dispositivos.py`

- `es_estado_activo(device_state: int) -> bool`: `device_state == 1`.
- `formatear_nombre_salida(conexion, dispositivo) -> str`: `"Conexión (Dispositivo)"`,
  con las variantes de ESPECIFICACIÓN 7.1.
- `listar_salidas() -> list[Salida]`: lee el registro
  `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render`
  (vista 64 bits), arma nombre y guid, detecta APO activo por `FxProperties`
  (CLSID PRE `{EACD2258-FCAC-4FF4-B36D-419E924A6D79}` / POST
  `{EC1CC9CE-FAED-4822-828A-82A81A6F018F}` en los valores `,1 ,2 ,5 ,6 ,7` de
  `{d04e05a6-594b-4fb6-a80d-01af5eed7d1d}`) y marca `es_predeterminada`
  consultando la salida predeterminada real (COM o PowerShell embebido).
  Puede fallar el predeterminado: en ese caso `es_predeterminada=False` y no
  romper la lista.
- `aplicar_salida(guid) -> Resultado`: usar `IPolicyConfig::SetDefaultEndpoint`
  para roles 0 (consola) y 1 (multimedia), no rol 2. Implementación libre:
  `ctypes`/COM o script PowerShell embebido (sin archivos externos, compatible
  con Windows PowerShell 5.1). Debe funcionar sin administrador. Mensaje claro
  si falla.
- Pruebas unitarias SOLO de las funciones puras (`es_estado_activo`,
  `formatear_nombre_salida`, lectura de nombre de FxProperties sobre datos
  simulados). **No ejecutar `aplicar_salida` en pruebas.**

### `servicio.py`

Fachada única; la CLI (y luego la UI) solo llaman a esto:

```python
obtener_estado(rutas) -> dict          # solo lectura, no siembra ni escribe
listar_perfiles(rutas) -> Resultado    # datos["perfiles"], datos["aviso"] opcional
aplicar_perfil(rutas, archivo, forzar=False) -> Resultado
importar_perfil(rutas, ruta_origen, modelo=None, preamp="preguntar") -> Resultado
eliminar_perfil(rutas, archivo, forzar=False) -> Resultado
deshacer(rutas, forzar=False) -> Resultado
listar_salidas(rutas) -> Resultado     # datos["salidas"] (dicts), datos["salida_actual"]
elegir_salida(rutas, guid) -> Resultado
encender_eq(rutas, forzar=False) -> Resultado
apagar_eq(rutas, forzar=False) -> Resultado
alternar_eq(rutas, forzar=False) -> Resultado
siguiente_perfil(rutas, forzar=False) -> Resultado
```

- `listar_perfiles` marca en cada perfil `activo` (`archivo ==
  estado.perfil_activo`) y `es_ultimo` (`archivo == estado.ultimo_perfil`), y
  agrega al `Resultado.datos` el estado del EQ.
- `encender_eq`: elige `ultimo_perfil` si existe en disco, no es Plano y es
  válido; si no, `Juego.txt`; si no existe, el primer perfil con filtros
  disponible. Aplica con `forzar`.
- `apagar_eq`: si ya está apagado, devolver ok sin escribir; si no, aplicar
  `Plano.txt`.
- `alternar_eq`: apagar si `eq_encendido`; si no, encender.
- `siguiente_perfil`: recorre la lista de perfiles con filtros (excluye Plano
  y perfiles sin filtros activos) en el orden de la lista; aplica el siguiente
  al activo (si el activo es Plano o no está en la lista, el primero).
- `obtener_estado` arma un dict con: `apo` (de `detectar_apo()`), `rutas`
  relevantes, `perfil_activo`, `ultimo_perfil`, `eq_encendido`,
  `respaldos_disponibles` (cantidad), `salida` guardada, `salidas` (lista) y
  `avisos` si algo falla (nunca lanza por un dispositivo).
- `listar_salidas` no modifica nada. `elegir_salida`: valida que el guid esté
  en `listar_salidas`, llama a `aplicar_salida(guid)` y, si ok, guarda
  `estado.salida = {"guid": ..., "nombre": ...}`.

### `cli.py`

- `argparse` con subcomandos: `estado`, `perfiles listar`, `perfiles aplicar`,
  `perfiles importar`, `perfiles eliminar`, `deshacer`, `salidas listar`,
  `salidas usar`. Globales: `--config-dir`, `--data-dir`, `--json`, `--debug`.
  Soporta `--forzar` donde corresponde (`aplicar`, `eliminar`, `deshacer`).
  En `perfiles importar`: `ruta`, `--modelo`, `--preamp
  {preguntar,aceptar,mantener}` (por defecto `preguntar`), `--aplicar`.
- Mapeo de códigos a salida: `ok`→0, `requiere_confirmacion`→2,
  `no_encontrado`→3, `validacion`→4, `error`→1.
- Salida humana legible en español; con `--json`, un único objeto JSON a
  stdout con `{"ok": ..., "codigo": ..., "mensaje": ..., "datos": ...}`
  (aunque falle; el código de salida se mantiene). Los errores de argparse
  usan el comportamiento normal (código 2).
- `perfiles importar --aplicar`: primero importa; si sale bien, llama a
  `aplicar_perfil`; si la aplicación pide confirmación, informa que el perfil
  quedó importado pero no aplicado (código 2, `datos["importado"]=True`).
- `salidas usar <guid>`: llama a `elegir_salida` (cambia la salida real del
  sistema; solo para uso manual).
- `--config-dir`/`--data-dir` se pasan a `resolver_rutas(...)`.

## Pruebas exigidas

Todas con `pytest`, usando `tmp_path`. Creá un fixture `rutas_tmp` que arme
una carpeta de configuración temporal con un `config.txt` inicial (por
ejemplo `# config original\n`) y una carpeta de datos temporal, y devuelva
`Rutas` (sin tocar el registro). Fixtures de texto en `pruebas\datos\`:
`autoeq_valido.txt`, `sin_preamp.txt`, `invalido_sin_filtros.txt`,
`invalido_directiva.txt`, `con_preamp_insuficiente.txt`.

Mínimo:

- **Parser** (`test_parser.py`): AutoEq con `Filter 1: ON PK Fc ...`;
  `Filter: ON ...`; minúsculas; sin `ON`; `OFF`; comentarios al final de
  línea; `Preamp` con coma; líneas inválidas con número de línea; directivas
  desconocidas; `Fc`/`Q` fuera de rango; archivo vacío.
- **Preamp** (`test_preamp.py`): los casos de ESPECIFICACIÓN 3.2 y además:
  - `PK` +6 @ 1k Q 1.41 → `necesario == -6.0`, `propuesta == -6.0` si falta.
  - dos +3 @ 1k → `-6.0` (no `-3.0`).
  - +4 @ 100 y +4 @ 10k → `-4.0` (no `-8.0`).
  - solo cortes → `necesario is None`.
  - actual `-2.0` vs necesario `-6.0` → propone `-6.0`, motivo `"insuficiente"`.
  - actual `-8.0` vs necesario `-6.0` → `propuesta is None`.
  - actual `-8.0` sin pico positivo → sin propuesta.
  - filtros `OFF` no cuentan.
  - `aplicar_preamp_al_texto`: inserta al inicio si falta; reemplaza si
    existe; conserva filtros y comentarios.
  - tras aplicar la propuesta, `pico + propuesta <= 0.05` en toda la grilla
    (podés exponer una función que devuelva la respuesta combinada).
  - `LS` y `HS`: un `LS` +6 dB a 100 Hz Q 0.7 y un `HS` +6 dB a 4000 Hz Q 0.7
    dan un pico combinado > 0 y el preamp lo compensa (verificá con la grilla
    que después del preamp no supera +0.05 dB). No hace falta un valor exacto.
- **Incluidos** (`test_perfiles_incluidos.py`): se siembran los 6; cada uno
  parsea con las ganancias exactas de la tabla y Q 1.41; `Juego` tiene 10
  filtros; `Plano` no tiene filtros; el `Preamp:` de cada uno es el necesario
  calculado; sembrar dos veces no pisa cambios (editá un archivo y volvé a
  sembrar: el cambio se conserva).
- **Catálogo** (`test_catalogo.py`): sincroniza archivos desconocidos como
  importados; quita entradas sin archivo; reconstruye si el JSON está
  corrupto; orden de la lista; no se listan subcarpetas.
- **Config** (`test_config_apo.py`):
  - aplicar escribe exactamente `Include: wzswitch\Juego.txt\n` (una línea).
  - crea `config_original.txt` una sola vez con el contenido inicial y no lo
    pisa en cambios siguientes.
  - crea un respaldo con fecha por cada cambio; respeta el máximo 50.
  - aviso externo: modificá `config.txt` a mano después de aplicar → el
    siguiente aplicar devuelve `requiere_confirmacion` y no cambia nada;
    con `forzar=True` aplica y el respaldo contiene la versión externa.
  - deshacer: aplicar A, aplicar B, deshacer → vuelve a A (config y estado);
    deshacer otra vez → vuelve al original; el respaldo usado queda en
    `usados\`; sin respaldos → mensaje claro.
  - deshacer con `config.txt` modificado por fuera → `requiere_confirmacion`;
    con `forzar=True` restaura.
  - nombre inválido (`..\x.txt`, `sub/x.txt`, `x.yaml`) → `validacion`.
  - perfil sin filtros activos → `validacion` salvo Plano.
  - `config.txt` ausente → error claro.
  - permisos: si se puede simular (monkeypatch a `os.replace`/escritura que
    lance `PermissionError`), el resultado es error con el mensaje de permisos
    y el estado no cambia.
- **Importar** (`test_importar.py`):
  - AutoEq válido sin preamp y `preamp="preguntar"` → `requiere_confirmacion`
    con `propuesta == -6.0` y **no** crea archivo.
  - con `preamp="aceptar"` → archivo creado con `Preamp: -6.0 dB` al inicio,
    filtros intactos, entrada de catálogo con `origen="importado"` y `modelo`.
  - con `preamp="mantener"` → archivo sin preamp.
  - archivo con preamp suficiente (`-8.0`) → importa directo.
  - archivo con preamp insuficiente (`-2.0` con necesario `-6.0`) → propone
    `-6.0`, motivo insuficiente.
  - nombre repetido → ` (2)`, ` (3)`; nunca sobrescribe; el original queda
    intacto.
  - nombre con caracteres raros (`mi:perfil?.txt`) → saneado.
  - archivo inválido (sin filtros, directiva desconocida) → `validacion`,
    nada creado.
  - no borra ni modifica otros perfiles.
- **Eliminar** (`test_eliminar.py`):
  - incluido → `validacion`, sigue en disco.
  - importado inactivo → desaparece de la lista, archivo en `papelera\`,
    catálogo actualizado.
  - importado activo → primero aplica Plano (respaldo creado), luego lo mueve
    a papelera; estado `perfil_activo="Plano.txt"`, `eq_encendido=False`,
    `ultimo_perfil="Plano.txt"`.
  - importado activo con `config.txt` modificado por fuera → sin `forzar`
    devuelve `requiere_confirmacion` y no borra ni cambia config; con
    `forzar=True` completa todo.
  - archivo ya ausente en disco → limpia catálogo y devuelve ok.
  - nombre inválido → error/validación.
- **Dispositivos** (`test_dispositivos.py`): `es_estado_activo`,
  `formatear_nombre_salida`, detección de APO sobre un dict simulado de
  `FxProperties`. Nada de tocar el registro real.
- **Servicio / CLI** (`test_cli.py`): invocar `wzswitch.cli.main([...])` con
  `--config-dir` y `--data-dir` temporales y comprobar códigos de salida,
  `--json` y textos: `estado`, `perfiles listar`, `perfiles aplicar`,
  `perfiles importar` (código 2 sin `--preamp`, luego con `--preamp aceptar`),
  `perfiles eliminar`, `deshacer`, y `siguiente_perfil`/`alternar_eq` a nivel
  servicio. No ejecutar `salidas usar`.

## Prohibido en este paso

- Importar PySide6 desde `wzswitch` (salvo nada; la UI es Paso 2).
- Escribir en `C:\Program Files\EqualizerAPO`, en `%LocalAppData%\WZSwitch`
  real o en el registro real durante pruebas.
- Instalar APO, activar endpoints, atajos globales, bandeja.
- Tocar el script `Cambiar_APO_Sonar.ps1` o los accesos directos.
- Agregar dependencias fuera de `pytest`/`pyinstaller` (dev) y `PySide6`
  (requirements, sin usar aún).

## Prueba manual que tenés que dejar documentada (y ejecutar solo con rutas temporales)

En PowerShell, desde `D:\WZ Audio Gral`:

```powershell
$t = Join-Path $env:TEMP "wzswitch_prueba_paso1"
Remove-Item $t -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force "$t\config","$t\data" | Out-Null
Set-Content "$t\config\config.txt" "# config original" -Encoding ascii

.venv\Scripts\python.exe -m wzswitch.cli --config-dir "$t\config" --data-dir "$t\data" perfiles listar
.venv\Scripts\python.exe -m wzswitch.cli --config-dir "$t\config" --data-dir "$t\data" perfiles aplicar Juego.txt
Get-Content "$t\config\config.txt"          # debe ser: Include: wzswitch\Juego.txt
.venv\Scripts\python.exe -m wzswitch.cli --config-dir "$t\config" --data-dir "$t\data" perfiles aplicar Musica.txt
.venv\Scripts\python.exe -m wzswitch.cli --config-dir "$t\config" --data-dir "$t\data" deshacer
Get-Content "$t\config\config.txt"          # debe volver a Juego
.venv\Scripts\python.exe -m wzswitch.cli --config-dir "$t\config" --data-dir "$t\data" perfiles importar "pruebas\datos\sin_preamp.txt" --preamp aceptar --modelo "Prueba"
.venv\Scripts\python.exe -m wzswitch.cli --config-dir "$t\config" --data-dir "$t\data" perfiles listar
.venv\Scripts\python.exe -m wzswitch.cli --config-dir "$t\config" --data-dir "$t\data" perfiles eliminar "sin_preamp.txt"
.venv\Scripts\python.exe -m wzswitch.cli --config-dir "$t\config" --data-dir "$t\data" --json estado
```

No ejecutes `salidas usar` en esta prueba. Al terminar, borrá `$t`.

## Definición de terminado

- [ ] `python -m pytest -q` en verde (todas las pruebas listadas).
- [ ] La prueba manual anterior se ejecutó con el resultado esperado.
- [ ] No se tocó ninguna ruta real de APO ni el registro real (salvo lecturas).
- [ ] `wzswitch` sin `ui` no importa PySide6.
- [ ] Resumen final con lo pedido en `00-contexto-maestro.md` y **parar**.
