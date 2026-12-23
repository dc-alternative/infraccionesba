# Automatización de descargos — InfraccionesBA

## Plantilla de entrada y preparación de producción

La plantilla vacía [plantilla_casos.xlsx](templates/plantilla_casos.xlsx) separa los datos en dos pestañas. `Casos` contiene 9 campos operativos. `Adjuntos` lleva una fila por archivo con el ID del caso, el rol y el ID o enlace de Drive. La cantidad objetivo de actas se deriva de `actas` y el motivo se fija en `DESCARGO_GENERICO`. El importador conserva compatibilidad con el formato anterior. La validación compara causas visibles y deuda. La guía de Drive, evidencia y doble confirmación está en [Preparación de Drive y caso real](docs/04-preparacion-drive-y-caso.md). La descarga y asociación de adjuntos de Drive al flujo del portal siguen pendientes. El flujo del portal aún requiere validación supervisada de extremo a extremo.

Alcance inicial en Provincia de Buenos Aires. El objetivo es procesar 70 casos diarios desde Drive.
La versión actual permite ensayar ese volumen localmente con datos ficticios.
El código del portal ya incluye consulta, selección de acta, preparación y
verificación del paquete documental, dos barreras y comprobación posterior. La carga
y presentación todavía no se validaron de extremo a extremo en el portal real.

## Portal real en Windows

Abrí `AbrirPortal.cmd` o ejecutá `python ejecutar.py portal`. Requiere Google
Chrome (predeterminado) o Microsoft Edge, openpyxl y Playwright. Para instalar
las dependencias en otro equipo
desde esta carpeta usá `python -m pip install -e ".[integrations]"`.

Se abre una sesión temporal de Chrome por defecto. Para usar Edge, definí
`INFRACCIONES_BROWSER_CHANNEL=msedge`. El programa sigue el enlace Mi Web de
https://infraccionesba.gba.gob.ar/ y selecciona RENAPER en sso.gba.gob.ar.
Verificá que el formulario esté en https://sso-renaper.gba.gob.ar/ antes de
ingresar datos de una cuenta autorizada. Si aparece un aviso o desafío,
revisalo manualmente. Cerrá el navegador al terminar.

### Inicio de sesión desde Excel

Arrastrá un .xlsx sobre `PortalExcel.cmd` y escribí el ID interno del caso.
El lanzador completa los campos e intenta iniciar sesión una vez. Para
revisar el formulario sin pulsar el botón, usá el primer comando.

```powershell
python ejecutar.py portal --excel "C:\datos\casos.xlsx" --caso CASO-01
python ejecutar.py portal --excel "C:\datos\casos.xlsx" --caso CASO-01 --iniciar-sesion
```

La hoja Casos requiere los nueve encabezados del [contrato](docs/02-arquitectura.md).
Para el acceso completá como texto id_caso, dni, numero_tramite, sexo y autorizado.
Los controles locales admiten DNI de 7 u 8 dígitos, trámite de 11 dígitos,
F/M/X y autorización SI. El resto puede quedar vacío para esta etapa.
Guardá el libro en una ubicación privada fuera del repositorio. El programa
confía en la autorización de la fila y no usa el JSON del simulador.

Con inicio automático, Playwright espera el regreso a Mi Web y lee el listado.
Si el total de la pestaña coincide con las actas únicas visibles, abre un informe
local en otra pestaña del navegador. Los HTML de `var/consultas/` contienen dominios,
actas e importes. Mantenelos privados. Se excluyen de Git.

La consulta admite una página con al menos un acta, causa CON DEUDA y cupón
vencido o en fecha. Si hay más páginas, campos inesperados, importes ambiguos
o fechas inválidas, la aplicación detiene la consulta sin publicar datos parciales.
Ante un desafío, revisá el navegador. El programa no reintenta el inicio de sesión.

El informe compara los IDs de actas y el dominio indicados en el Excel.
Sin selección muestra todo el listado para revisión. La coincidencia no prueba
identidad ni elegibilidad. No se marca ninguna casilla, no se genera una reserva
en SQLite y no se envía ningún descargo. Los datos de acceso reales nunca deben
usarse para ensayar el simulador.

