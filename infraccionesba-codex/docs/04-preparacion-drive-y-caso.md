# Preparación de Drive, Excel y evidencias

## Estado del material revisado

La carpeta indicada para el contexto contiene un `Contexto_funcional.txt` vacío. La carpeta del caso real contiene tres imágenes JPEG. No se encontró un Excel ni un PDF de descargo. Los documentos no se copiaron al repositorio. Se abrió una sesión supervisada de solo lectura para comprobar el acceso. El portal mostró la pantalla de constitución del Domicilio Vial Electrónico antes del listado. No se seleccionó un acta, no se adjuntó documentación y no se presentó un descargo.

La plantilla [plantilla_casos.xlsx](../templates/plantilla_casos.xlsx) está vacía y no contiene datos de clientes. La pestaña `Casos` usa 9 campos: `id_caso`, `patente`, `dni`, `numero_tramite`, `sexo`, `actas`, `causas_esperadas_portal`, `deuda_objetivo` y `autorizado`. `cantidad_causas_objetivo` se deriva del número de actas. El motivo es siempre `DESCARGO_GENERICO`. Los IDs y las referencias se guardan como texto, y las listas de actas se separan con punto y coma. La deuda se expresa en ARS con punto decimal y hasta dos decimales, sin separador de miles, por ejemplo `175500.00`.

La pestaña `Adjuntos` contiene una fila por archivo con `id_caso`, `rol` y `drive_file_id`. Se admite un enlace de Drive o su ID. Para fotos separadas, cada caso debe tener `DESCARGO`, `DNI_FRENTE`, `DNI_DORSO`, `CEDULA_FRENTE` y `CEDULA_DORSO`. También se admiten dos fotos combinadas con roles `DNI_CEDULA_FRENTE` y `DNI_CEDULA_DORSO`, o el formato histórico `DESCARGO`, `DNI`, `CEDULA`. El lector valida que los roles estén completos y que no se mezclen modalidades.

La recomendación es conservar cuatro JPEG separados con el rol explícito para que cada cara se pueda revisar sin reducir los documentos en un collage. La aplicación prepara las imágenes y bloquea paquetes por encima de su límite preventivo. El portal devolvió HTTP 413 en un intento anterior de cinco archivos, así que la aceptación del paquete con cuatro fotos separadas todavía requiere validación supervisada. Si se usan las dos fotos combinadas, hay que comprobar visualmente que los cuatro lados y sus datos sigan legibles.

## Estructura de carpetas recomendada en Drive

```text
InfraccionesBA/
  entrada/
    casos.xlsx
      <archivos fuente con IDs estables de Drive>
  salida/
    resultados.xlsx
    evidencia/
      <id_caso>/<acta>/
        01_consulta_listado.png
        02_acta_seleccionada.png
        03_descargo_abierto.png
        04_adjuntos_cargados.png
        05_confirmacion_portal.png
        comprobante.pdf
        manifiesto.json
  rechazados/
```

No usar DNI, número de trámite, nombre o patente en nombres de carpeta/archivo de evidencia. Restringir permisos de las carpetas de entrada y salida a quienes operen el proceso. Definir responsable, retención, borrado y respaldo antes de subir documentación real. Las capturas y el manifiesto pueden contener información personal. Evitar capturar credenciales o pestañas ajenas.

## Secuencia de revisión para una fila

