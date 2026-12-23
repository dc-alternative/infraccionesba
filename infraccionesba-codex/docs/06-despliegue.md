# Empaquetado y despliegue

## Alcance de esta imagen

La imagen contiene el panel de seguimiento, la sincronización de Excel desde
Drive, la validación y la importación idempotente a la cola. Incluye la biblioteca cliente de Drive y
Poppler para preparación local. Incluye el bundle local de Motion y el nuevo
contrato Excel para adjuntos de identidad en dos fotos combinadas o cuatro
fotos separadas. No ejecuta descargos en el portal ni confirma formularios.
El despliegue en Chile debe empezar como staging privado.

El panel agrupa por caso y muestra cada acta objetivo, su estado en cola y el
estado registrado por el worker. Las fases sin integración —adjuntos, portal y
evidencia— se marcan como pendientes o no iniciadas, nunca como completadas.

## Prueba local y exportación

Para cargar el panel con un caso 100% ficticio y recorrer sus estados sin
portal ni Drive, usá una base separada:

```powershell
python -m infraccionesba.panel_demo crear --work-dir var/panel-demo
$env:INFRACCIONES_DB = (Resolve-Path var/panel-demo/operacion.sqlite).Path
$env:WEB_USER = "demo"
$env:WEB_PASSWORD = "solo-para-prueba-local"
$env:INFRACCIONES_DEMO = "1"
python -m uvicorn infraccionesba.web:app --host 127.0.0.1 --port 8081
```

Abrí `http://127.0.0.1:8081/` e iniciá sesión con las credenciales de prueba.
En otra terminal, con la misma carpeta del proyecto, avanzá los estados y
actualizá la página:

```powershell
python -m infraccionesba.panel_demo avanzar --work-dir var/panel-demo --paso procesando
python -m infraccionesba.panel_demo avanzar --work-dir var/panel-demo --paso enviando
python -m infraccionesba.panel_demo avanzar --work-dir var/panel-demo --paso final
```

El estado final deliberadamente muestra una acta `PRESENTADO` y otra
`REVISAR`, para ilustrar una resolución parcial y su historial. No tiene valor
oficial y no se conecta al portal. Para empezar de cero, creá otro directorio
vacío en `var/`.

Este demo no comparte base con Docker ni con la base real. No apuntes
`INFRACCIONES_DB` de producción a `var/panel-demo/operacion.sqlite`.

En una máquina con Docker Desktop o Docker Engine, desde la carpeta del
proyecto:

```powershell
docker compose up --build -d
Invoke-WebRequest http://127.0.0.1:8080/health
docker compose ps
docker compose logs --tail 100 web
docker compose down
```

La primera prueba no necesita credenciales Drive para iniciar el panel, pero
la sincronización responderá como no disponible hasta configurar el secreto y
el ID de carpeta. Para exportar una imagen transportable ejecutá:

```powershell
.\EmpaquetarImagen.ps1
```

El script construye `infraccionesba:0.3.0`, lo guarda en
`dist/infraccionesba-0.3.0.tar` y genera su archivo SHA-256. `dist/` se excluye
de Git. Transferí el TAR, su checksum y `compose.server.yaml` por un canal
administrado. No envíes `.env` ni el JSON de cuenta de servicio junto con la
imagen.

## Carga en el servidor

En una carpeta privada del servidor, verificá el checksum y cargá la imagen:

```bash
sha256sum -c infraccionesba-0.3.0.tar.sha256
docker image load --input infraccionesba-0.3.0.tar
```

Copiá `compose.server.yaml`, creá `.env` a partir de `.env.example` y colocá
la cuenta de servicio de solo lectura en
`secrets/drive-service-account.json`. Compartí la carpeta de Drive con esa
cuenta y definí `DRIVE_FOLDER_ID`, `WEB_USER` y `WEB_PASSWORD` en `.env`.
Restringí permisos del directorio y del secreto. Iniciá y comprobá:

```bash
docker compose --file compose.server.yaml up -d
docker compose --file compose.server.yaml ps
curl --fail http://127.0.0.1:8080/health
```

El puerto se publica en loopback. Accedé por túnel SSH hasta que se configure
un proxy HTTPS autenticado. No cambies a `0.0.0.0` ni expongas Basic Auth sin
HTTPS, usuarios/roles y controles adicionales.