## Preparar una sola acta en el portal

Para agregar una multa real a Descargos, completá patente y actas en la fila
autorizada. Escribí un solo identificador completo como texto, incluidos ceros y guiones.

```powershell
python ejecutar.py portal --excel "C:\datos\seleccion.xlsx" --caso CASO-01 --iniciar-sesion --preparar
```

El modo de consulta sigue disponible sin `--preparar`. Con esa opción el programa
exige Descargos (0), una fila coincidente y el enlace Agregar a descargos activo.
Lo pulsa una sola vez y comprueba acta y patente dentro de Descargos (1).
Se detiene para revisión, sin aceptar advertencias, adjuntar ni enviar. Si ocurre
un error tras el clic, comprobá la pestaña abierta antes de volver a ejecutar.
El portal observado pide JPG/JPEG legible con nombre completo, firma y DNI.
Falta confirmar los formatos que admite el control de carga.

## Preparar documentos desde el Excel

En `Casos` cargá un encargo por fila. En `Adjuntos` cargá un archivo por fila,
repitiendo `id_caso` y eligiendo un rol. Usá `DESCARGO` más cuatro filas
`DNI_FRENTE`, `DNI_DORSO`, `CEDULA_FRENTE` y `CEDULA_DORSO`. También se
admiten dos fotos combinadas o el formato histórico con `DNI` y `CEDULA`.
Pegá el ID o enlace de Drive como texto. Los archivos deben estar en la carpeta
autorizada y mantener permisos privados. El motivo genérico se completa solo.
La conexión automática que descarga esos IDs desde Drive todavía está pendiente.
Para las pruebas locales existentes, `adjuntos` sigue admitiendo nombres de
archivos en una carpeta `documentos` junto al Excel.
La preparación local no necesita navegador, credenciales válidas ni acceso a Internet.

Instalá las dependencias de Python con `python -m pip install -e .`.
Para PDF se necesitan `pdfinfo` y `pdftoppm` de Poppler en el PATH.
El Dockerfile instala poppler-utils. Desde la carpeta del proyecto ejecutá

```powershell
python ejecutar.py adjuntos --excel "C:\datos\casos.xlsx" --caso CASO-01
```

Cada ejecución genera una subcarpeta nueva en `var/adjuntos/`. El modo
predeterminado convierte cada página PDF en un JPG con 3508 píxeles en su
lado mayor y calidad 94. Copia las imágenes JPEG existentes sin recomprimir.
Para conservar también los PDF en su formato original agregá `--formato original`.
Los documentos fuente quedan intactos. Una imagen no conserva la verificación
de una firma digital del PDF. Revisá legibilidad, firma, orden y contenido.
Los archivos quedan en disco hasta que los retires. Mantené el acceso restringido.

Si usás `portal --preparar` con adjuntos, el programa prepara los archivos antes
de iniciar sesión y comprueba su integridad antes de seleccionar el acta.
El comando `adjuntos` por sí solo nunca abre el portal.
La carga automática y sus barreras están cubiertas por pruebas simuladas.
Antes de cargar, la app vuelve a verificar la integridad y los roles de los tres
archivos, muestra nombres, tamaños y hashes, y pide revisar visualmente su
contenido, legibilidad, titular, dominio, acta, importe y autorización. Para
continuar exige `CARGAR <acta>`. `--enviar` carga el conjunto de imágenes y se
detiene antes del primer botón de confirmación. La advertencia estándar sobre
pérdida del beneficio de pago voluntario se acepta automáticamente solo cuando
el caso está autorizado y el texto coincide con el aviso conocido.
`--confirmar-final` habilita el flujo completo, que pide `ENVIAR <acta>` y luego
`CONFIRMAR <acta>` en la consola. Las frases autorizan las acciones del operador,
no validan automáticamente la suficiencia jurídica de los documentos. El portal
real aún requiere una E2E para verificar límites de paquete, señales de carga y
el estado final. Los errores 413 y el límite visible de 500 KB detienen el flujo
y dejan el caso para revisión. Si aparece la constitución del
Domicilio Vial Electrónico, el programa pausa y solicita revisión humana. No
completa ni confirma ese trámite. Si el operador lo resuelve manualmente en el navegador y este
llega a Mi Web, la aplicación retoma la consulta. Si no, se detiene sin seleccionar
actas.

