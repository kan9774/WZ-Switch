# Prompt 03 — Paso 3: Importar, Editar, Eliminar importados y Deshacer (UI)

## Misión

Conectar en la interfaz todo lo que ya existe en la lógica del Paso 1:
`Importar…` (con propuesta de preamp y modelo de audífonos), `Editar`,
`Eliminar` (solo perfiles importados, con confirmación y papelera) y
`Deshacer`; arrastrar y soltar `.txt`; menú contextual en tarjetas importadas;
y el manejo uniforme del aviso de "otro programa modificó config.txt" en todas
las acciones que escriben `config.txt` (tarjetas, interruptor, atajos, aplicar
al importar, eliminar activo, deshacer).

Antes de empezar: leé `PROMPTS\00-contexto-maestro.md`, `ESPECIFICACION.md`
(secciones 3.2, 4, 5.3, 6, 8.4, 10) y revisá `wzswitch\ui\ventana.py` del Paso
2. La UI sigue sin tocar archivos/registro: todo por `wzswitch.servicio`.

## Entregables

- `wzswitch\importar.py` y `wzswitch\servicio.py`: agregar una función de
  **previsualización** (ver abajo) sin romper la CLI existente.
- `wzswitch\ui\dialogos.py` (nuevo): diálogos reutilizables.
- `wzswitch\ui\ventana.py`: conectar acciones, drag & drop, menú contextual,
  estados de botones y refresco.
- `wzswitch\ui\widgets.py`: `TarjetaPerfil` con señal de menú contextual.
- `wzswitch\ui\estilos.qss`: estilos de los diálogos nuevos (si hace falta).
- `pruebas\test_ui_acciones.py` (nuevo) y ajustes en `test_ui_humo.py`.
- Si encontrás un error de lógica de los pasos anteriores, corregilo y agregá
  la prueba correspondiente; no cambies comportamientos ya especificados.

## 1. Lógica: previsualizar importación

En `importar.py` agregá:

```python
previsualizar_importacion(rutas, ruta_origen) -> Resultado
```

- Hace todas las validaciones de `importar_perfil` (archivo, tamaño,
  decodificación, parser, al menos un filtro activo válido, directivas
  desconocidas) **sin copiar ni escribir nada**.
- Calcula `evaluar_preamp` y devuelve `ok=True` con
  `datos={"nombre_original": stem, "propuesta": float|None, "preamp_actual":
  float|None, "pico_db": float, "necesario": float|None, "motivo": str|None,
  "filtros_validos": int, "advertencias": [...], "archivo_sugerido":
  nombre_seguro(...)}`.
- Si hay error de validación, devuelve `codigo="validacion"` con el mismo
  mensaje que usaría `importar_perfil` (reutilizá el código interno, no lo
  dupliques).
- `servicio.previsualizar_importacion(rutas, ruta_origen) -> Resultado`.
- `importar_perfil` se mantiene igual (sigue revalidando todo al copiar).
- Pruebas nuevas en `test_importar.py`: previsualizar no crea archivos ni
  modifica catálogo/estado; devuelve propuesta/necesario correctos; archivo
  inválido devuelve validación.

## 2. Diálogos (`ui/dialogos.py`)

Todos con el tema oscuro (hereda del QSS), textos en español claro, botón
principal a la derecha, sin íconos de pregunta horribles (usá `QMessageBox`
con `setIcon(Información/Warning)` o diálogos propios equivalentes).

### `DialogoImportar(QDialog)`

Se abre con el resultado de `previsualizar_importacion` ya exitoso y el nombre
del archivo original:

- Título: `Importar perfil`.
- Muestra: nombre del archivo, `N filtros válidos` y, si hay advertencias, una
  lista corta en ámbar ("Se ignoraron N líneas no válidas", "Se ignoran
  filtros que no son PK/LS/HS para el ajuste de volumen").
- Campo `¿Para qué audífonos es? (opcional)` — `QLineEdit` precargado con el
  nombre del archivo sin extensión; el usuario lo puede borrar o cambiar.
  Texto de ayuda chico: "Se muestra en la tarjeta del perfil".
- Sección de volumen (solo si `propuesta is not None`):
  - Título `Ajuste de volumen (preamp)`.
  - Explicación: "Tus filtros suben algunas frecuencias. Para que no
    distorsione, el volumen general debería bajar a **-X.X dB**." (mostrar
    también el preamp actual si existe: "Ahora tiene -Y.Y dB, que no alcanza.").
  - Dos radios: `Aplicar el ajuste recomendado (Preamp: -X.X dB)` (marcado) y
    `Dejarlo como está (puede distorsionar)`.
  - Si `propuesta is None`: una línea chica "El volumen (preamp) ya está
    bien." o "Este perfil no necesita ajuste de volumen." según
    `preamp_actual`.
