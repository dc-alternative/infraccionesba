# Empaquetado y despliegue

## Alcance de esta imagen

La imagen contiene el panel de seguimiento, la sincronización manual de Excel
desde Drive y la cola validada. Incluye la biblioteca cliente de Drive y
Poppler para preparación local. No ejecuta descargos en el portal, no carga
documentos ni confirma formularios. El despliegue en Chile debe empezar como
staging privado.

El panel agrupa por caso y muestra cada acta objetivo, su estado en cola y el
estado registrado por el worker. Las fases sin integración —adjuntos, portal y
evidencia— se marcan como pendientes o no iniciadas, nunca como completadas.

## Prueba local y exportación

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

El script construye `infraccionesba:0.1.0`, lo guarda en
`dist/infraccionesba-0.1.0.tar` y genera su archivo SHA-256. `dist/` se excluye
de Git. Transferí el TAR, su checksum y `compose.server.yaml` por un canal
administrado. No envíes `.env` ni el JSON de cuenta de servicio junto con la
imagen.

## Carga en el servidor

En una carpeta privada del servidor, verificá el checksum y cargá la imagen:

```bash
sha256sum -c infraccionesba-0.1.0.tar.sha256
docker image load --input infraccionesba-0.1.0.tar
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

SQLite se guarda en el volumen nombrado `operacion`. Antes de actualizar,
respaldá ese volumen y conservá el TAR de la versión anterior. Cargá el nuevo
TAR, actualizá la etiqueta en `compose.server.yaml` si cambia la versión y
recreá el servicio. No ejecutes `docker compose down -v` en un entorno con
datos, porque elimina el volumen.

El panel es de seguimiento. Una sincronización valida Excel y agrega filas a
la cola, pero todavía no descarga los adjuntos referenciados ni procesa casos.
El estado saludable del contenedor solo acredita que responde `/health`, no
que Drive o el portal estén disponibles.

## Validación pendiente

Este entorno de desarrollo no tiene Docker, así que aquí no se pudo construir,
cargar ni arrancar la imagen. Antes de considerar desplegado el servicio hay
que ejecutar el smoke test local anterior y luego el del servidor. La imagen
tampoco representa una automatización productiva de presentación de descargos.
