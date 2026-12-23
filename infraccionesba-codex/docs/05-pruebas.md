# Pruebas y recuperación del simulador

Ejecutá los comandos desde `infraccionesba-codex`. Usá datos ficticios en
`var/`, que Git excluye. El simulador no necesita credenciales ni red.

## Pruebas automáticas

Con el paquete instalado, ejecutá `python -m unittest discover -s tests -v`.
Si Python está aislado y ya tiene openpyxl, podés cargar el código local así

```powershell
python -B -c "import sys,unittest;sys.path.insert(0,'src');unittest.main(module=None,argv=['test','discover','-s','tests','-v'])"
```

## Cobertura de flujos de entrada y preparación

Las pruebas automatizadas cubren lectura del contrato de producción, conteo
de actas y suma de deuda objetivo, bloqueo de adjuntos/campos incompletos,
deduplicación y bloqueo ante cambios o retiro de actas en una fuente ya
importada. También hay fixtures Drive para paginación, archivo dentro/fuera de
la carpeta autorizada, descarga atómica, sincronización idempotente y errores
del panel con/sin autenticación. Los ensayos sintéticos del ciclo de archivos
convierten un PDF de dos páginas, mantienen intactos los originales y verifican
huellas y roles de los archivos. La vista por caso agrupa actas, fases y
transiciones. `panel_demo` permite recorrer PROCESANDO, ENVIANDO y un final
parcial de ejemplo en una SQLite aislada.

El importador también prueba el contrato separado `Casos`/`Adjuntos`, enlaces o
IDs de Drive, roles incompletos, fotos combinadas, cuatro caras separadas y la
exportación de una Google Sheet nativa a XLSX durante la sincronización.

La simulación local completa 70 casos y 140 actas, conserva bloqueos y estados
inciertos, genera evidencia ficticia y no duplica envíos virtuales al repetir.
No es prueba de una presentación real.

La consulta detecta la pantalla observada de constitución del Domicilio Vial Electrónico y pausa para una revisión humana. Antes de cargar documentos, la ejecución comprueba los roles y la integridad SHA-256 de todos los archivos del paquete, presenta nombres y tamaños junto con acta, dominio, cantidad de causas y deuda objetivo, y exige `CARGAR <acta>`. La instrucción pide verificar visualmente contenido, legibilidad, titular, dominio y autorización.

La conciliación de una consulta del portal queda guardada por caso. El panel
muestra dominio, cantidad de causas y deuda esperados y observados, con
resultado `COINCIDE` o `REVISAR`. Esto solo acredita la prevalidación de la
consulta, no la carga de archivos ni la presentación de un descargo.
Cuando un flujo se detiene, el manifiesto registra fase y motivo. Si el
navegador sigue disponible, guarda una captura privada del portal. La ficha del
acta muestra el motivo y ofrece la captura mediante una ruta autenticada. Si
capturar falla, el motivo se conserva y el panel lo indica. Un evento posterior
de avance o resultado oculta el diagnóstico antiguo.

## Flujos todavía no verificados de extremo a extremo

- El Excel admite el formato clásico de tres documentos, dos fotos combinadas
  de identidad o cuatro fotos separadas por documento y cara. Las dos variantes
  nuevas tienen pruebas simuladas de esquema, orden y selección múltiple. No se
  han confirmado en vivo. Un intento anterior de cinco imágenes recibió HTTP
  413 y el intento posterior no llegó a confirmarse.

- Descarga de adjuntos referenciados desde Drive y resolución de IDs a los tres
  tipos de documento. El sincronizador actual descarga el Excel, pero aún no
  descarga sus adjuntos.
- Flujo de selección/carga/envío de extremo a extremo contra el portal real.
  La consulta de solo lectura y la disponibilidad de la acción se validaron
  para AF536FS, acta 02-148-00216570-3 e importe $175.500, sin seleccionar
  el acta.
  Selección, carga múltiple, dos confirmaciones, protección contra reenvío y
  captura local tienen pruebas simuladas, pero todavía no se presentó un
  descargo desde la aplicación.
- Generación local del PDF de respaldo, validación de contenido/huella, acceso
  autenticado desde el panel y tratamiento de fallo posterior a presentación
  tienen pruebas simuladas. La E2E real todavía debe comprobar que el PDF
  captura la página de resultado posterior a la confirmación que muestra el
  video al elegir Imprimir y Guardar como PDF.
- Advertencia de pérdida del beneficio, confirmación exacta del operador y
  recuperación de una acta que ya quedó en Descargos tienen pruebas simuladas.