## Persistencia y actualización

SQLite y la evidencia se guardan en el volumen nombrado `operacion`, con la
base en `/data/operacion.sqlite` y los PDF en `/data/evidencia`. Antes de actualizar,
respaldá ese volumen y conservá el TAR de la versión anterior. Cargá el nuevo
TAR, actualizá la etiqueta en `compose.server.yaml` si cambia la versión y
recreá el servicio. No ejecutes `docker compose down -v` en un entorno con
datos, porque elimina el volumen.

La Torre de Control ofrece «Sincronizar y validar Excel», que actualiza todos
los XLSX de la carpeta compartida e importa las filas válidas a la cola. La
operación es idempotente. Los cambios en filas ya importadas quedan bloqueados
para revisión y los Excel inválidos aparecen como revisión. `DRIVE_SYNC_AT`
permite programar esta sincronización diaria en hora argentina con formato
`HH:MM`. El ejemplo de servidor queda en `02:00`, se puede cambiar en `.env`.
La programación sincroniza e importa datos. No ejecuta presentaciones en el
portal. La aplicación todavía no descarga adjuntos por sus referencias de
Drive ni conecta un worker del portal a la cola, por lo que no se deben
programar descargos automáticos con esta versión.

La carpeta compartida debe tener Excel con los datos y referencias esperados.
El secreto de Drive usa acceso de lectura. Debe compartirse la carpeta con la
cuenta de servicio y completarse `DRIVE_FOLDER_ID` antes de sincronizar.
El estado saludable del contenedor solo acredita que responde `/health`, no
que Drive o el portal estén disponibles.

## Staging interno en Cachy

El 23/12/2026 se construyó `infraccionesba:0.3.0` en Cachy con el Dockerfile
del proyecto y se levantó el Compose aislado `infraccionesba-staging`. El
servicio queda publicado solo en `127.0.0.1:8080`, con volumen propio,
autenticación de prueba y sin configurar Drive. La base de staging contiene
los resúmenes de `CASO2-AF536FS` y `HTB392-PILOTO`. El primero está PRESENTADO.
El segundo queda BLOQUEADO/REVISAR porque el acta observada no coincide con la
acta objetivo.

Al crear esos resúmenes se omitió la carpeta de evidencia. Por ese motivo la
torre inicialmente mostró el PDF de AF536FS como pendiente. El 23/12 se copió
al volumen de staging solo el PDF de respaldo y el manifiesto mínimo de ese
comprobante, sin DNI ni cédula. El SHA-256 coincidió con el archivo original
(`5200f68d80186b62d58dfa0f0c94f933865df382874cb48804c676050a4aaea5`). El
verificador del panel dentro del contenedor lo reconoce como GENERADO. No se
transfirieron capturas del portal ni documentos fuente de identidad.

La revisión visual y la tarjeta de comprobante se incorporaron en el commit
`4828e00`, que se publicó en `main` y se reconstruyó en Cachy. El contenedor
quedó saludable, `/health` respondió `200`, la aplicación mostró AF536FS como
PRESENTADO con PDF GENERADO y HTB392 como REVISAR. El botón del PDF se probó
desde Chrome y terminó la descarga del archivo de 331 KB. La suite local pasó
con 109 pruebas. Esto cubre build del recurso Motion, verificación del PDF,
descarga autenticada y render del panel. No valida sincronización Drive,
descarga de adjuntos referenciados ni presentación en el portal.
Para verlo desde el equipo operador, usar un túnel SSH local y abrir
`http://127.0.0.1:18080/`:

```bash
ssh -N -L 18080:127.0.0.1:8080 cachyclaw-ts
```

## Validación pendiente

El script `EmpaquetarImagen.ps1` valida que el motor responda y que la
arquitectura exportada coincida con `-Platform` (`linux/amd64` por defecto,
o `linux/arm64`). Después genera el TAR y su SHA-256. Este entorno de desarrollo
no tiene Docker CLI ni un motor accesible, así que aquí no se pudo construir,
cargar ni arrancar la imagen. Antes de considerar desplegado el servicio hay
que ejecutar el smoke test local anterior y luego el del servidor. La imagen
tampoco representa una automatización productiva de presentación de descargos.