Después de detectar un resultado `PRESENTADO`, incluido el estado visible
`Descargo pendiente de resolución`, se genera el PDF de resultado
mostrado en el video, con la captura completa del portal, acta, dominio, estado
y fecha UTC. El panel lo ofrece con acceso autenticado y valida tamaño y SHA-256
antes de descargarlo. Si el portal confirma el envío y falla la generación del
PDF, el acta permanece presentada, el panel marca la evidencia pendiente y una
repetición no vuelve a enviar el descargo. La E2E debe comprobar el contenido
final de la página que se imprime después de la confirmación.

## Prueba local en Windows

## Servidor, panel y Google Drive

El panel FastAPI usa HTTP Basic. Compose lo publica solamente en loopback.
En el servidor prepará \`.env\` desde \`.env.example\` con clave larga y única.
Conectate mediante un túnel SSH para la primera puesta en marcha.
No lo publiques directamente en Internet. HTTPS, protección CSRF, gestión de
usuarios/roles y auditoría todavía faltan para acceso público.

Google Drive requiere la API habilitada, una cuenta de servicio y una carpeta
compartida con el correo de esa cuenta como lector. La cuenta debe ser miembro
si la carpeta está en una unidad compartida. Guardá el JSON en
\`secrets/drive-service-account.json\`, fuera de Git. Definí \`DRIVE_FOLDER_ID\`
en \`.env\`. El adaptador lista archivos y descarga XLSX/PDF/JPEG desde esa
carpeta, con soporte para unidades compartidas, límite de 50 MB y escritura
temporal. El botón autenticado del panel inicia la sincronización manual.
Los Excel descargados quedan en \`/data/inbox\` y se registran en SQLite.
La descarga es idempotente por ID, checksum y fecha. Todavía no se procesan
los Excel ni se descargan sus adjuntos referenciados.

Desde la raíz \`infraccionesba-codex\` en Linux, ejecutá
\`docker compose up --build -d\`. El contenedor corre sin root, persiste SQLite
y enlaza el puerto a localhost. Comprobá \`/health\` localmente y abrí el panel
mediante un túnel SSH. Docker no está instalado en este entorno, así que la
imagen requiere validación en el servidor.

## Panel web y Docker Compose

Instalá el proyecto y sus dependencias opcionales con
`python -m pip install -e ".[integrations]"`. Arrancá el panel local con
`uvicorn infraccionesba.web:app --host 127.0.0.1 --port 8080`.

En un servidor Linux con Docker Compose disponible, ejecutá
`docker compose up --build -d` desde la raíz del proyecto. Revisá
`http://127.0.0.1:8080/health` y abrí el panel mediante un túnel SSH.
Compose enlaza el servicio a loopback, usa SQLite persistente y corre el
contenedor sin root. El panel exige autenticación. No expongas el puerto sin
HTTPS, protección CSRF, roles y auditoría. La interfaz no inicia aún el
procesamiento de lotes.

La interfaz web se llama Torre de Control. Agrupa el seguimiento por caso,
desglosa sus actas objetivo y presenta sus marcas de tiempo en horario argentino.
Las transiciones visuales usan Motion para JavaScript, empaquetado como un
recurso local sin dependencia de CDN. La torre consulta cambios cada 12 segundos
cuando la pestaña está visible y anima estados, actas y eventos nuevos sin
recargar la página. Respeta la preferencia del navegador para reducir movimiento.
Para regenerar el recurso tras cambiar la integración, ejecutá `npm ci` y
`npm run build`. Docker incluye el archivo generado y no necesita Node en ejecución.
Las fases
de adjuntos, portal y evidencia se muestran como pendientes mientras no tengan
registro real. La imagen incluye cliente Drive y healthcheck. El procedimiento para probarla,
exportarla a un TAR con checksum y cargarla en el servidor está en
[Empaquetado y despliegue](docs/06-despliegue.md). `EmpaquetarImagen.ps1`
requiere Docker y crea la imagen `infraccionesba:0.3.0` dentro de `dist/`,
con plataforma `linux/amd64` por defecto. Este entorno no tiene Docker CLI ni
motor accesible, por lo que el TAR todavía no fue construido.

