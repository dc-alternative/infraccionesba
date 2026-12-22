# Preparación de Drive, Excel y evidencias

## Estado del material revisado

La carpeta indicada para el contexto contiene un `Contexto_funcional.txt` vacío. La carpeta del caso real contiene tres imágenes JPEG. No se encontró un Excel ni un PDF de descargo. No se copió ningún documento personal al repositorio y no se inició sesión ni se interactuó con el trámite.

La plantilla [plantilla_casos.xlsx](../templates/plantilla_casos.xlsx) es vacía y no contiene datos de clientes. Su contrato es la hoja `Casos` y los encabezados `id_caso`, `patente`, `dni`, `numero_tramite`, `sexo`, `actas`, `motivo`, `adjuntos`, `autorizado`. El lector busca encabezados dentro de las primeras 20 filas. En esta plantilla están en la fila 6. Los identificadores deben guardarse como texto, las listas se separan con punto y coma y se recomienda una sola acta por fila durante la prueba supervisada.

En la integración Drive prevista, `adjuntos` debe contener IDs de archivo de Drive separados por punto y coma. El preparador local existente espera nombres simples de archivo dentro de `documentos/`. La descarga y resolución de referencias Drive a archivos locales todavía falta, así que no se deben confundir ambos modos ni asumir que el ciclo Drive-adjuntos está terminado. La importación/sincronización actual de Excel tampoco hace por sí sola esa descarga.

## Estructura de carpetas recomendada en Drive

```text
InfraccionesBA/
  entrada/
    casos.xlsx
    adjuntos/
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
3. Resolver y descargar cada ID de `adjuntos` desde la carpeta permitida. Comprobar que el archivo está disponible, su tipo/tamaño permitido y su huella. Rechazar referencias ausentes o repetidas.
4. Comprobar que el conjunto incluye el escrito de descargo y los documentos identificatorios/requeridos por el procedimiento. No inferir que una foto es legible o que un documento cumple el requisito solo por su nombre.
5. Preparar los archivos en orden, sin modificar los originales. Si se convierte un PDF a imágenes, revisar visualmente todas las páginas, legibilidad, orientación, firma y correspondencia con el caso. Guardar huellas de originales y derivados.
6. Consultar el portal y reconciliar titular, patente, acta exacta y elegibilidad. Guardar evidencia de la consulta. Una coincidencia automática no reemplaza la revisión humana.
7. Abrir la acción de descargo solo para el acta aprobada. Capturar la selección y la pantalla del formulario antes de cargar.
8. Adjuntar cada documento y comprobar que el portal lo aceptó. Guardar evidencia de la lista de adjuntos.
9. Detenerse ante advertencias, ambigüedad, cambios de fila o cualquier consecuencia relevante hasta revisión humana. El código actual no implementa carga/confirmación real ni debe marcar un caso como presentado.
10. Si se completa una presentación autorizada en una etapa futura, guardar la confirmación/comprobante del portal y el PDF de evidencia por separado. Conciliar el estado y el identificador de recepción antes de informar éxito. No reintentar a ciegas ante un timeout.

## Manifiesto mínimo de evidencia

El manifiesto debe registrar solo lo necesario para auditar el procesamiento: ID interno de caso, acta, versión/huella de la fila aprobada, fecha UTC, fase, resultado, IDs de Drive de origen, hashes de originales y archivos preparados, nombres internos de evidencia, tipo de comprobante y códigos de error. Las capturas deben tener orden numerado. No guardar credenciales, cookies, número de trámite ni DNI en logs o nombres. El diseño de evidencia y la captura automática por fase aún están pendientes de implementación.

## Validación pendiente antes de usar el caso real

- Completar el archivo de contexto funcional, actualmente vacío, con requisitos de producción verificables.
- Confirmar con el responsable del caso que la autorización cubre estas pruebas, los documentos y el entorno.
- Obtener el Excel de entrada con estructura acordada y una sola fila de prueba, sin alterar los originales.
- Confirmar cuáles archivos son descargo, DNI y cédula, que estén completos/legibles y que su uso y conversión estén aprobados. No se encontró PDF de descargo en la carpeta revisada.
- Implementar descarga de adjuntos por ID de Drive, validaciones de archivos, captura/almacenamiento de evidencia y exportación de resultados.
- Verificar límites de tamaño y formato aceptado por el portal. La observación anterior encontró requisito de imagen JPEG legible con nombre, firma y DNI, pero no confirmó el flujo de adjuntar ni sus límites.
- Completar ensayo con datos ficticios y mock. Después, usar un caso real solo en un piloto supervisado, con revisión antes de cualquier envío.

Esta preparación no acredita suficiencia jurídica de los documentos ni autorización de presentación. La revisión del contenido y la decisión de continuar corresponden al responsable autorizado.
