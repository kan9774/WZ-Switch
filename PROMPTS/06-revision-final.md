# Prompt 06 — Revisión final (opcional, después del Paso 5)

Usalo solo si querés una pasada de control antes de dar el proyecto por
terminado. No agrega funciones nuevas: compara lo hecho contra
`ESPECIFICACION.md` y corrige únicamente lo que falte o no cumpla.

## Misión

Auditar el proyecto completo en `D:\WZ Audio Gral` contra
`ESPECIFICACION.md` (secciones 0 a 13) y contra los criterios de aceptación
finales (sección 13), corrigiendo solo desviaciones reales.

Antes de empezar: leé `PROMPTS\00-contexto-maestro.md` y `ESPECIFICACION.md`
completos. Revisá todos los archivos de `wzswitch\`, `pruebas\`, `scripts\`,
`README.md`, `LICENCIA.txt` y `vendor\`.

## Lista de control (marcá cada punto con evidencia: archivo y línea)

### Alcance

- [ ] No hay Sonar, ni detección de Sonar, ni cambio de salida a Sonar en el código.
- [ ] No se tocó ni se menciona en el código el script viejo
      `Cambiar_APO_Sonar.ps1` ni los accesos directos del escritorio.
- [ ] No hay edición de curvas, audio 3D, micrófono ni chat de voz.
- [ ] No se copió código de WZ Audio.

### Lógica y datos

- [ ] `config.txt` se escribe con una sola línea `Include: wzswitch\<archivo>.txt`.
- [ ] Los perfiles viven en `<config de APO>\wzswitch\`.
- [ ] Los 6 incluidos existen con los nombres visibles y ganancias de la tabla;
      `Q 1.41`; `Preamp:` calculado; `Plano` sin filtros; nunca se sobrescriben
      ni se borran.
- [ ] Importar acepta APO/AutoEq con al menos un `Filter:` activo válido,
      rechaza directivas desconocidas, nunca pisa perfiles existentes.
- [ ] El preamp se calcula por la respuesta combinada (no por suma de
      ganancias), se redondea hacia abajo a 0.1 dB y solo se propone si falta
      o es insuficiente.
- [ ] Eliminar solo funciona con importados, pide confirmación, mueve a
      `papelera\` (nunca borra) y si estaba activo aplica Plano primero.
- [ ] Deshacer restaura el respaldo con fecha más reciente, lo mueve a
      `usados\`, no crea un respaldo nuevo y no consume `config_original.txt`.
- [ ] Aviso de modificación externa compara SHA-256 contra `hash_config` y
      aparece en toda acción que escriba `config.txt`.
- [ ] Respaldos: `config_original.txt` una vez; con fecha antes de cada
      cambio; máximo 50.
- [ ] Endpoints activos (`DeviceState == 1`), nombre real, APO activo según
      `FxProperties`, salida predeterminada real.

### Interfaz y atajos

- [ ] Ventana única, tema oscuro, acento `#ff5a36`, textos en español claro,
      una línea de estado, tarjetas aplicables con un clic.
- [ ] Primera vez: asistente real (un solo UAC), progreso, errores claros,
      salida si falla; botón Configurar / Instalar y activar EQ / Activar EQ
      aquí / Abrir selector de dispositivos según corresponda.
- [ ] `Ctrl+Alt+A`, `Ctrl+Alt+B`, `Ctrl+Alt+N` registrados y liberados al
      cerrar.

### Instalación y empaquetado

- [ ] `configurar_sistema` no escribe `config.txt` ni `estado.json`; el proceso
      normal aplica `Juego` y marca `primer_uso_completo`.
- [ ] Si ya hay APO 1.4.2 y la salida ya tiene APO activo, no se reinstala ni
      se reescribe la activación.
- [ ] `WZSwitch.exe` arranca sin Python y encuentra recursos, QSS, ícono,
      instalador y licencia.
- [ ] `README.md` incluye todos los puntos de la sección 12 de la
      especificación (en especial SmartScreen y cómo dejar todo como estaba).

## Pruebas

- [ ] `.venv\Scripts\python.exe -m pytest -q` en verde.
- [ ] Si algo falla, corregilo con una prueba que lo cubra.
- [ ] Verificá que no queden `TODO`, restos de depuración ni prints de trazas
      en la UI.

## Cómo entregar

- Tabla breve: punto de la lista, estado (`cumple` / `corregido` /
  `pendiente de prueba manual`), evidencia (archivo o comando).
- Si corregiste algo: qué cambió y qué prueba lo cubre.
- Ejecutá `pytest` y un build final si tocaste código de empaquetado.
- **Pará ahí** y esperá confirmación del usuario.