1. Sincronizar el Excel desde la carpeta de entrada y registrar archivo, ID de Drive, fecha y huella de contenido.
2. Validar que los encabezados existan, cada valor sensible sea texto, los IDs sean únicos, `autorizado` sea SI y la aprobación corresponda a la versión exacta de la fila.
3. Resolver y descargar cada `drive_file_id` de la pestaña `Adjuntos` desde la carpeta permitida. Comprobar que el archivo está disponible, su tipo/tamaño permitido y su huella. Rechazar referencias ausentes o repetidas. Esta descarga/asociación automática desde Drive sigue pendiente.
4. Comprobar que el conjunto incluye el escrito de descargo y los documentos identificatorios/requeridos por el procedimiento. No inferir que una foto es legible o que un documento cumple el requisito solo por su nombre.
5. Preparar los archivos en orden, sin modificar los originales. Si se convierte un PDF a imágenes, revisar visualmente todas las páginas, legibilidad, orientación, firma y correspondencia con el caso. Guardar huellas de originales y derivados.
6. Consultar el portal y reconciliar titular, patente, acta exacta y elegibilidad. Guardar evidencia de la consulta. Una coincidencia automática no reemplaza la revisión humana.
7. Abrir la acción de descargo solo para cada acta aprobada. Capturar selección, dominio y pantalla del formulario. Las actas fuera de la lista objetivo no se seleccionan ni reciben adjuntos.
8. Adjuntar el descargo y las imágenes de identidad en una selección múltiple. El paquete puede contener 3 archivos en el formato existente, 3 en modo combinado o 5 en modo separado por cara. Comprobar que el portal muestra todos los nombres esperados antes del primer botón de confirmación.
9. Antes del primer clic, comparar en pantalla dominio, acta(s), total seleccionado y deuda objetivo contra la fila aprobada. Capturar la revisión. Cualquier diferencia bloquea la operación.
10. Ejecutar la primera confirmación y detenerse en la segunda pantalla. Leer y verificar allí la información y advertencia. La segunda aceptación es una transición aparte y nunca debe dispararse como un clic consecutivo ciego.
11. Tras la segunda confirmación, esperar y comprobar el estado/acuse de descargo cargado. Guardar evidencia y comprobante. Si el estado es ambiguo o hay timeout, detenerse y reconciliar, sin repetir el envío.

El recorrido de Chrome implementa la selección, apertura del formulario, carga múltiple verificada y las dos barreras. `--enviar` carga y verifica el paquete definido en la planilla, pero se detiene antes del primer botón de confirmación. Para continuar se agregan `--enviar --confirmar-final`. El operador debe escribir `ENVIAR <acta>` antes de la primera barrera y `CONFIRMAR <acta>` después de que el portal muestre la segunda. Estos pasos tienen pruebas unitarias con páginas simuladas, pero todavía no se han probado de extremo a extremo con el portal.

En un acceso previo, el portal quedó en la pantalla de constitución del Domicilio Vial Electrónico. El programa detecta ese requisito, guarda una captura privada y pausa para revisión humana. No completa ni confirma el registro. Si el operador autorizado lo resuelve en el navegador, la aplicación vuelve a consultar y continúa solo al detectar Mi Web. Si la pantalla sigue igual, se detiene sin seleccionar actas. Después se verificó mediante consulta real de solo lectura un caso, con coincidencia entre encargo y listado. También se comprobó que la acción de Descargo estaba habilitada para el acta exacta, sin pulsarla ni seleccionar el acta.

Para una ejecución local supervisada, el comando se amplía por etapas:

```powershell
python -m infraccionesba portal --excel var/caso/casos.xlsx --caso CASO-INTERNO --iniciar-sesion --preparar
python -m infraccionesba portal --excel var/caso/casos.xlsx --caso CASO-INTERNO --iniciar-sesion --preparar --enviar
# Solo tras revisar todos los adjuntos configurados, ejecutar el flujo confirmado
python -m infraccionesba portal --excel var/caso/casos.xlsx --caso CASO-INTERNO --iniciar-sesion --preparar --enviar --confirmar-final
```

Antes de cargar, la aplicación vuelve a comprobar roles e integridad de todos
los archivos y muestra la acta, dominio, causas, importe, nombres, tamaños y hashes.
Solicita revisar visualmente el contenido y exige `CARGAR <acta>`. Si la frase
no coincide, no toca el selector de archivos ni reserva la acta. El primer
comando se detiene tras cargar y verificar todos los documentos. El segundo
habilita la primera confirmación con `ENVIAR <acta>` y solicita `CONFIRMAR
<acta>` ante la segunda barrera del portal. Una respuesta incorrecta en esa
segunda etapa cancela la confirmación. Las frases registran aprobación del
operador y no certifican automáticamente la suficiencia legal o visual del
contenido. Si se cierra el navegador después del primer comando, no hay envío ni
reserva de acta en SQLite.