La Torre de Control permite sincronizar y validar todas las planillas Excel de
Drive, e importar sus filas válidas a la cola. En el servidor, `DRIVE_SYNC_AT`
programa ese proceso diario en hora argentina y queda en `02:00` por defecto.
Ese horario no presenta descargos. El worker de portal y la descarga de
adjuntos referenciados todavía no están integrados a la cola.

Con Python 3.11 o superior y openpyxl instalado, abrí `Probar.cmd` con doble clic.
El primer inicio crea y aprueba automáticamente un lote ficticio nuevo. Los siguientes
reutilizan la misma base. Cerrá resultados.xlsx antes de repetir.

Abrí `var/lote/resultados.xlsx` y filtrá por estado. Hay 70 casos y 140 actas.
El caso 002 carece de autorización, el 003 es inelegible, el 004 tiene respuesta incierta
y el 005 tiene confirmación parcial. Se esperan 133 actas presentadas en simulación,
5 para revisar y 2 bloqueadas. El primer procesamiento genera 68 envíos virtuales
y el segundo cero. El control actual cambia al repetir, el estado registrado se conserva.
Los HTML de evidencia son reconstrucciones de SQLite sin valor oficial.

Para ensayar cambios en un lote independiente, ejecutá desde esta carpeta

```powershell
python ejecutar.py generar --work-dir var/prueba2
# Revisá casos.xlsx, documentos y portal.csv antes de aprobar.
python ejecutar.py aprobar --work-dir var/prueba2
python ejecutar.py simular --work-dir var/prueba2
```

Usá únicamente datos ficticios. La columna adjuntos recibe nombres de archivos de
documentos separados por punto y coma. Usá texto literal y SI o NO. Las fórmulas,
listas incompletas y actas repetidas invalidan el lote. La aprobación local guarda
una huella SHA-256 de cada fila normalizada con SI y del contenido de sus archivos.
Una modificación posterior bloquea el caso. El JSON local no autentica al aprobador.
Para otra prueba desde cero elegí una carpeta nueva. Conservá la base del ensayo
para verificar duplicados. El catálogo portal.csv es independiente del Excel.

## Estado actual
- Especificación funcional, arquitectura, contrato de datos, backlog y criterios de aceptación.
- Núcleo Python, control persistente de estados, validación de Excel, ejecución simulada y pruebas unitarias.
- Panel, lectura de Excel/Drive, consulta del portal y flujo de descargo implementados. La carga y presentación reales siguen pendientes de validación de extremo a extremo.
- El video fue analizado visualmente; no se analizó el audio ni se inspeccionó el DOM real. No se incluyen credenciales, identificadores reales ni el video.

## Empezar con Codex
1. Descomprimir el ZIP y abrir la carpeta en Codex.
2. Pedirle que lea `AGENTS.md` y `docs/` antes de modificar el código.
3. Ejecutar las pruebas y el demo.
4. Continuar por el backlog, empezando por el relevamiento del portal con una cuenta/caso autorizado de prueba.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e .
python -m unittest discover -s tests -v
python -m infraccionesba demo --work-dir ./var/demo
```

También se puede ejecutar el demo con Docker:

```bash
docker build -t infraccionesba-demo .
docker run --rm -v "$(pwd)/var:/app/var" infraccionesba-demo
```

El demo genera un Excel ficticio, procesa un caso con un portal simulado y guarda el estado en SQLite. No imprime datos personales ni se conecta a la web. Para producción: agregar adaptadores, probar con casos autorizados y habilitar envíos de manera explícita.

## Referencias
- [Especificación funcional](docs/01-requisitos.md)
- [Arquitectura y datos](docs/02-arquitectura.md)
- [Backlog y aceptación](docs/03-backlog.md)
- [Handoff para Codex](docs/04-handoff.md)
- [Pruebas, diagnóstico y recuperación](docs/05-pruebas.md)