- Botones: `Importar` (principal, por defecto) y `Cancelar`.
- Resultados expuestos: `modelo: str` (vacío → `None`), `aplicar_preamp: bool`
  (`True` si eligió el recomendado; si no hay propuesta da igual, se pasa
  `"mantener"`).
- No importa nada por sí mismo; solo devuelve los datos.

### `DialogoErrorImportacion(QMessageBox)` o helper

Helper `mostrar_error_importacion(parent, mensaje)` con título
`No se pudo importar el perfil`, texto claro del servicio (sin trazas).

### `confirmar_modificacion_externa(parent, mensaje) -> bool`

`QMessageBox` con título `Otro programa cambió config.txt`, texto = mensaje del
servicio, botones `Guardar copia y continuar` (rol aceptar, botón por defecto)
y `Cancelar` (rechazar). Devuelve True solo si el usuario acepta. Reemplazá el
diálogo provisorio que hubieras puesto en el Paso 2 para que todas las
acciones usen este mismo helper.

### `confirmar_eliminar(parent, nombre) -> bool`

Título `Eliminar perfil`; texto: "¿Eliminar el perfil «X»? Dejará de estar en
la lista. Si lo estás usando, se activa Plano. El archivo se guarda en la
papelera de WZ Switch." Botones `Eliminar` (rol destructivo/aceptar) y
`Cancelar` (por defecto Cancelar, para evitar borrar por accidente).

## 3. Flujos en `ui/ventana.py`

### 3.1 Flujo común de aplicación con aviso externo

Creá un método interno `_aplicar_con_confirmacion(archivo, mensaje_ok=None) ->
bool`:

- Llama a `servicio.aplicar_perfil(rutas, archivo)`.
- Si `codigo == "requiere_confirmacion"`: `confirmar_modificacion_externa(...)`;
  si acepta → reintentar con `forzar=True`; si no → devolver False sin
  escribir.
- Si ok → refrescar, mostrar mensaje de éxito (`Perfil «<nombre visible>»
  aplicado · Salida: <salida actual>`), devolver True.
- Si error → mostrar en línea de estado (tipo error), refrescar, devolver
  False.
- Usalo en: clic en tarjeta, switch de EQ encender/apagar, atajos
  `Ctrl+Alt+A/B/N`, y aplicar después de importar. (Para `siguiente_perfil`,
  `encender_eq`, `apagar_eq`, `alternar_eq` podés llamar primero al servicio
  y, si pide confirmación, mostrar el diálogo y reintentar la misma operación
  con `forzar=True`; cuidado de no duplicar la lógica: hacé helpers
  `_ejecutar_accion(funcion_servicio, etiqueta)`.)
- El estado del switch/botones siempre se sincroniza con `refrescar()` después
  (aunque el usuario cancele, el switch vuelve a su estado real).

### 3.2 Importar

- Botón `Importar…` (habilitado si `rutas.perfiles_dir` se puede usar; si no
  hay `config_dir` → deshabilitado con tooltip "Falta configurar el EQ"):
  abre `QFileDialog.getOpenFileName(..., "Perfiles de EQ (*.txt);;Todos los
  archivos (*)")`.
- **Arrastrar y soltar**: `setAcceptDrops(True)` en la ventana;
  `dragEnterEvent` acepta si alguna URL local termina en `.txt` (sin
  distinguir mayúsculas); `dropEvent` toma el primer `.txt` y llama al mismo
  flujo; si no hay `.txt`, muestra en la línea de estado "Soltá un archivo
  .txt de Equalizer APO o AutoEq". Resaltar el borde de la ventana mientras se
  arrastra (opcional, propiedad QSS).