Si el portal muestra la advertencia estándar de que un descargo rechazado
implica perder el beneficio del pago voluntario, el programa acepta ese aviso
solo si el caso está autorizado y coincide con el texto conocido. Un aviso
distinto detiene el flujo. Si la
acta ya está en Descargos por una pausa anterior, se valida y reutiliza para
evitar duplicar la selección.

La carga se realiza en una selección múltiple, como en el video de referencia.
El programa verifica que aparezcan todos los archivos y detiene el flujo si el
portal muestra el límite de 500 KB o `Request Entity Too Large`/HTTP 413. El
estado `Descargo pendiente de resolución` del acta se reconoce como constancia
de presentación, sin confundirlo con la resolución jurídica.

### Cantidad de imágenes y límite observado

La aplicación acepta el escrito más dos fotos combinadas de frente/dorso, o el
escrito más cuatro fotos separadas para DNI y cédula. Las imágenes de identidad
se deben proporcionar como JPEG y el Excel debe declarar el modo y el orden.
También sigue disponible el formato histórico de tres referencias, incluidos
documentos PDF multipágina que se convierten a imágenes.

El portal mostró `Request Entity Too Large` en un intento previo con cinco
imágenes. La carga posterior redujo el paquete a 657.050 bytes, pero una
protección de estado detuvo el siguiente intento antes de confirmar. Por eso no
hay evidencia de que cinco archivos o ese tamaño sean aceptados por el portal.
Se conservan los límites preventivos actuales y el modo de 2/4 fotos queda
implementado y probado con controles simulados. La aceptación real de cada
variante necesita verificación supervisada antes de darla por validada.

## Manifiesto mínimo de evidencia

La implementación guarda capturas ordenadas y un manifiesto con acta, fecha UTC, fase, resultado y hashes de los archivos preparados. Después de detectar `PRESENTADO`, Chromium produce un PDF con nombre `{DOMINIO}_{ACTA}_{TOTAL}.pdf`, la hora visible de Argentina, la pantalla completa y la conciliación básica, siguiendo la acción de imprimir y guardar como PDF vista en el video. El panel valida la huella y ofrece el archivo mediante autenticación. La aplicación no guarda credenciales, número de trámite ni DNI en el manifiesto. La E2E debe comprobar que la impresión final refleja el estado posterior a la confirmación.

## Validación pendiente antes de usar el caso real

- Completar el archivo de contexto funcional, actualmente vacío, con requisitos de producción verificables.
- Confirmar con el responsable del caso que la autorización cubre estas pruebas, los documentos y el entorno.
- Obtener el Excel de entrada con estructura acordada y una sola fila de prueba, sin alterar los originales.
- Confirmar cuáles archivos son descargo, DNI y cédula, que estén completos/legibles y que su uso y conversión estén aprobados. No se encontró PDF de descargo en la carpeta revisada.
- Confirmar que el conteo de causas esperado para el dominio representa el listado exacto que expone el portal, y que la deuda objetivo coincide con la suma de las actas autorizadas. El lector y el validador de consulta revisan estos dos datos cuando se completan. Después de una consulta real, el resultado se guarda sin credenciales en SQLite y el panel muestra esperado, observado y el motivo de revisión.
- Implementar descarga de adjuntos por ID de Drive y exportación de resultados.
- Verificar límites de tamaño y formato aceptado por el portal. La observación anterior encontró requisito de imagen JPEG legible con nombre, firma y DNI, pero no confirmó el flujo de adjuntar ni sus límites.
- Validar los cambios de DOM y el flujo de navegador de extremo a extremo. El siguiente ensayo debe ser supervisado, comprobar primero el listado/acta/deuda y revisar todos los adjuntos antes de cualquier confirmación.

Esta preparación no acredita suficiencia jurídica de los documentos ni autorización de presentación. La revisión del contenido y la decisión de continuar corresponden al responsable autorizado.