- Sesión y consulta de listado RENAPER se validaron con un caso real en modo
  solo lectura. Pantalla de Domicilio Vial Electrónico, formatos/límites de
  carga, señales de carga y cambios de DOM del descargo siguen pendientes.
  Playwright está
  instalado solo en `var/pydeps` para este entorno de prueba y no está incluido
  en la imagen Docker.
- Construcción y arranque de la imagen Docker. Docker no está instalado aquí.

La falta de estas pruebas impide afirmar seguridad total o preparación para
presentar trámites automáticamente. No usar un caso real como sustituto de los
ensayos simulados pendientes.

## Prueba manual de reinicio

Elegí una carpeta nueva para cada ensayo independiente. Las dos ejecuciones
de esta prueba deben compartir carpeta y base SQLite.

```powershell
python ejecutar.py generar --work-dir var/control
python ejecutar.py aprobar --work-dir var/control
python ejecutar.py simular --work-dir var/control
python ejecutar.py simular --work-dir var/control
```

La primera ejecución debe informar 68 envíos virtuales para 70 casos.
Dos casos quedan fuera del envío y uno de los intentos termina en timeout.
La segunda debe informar cero envíos nuevos. En ambas, verificá las 140 filas
de datos de `resultados.xlsx` y los 133 HTML en `evidencia/`.

| Caso | Escenario | Estado esperado por acta |
| --- | --- | --- |
| DEMO-002 | Sin autorización | Dos BLOQUEADO |
| DEMO-003 | Actas no elegibles | Dos REVISAR |
| DEMO-004 | Respuesta incierta | Dos REVISAR |
| DEMO-005 | Confirmación parcial | Una PRESENTADO y una REVISAR |
| Otros 66 casos | Confirmación completa | 132 PRESENTADO |

## Cómo interpretar el resultado

`estado_registrado` muestra el estado de SQLite para la combinación de caso
y acta, o BLOQUEADO si no hay registro. `control_actual` explica la ejecución
más reciente. Al repetir, ACTA_REGISTRADA_NO_REENVIAR conserva el estado previo.
La tabla `historial` registra las transiciones de las actas reservadas.
Los bloqueos previos a la reserva solo aparecen en el informe de la ejecución.

## Diagnóstico

- **APROBACION_NO_COINCIDE**. En otro lote, modificá el motivo de DEMO-001
  después de aprobar y antes de simular. Las dos actas deben quedar bloqueadas.
  La aprobación se guarda en un JSON local y solo detecta cambios si ese archivo
  se mantiene íntegro. Falta autenticar al aprobador para uso real.
- **ERROR_ARCHIVO**. Recuperá el acceso de escritura a la carpeta de evidencia
  y repetí `simular` con la misma base. Los HTML se reconstruyen a partir del
  estado guardado. No son comprobantes del portal.
- **Excel abierto**. Cerrá el archivo de resultados y repetí `simular`.
  Cada ejecución reemplaza el informe. Guardá una copia si necesitás comparar.
- **Envío incierto**. Conservá la base y revisá el caso. Borrar la base elimina
  la protección contra duplicados. La consulta al portal para resolver un
  resultado incierto sigue pendiente.

## Registro de prueba productiva detenida · 2026-12-22

Se ejecutó la aplicación contra un caso real en modo de preparación. La consulta
coincidió con los datos del encargo para una causa y el portal habilitó la
acción de descargo. El portal presentó su advertencia estándar de pérdida del
beneficio de pago voluntario. Se observó la advertencia y se detuvo el flujo
antes de aceptarla, cargar adjuntos o confirmar el trámite.

La pantalla del portal especificó que el descargo debe ser JPG/JPEG legible e
incluir nombre completo, firma y DNI. El archivo genérico disponible no cumple
ese requisito. No se adjuntó ningún documento ni se presentó el descargo.

El acta quedó seleccionada en el borrador “Descargos (1)”. Se intentó retirar
esa selección, pero el entorno no resolvió el dominio del portal (`ERR_NAME_NOT_RESOLVED`),
por lo que la retirada no pudo verificarse. El caso quedó persistido como
`REVISAR` en el seguimiento local. Las capturas y el manifiesto del caso se
conservan bajo `var/evidencia/`, fuera de Git. El registro local no incluye
credenciales, DNI ni número de trámite.

Antes de continuar se necesita el descargo final firmado con los campos
exigidos. También hay que comprobar el borrador del portal, porque la selección
podría seguir pendiente. No se debe repetir la selección a ciegas ni interpretar
la preparación como una presentación.

## Resultado real de AF536FS · 2026-12-22