- `_importar_desde(ruta: str)` (método testeable, sin diálogo de archivo):
  1. `servicio.previsualizar_importacion(rutas, ruta)`.
     - Si no ok (`validacion` u otro): `mostrar_error_importacion(...)` y
       terminar.
  2. Abrir `DialogoImportar` con los datos. Si cancela: terminar sin cambios.
  3. Llamar a `servicio.importar_perfil(rutas, ruta, modelo=modelo,
     preamp="aceptar" if aplicar_preamp else "mantener")`.
     - Si devuelve `requiere_confirmacion` por preamp (no debería, ya se pasó
       la decisión): tratarlo como error y mostrar mensaje.
     - Si no ok: `mostrar_error_importacion(...)`; refrescar; terminar.
  4. Refrescar. Mostrar en la línea de estado `Perfil «<nombre>» importado`.
  5. Preguntar con `QMessageBox` (título `Perfil importado`, texto "¿Aplicar
     «X» ahora?", botones `Aplicar` (por defecto) / `No ahora`). Si acepta →
     `_aplicar_con_confirmacion(archivo_importado)`.
- El archivo importado queda como tarjeta nueva (refresco) y seleccionado si
  se aplicó.

### 3.3 Editar

- `Editar` habilitado si hay perfil activo (seleccionado) y el archivo existe.
- Al pulsar: abre `perfiles_dir / archivo` en el Bloc de notas:
  `QProcess.startDetached("notepad.exe", [str(ruta)])`; si no se pudo lanzar,
  intentar `os.startfile(str(ruta))`; si falla, mensaje de error en la línea
  de estado. Mostrar `Se abrió «X» en el Bloc de notas. Guardá y APO lo aplica
  solo.` (tipo info/ok). No modificar `config.txt` ni pedir confirmación.
- También desde el menú contextual de la tarjeta.

### 3.4 Eliminar (solo importados)

- `Eliminar` habilitado solo si el perfil activo/actual tiene
  `origen == "importado"` (el servicio igual lo rechaza si es incluido).
- Flujo `_eliminar_perfil(archivo)` (testeable):
  1. `confirmar_eliminar(parent, nombre visible)`; si cancela, nada.
  2. `servicio.eliminar_perfil(rutas, archivo)`.
     - `requiere_confirmacion` (porque es el activo y `config.txt` fue
       modificado por fuera) → `confirmar_modificacion_externa(...)`; si
       acepta → reintentar `eliminar_perfil(rutas, archivo, forzar=True)`; si
       no → refrescar y terminar.
     - Si ok: refrescar; mensaje `Perfil «X» eliminado` (si
       `estaba_activo`: `Perfil «X» eliminado. Se activó Plano.`).
     - Si error: mostrar en línea de estado; refrescar.
- **Menú contextual** en `TarjetaPerfil` (clic derecho): `Editar` siempre;
  `Eliminar` solo si el perfil es importado. El clic derecho no debe aplicar el
  perfil; el menú actúa sobre el archivo de esa tarjeta. Implementalo con
  `contextMenuEvent` o `customContextMenuRequested` en `TarjetaPerfil`,
  emitiendo `menu_contextual(archivo, punto_global)` hacia la ventana.
- Un perfil incluido nunca muestra opción de eliminar. Si se intenta por
  lógica, el mensaje "Los perfiles incluidos no se eliminan." va a la línea de
  estado.

### 3.5 Deshacer

- `Deshacer` habilitado si `respaldos_disponibles > 0` (dato de
  `obtener_estado()`/`listar_perfiles`; verificalo en `refrescar`).
- Flujo `_deshacer()`:
  1. `servicio.deshacer(rutas)`; si `requiere_confirmacion` →
     `confirmar_modificacion_externa` → reintentar con `forzar=True` o
     cancelar.
  2. Si ok: refrescar; mensaje según el estado restaurado: si
     `perfil_activo` es un perfil conocido → `Se restauró «<nombre>»`; si es
     None → `Se restauró la configuración anterior`; si no hay respaldos,
     mostrar el mensaje del servicio (no debería estar habilitado).
  3. Si error: mensaje en rojo.

### 3.6 Botones y refresco

- `refrescar()` ahora calcula y aplica:
  - `btnImportar`: habilitado si hay `config_dir`/perfiles dir;
  - `btnEditar`: habilitado si `perfil_activo` existe en disco;
  - `btnEliminar`: habilitado si el perfil activo es importado;
  - `btnDeshacer`: habilitado si `respaldos_disponibles > 0`;
  - tooltips útiles ("Abrir el perfil en el Bloc de notas", "Eliminar este
    perfil importado", "Volver a la configuración anterior", etc.).
- Sin selección (perfil activo None por configuración ajena): Editar y
  Eliminar deshabilitados; se puede elegir otra tarjeta para aplicar.
- Mantené los `objectName` (`btnImportar`, `btnEditar`, `btnEliminar`,
  `btnDeshacer`, `lineaEstado`) para las pruebas.

## Pruebas (`test_ui_acciones.py` y ajustes)

Con `QT_QPA_PLATFORM=offscreen` y `Rutas` temporales (config + data), ventana
sin atajos globales (parámetro ya previsto):

1. Botones habilitados según estado: con Juego activo → `Importar` y `Editar`
   y `Deshacer` (si hay respaldo) habilitados, `Eliminar` deshabilitado. Con
   un importado activo → `Eliminar` habilitado.
2. Flujo de importación en UI sin diálogos interactivos: parchear
   `DialogoImportar.exec`/`resultado()` para aceptar (o separar la lógica
   como `_importar_desde` y parchear `_pedir_datos_importacion`), y
   `QMessageBox` para responder "No ahora". Verificar: archivo nuevo en
   `perfiles_dir`, tarjeta nueva, `config.txt` sin cambios. Luego con
   "Aplicar": `config.txt` con `Include: wzswitch\<nuevo>.txt`.
3. Preamp: importar un fixture con propuesta aceptada → el archivo nuevo
   contiene `Preamp: -6.0 dB` (o el valor del fixture) al inicio; con
   "mantener" → no se agrega.
4. Eliminar: importar, activar, eliminar con confirmación aceptada → archivo
   en `papelera\`, tarjeta ya no está, `config.txt` = Plano, botón Eliminar
   deshabilitado. Cancelar la confirmación → todo queda igual.
5. Deshacer desde la UI: aplicar A, aplicar B, `_deshacer()` → vuelve A y el
   botón sigue habilitado si quedan respaldos; deshacer hasta el original →
   `Deshacer` deshabilitado.
6. Aviso externo: aplicar, modificar `config.txt` a mano, llamar a
   `_aplicar_con_confirmacion` con el diálogo simulado cancelado → no cambia
   nada; aceptado → respaldo con la versión externa y aplica.
7. Menú contextual: tarjeta incluida no ofrece Eliminar; importada sí
   (podés probar el método que arma las acciones o el estado de habilitación).
8. Drag & drop: métodos auxiliares (`_archivos_txt_soltados` o similar) con
   URLs simuladas o listas de rutas; no hace falta simular el evento real.

## Prohibido en este paso

- Instalación/activación de APO, UAC, helper elevado, atajos nuevos.
- Editar curvas, visualizador de respuesta, audio, micrófono.
- Que la UI escriba archivos directamente o use `winreg`.
- Cambiar el comportamiento ya especificado de la lógica (solo corregir bugs
  reales con prueba).

## Prueba manual para el usuario

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m wzswitch --demo
```

En `--demo`:
1. `Importar…` → elegir `pruebas\datos\autoeq_valido.txt` (o `sin_preamp.txt`)
   → ver el diálogo con la propuesta de preamp y el campo de audífonos →
   aceptar → aceptar "¿Aplicar ahora?" → aparece la tarjeta.
2. Clic derecho en la tarjeta importada → `Editar` abre el Bloc de notas;
   `Eliminar` pide confirmación → aceptar → la tarjeta desaparece y el
   archivo queda en la papelera temporal.
3. Con un importado activo, eliminar → pasa a Plano.
4. Con dos cambios hechos, `Deshacer` vuelve atrás; repetir hasta agotar
   respaldos.
5. Arrastrar un `.txt` a la ventana → mismo flujo de importación.
6. En modo real: NO probar cambios sobre la configuración real todavía si no
   estás seguro; el flujo real completo se prueba en el Paso 4.

## Definición de terminado

- [ ] `python -m pytest -q` en verde (incluidas las pruebas nuevas de UI y de
      previsualización).
- [ ] Importar, Editar, Eliminar (solo importados) y Deshacer funcionan desde
      la UI y desde arrastrar/soltar, con el tema y los textos pedidos.
- [ ] Los incluidos no se pueden eliminar; los importados van a la papelera.
- [ ] El aviso de modificación externa aparece en todas las acciones que
      escriben `config.txt` y cancelar no cambia nada.
- [ ] El Paso 2 sigue funcionando en demo.
- [ ] Resumen final y **parar**.