Tras la autorización explícita del usuario se ejecutó el flujo completo con el
motivo `Genérico` y los tres documentos del caso. El DNI y la cédula tienen dos
páginas cada uno, por lo que la aplicación preparó cinco imágenes y las redujo
por debajo de 480 KB cada una. El portal mostró las tarjetas de los archivos,
pero respondió `Request Entity Too Large`. En una ejecución se alcanzaron las
dos confirmaciones del portal y la aplicación no detectó un acuse positivo.

El caso quedó en `REVISAR`. Una consulta posterior del estado falló con un error
interno de RENAPER, así que el estado de presentación no quedó confirmado. No se
debe reintentar hasta consultar el estado actual en el portal. La captura
privada `07_resultado_portal.png` conserva el formulario y el error observado.

En ese momento se implementó compresión y carga secuencial de imágenes. Esa
decisión quedó reemplazada tras revisar el video, que muestra selección
múltiple. La carga del caso no se ha validado en vivo.

## Correcciones tras revisar el video de referencia

El video muestra selección múltiple de adjuntos, motivo `Genérico`, las dos
confirmaciones del portal, vuelta al listado con estado `Descargo pendiente de
resolución` y guardado de evidencia PDF. El flujo de carga vuelve a usar una
selección múltiple, verifica el conjunto completo y detiene el caso ante el
rechazo de 500 KB o HTTP 413. La advertencia estándar solo se acepta en un caso
autorizado y cuando coincide con el texto conocido. El verificador reconoce el
estado pendiente de resolución como presentación registrada, manteniendo la
resolución legal como una etapa separada. El PDF se crea únicamente después de
verificar ese estado.

Estas correcciones tienen cobertura unitaria. No se repitió el caso AF536FS y
no se afirma una validación E2E real. Su estado de portal sigue requiriendo una
consulta de solo lectura antes de cualquier reintento.

## Verificación del 413 y preparación para reintento · 2026-12-22

La consulta de solo lectura posterior al rechazo HTTP 413 encontró el acta
AF536FS todavía en el listado, sin descargo en la pestaña de presentados y con
la acción de descargo habilitada. Por eso el envío no quedó registrado y se
puede considerar un reintento controlado después de volver a comprobar ese
estado.

Se redujo la resolución de las páginas PDF renderizadas a 1000 px y se añadió
un límite preventivo agregado de 750.000 bytes para los cinco adjuntos. El
paquete de AF536FS quedó en 657.050 bytes. Las páginas se revisaron visualmente
y mantienen legibilidad. Las 92 pruebas automatizadas pasan. Estos cambios
reducen el riesgo de otro 413, aunque solo la respuesta del portal puede
confirmar si su límite efectivo queda satisfecho.

El siguiente intento requiere otra consulta de solo lectura inmediatamente
antes del envío. El resultado del 413 anterior permanece registrado como
fallido y no debe confundirse con una presentación.

## Guardia de reintento · 2026-12-22

En el reintento, el portal volvió a mostrar la misma acta disponible y la
aplicación abrió el formulario `Genérico` con las cinco imágenes verificadas.
Antes de la primera confirmación del portal, el registro local bloqueó la
operación porque la acta seguía en `REVISAR`. No se envió el descargo en ese
intento. La captura de diagnóstico muestra el formulario con los adjuntos y
sin una confirmación final.

Se ajustó la protección para aceptar un reintento únicamente cuando el mismo
caso y todas sus actas siguen en `REVISAR`, con habilitación explícita del
llamador. El flujo productivo primero concilia la lista actual y comprueba que
la reserva es recuperable antes de cargar archivos. Los estados `ENVIANDO` y
`PRESENTADO`, y las actas pertenecientes a otro caso, siguen bloqueados. Las
94 pruebas automatizadas pasan. La nueva ruta aún requiere su comprobación
E2E en el portal.

## Resultado E2E de AF536FS · 2026-12-22

La aplicación completó las tres confirmaciones del flujo. El portal mostró el
acuse «Su descargo fue debidamente presentado». El verificador anterior buscó
la fila del acta en el listado, que ya no estaba tras la presentación, y dejó
el resultado en `REVISAR`. Se corrigió la verificación para reconocer ese
acuse explícito y se añadió una prueba automatizada. La suite completa pasó
con 95 pruebas.

El estado local se reconcilió a `PRESENTADO` a partir del acuse visible y se
generó `AF536FS_02-148-00216570-3_175500.00.pdf` usando la captura real del resultado. La evidencia
privada permanece bajo `var/evidencia/` y está excluida de Git porque contiene
documentación personal. No se debe volver a enviar esta acta.
