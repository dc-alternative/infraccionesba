# Arquitectura propuesta

```mermaid
flowchart LR
  G[Drive: Excel y documentos] --> W[Worker Python]
  W <--> DB[(SQLite)]
  W --> P[Playwright / Chromium]
  P <--> B[InfraccionesBA / RENAPER]
  W --> E[Drive: evidencia y resultados]
```

Un contenedor Linux en servidor propio en Chile, un worker inicialmente serial, intervalo configurable (p. ej. 60 s), volumen persistente y lock de ejecución. No exponer servicio público en v1. Verificar conectividad real desde Chile y condiciones de uso/autorización del acceso. El código permanece en infraestructura bajo control del desarrollador.

## Componentes
- Ingesta: Drive API, descarga de .xlsx y adjuntos por ID; identidad y revisión del archivo.
- Excel: OpenPyXL; preservar ceros iniciales usando celdas de texto; no sobrescribir cambios concurrentes. Propuesta: archivo de resultados separado o actualización pactada de columnas.
- Worker: coordina validaciones, portal, reconciliación, evidencia y resultados.
- Portal: Playwright con navegador nuevo/contexto independiente por cliente, timeouts explícitos, selectores semánticos verificados, sin guardar sesión ni datos en logs.
- Persistencia: SQLite con transacciones y clave única por acta (y jurisdicción en futuras versiones); registrar intentos; el caso puede contener varias actas.
- Evidencia: tras verificar el estado presentado, Chromium genera un PDF A4 local con la captura completa y los datos operativos mínimos, siguiendo la impresión y guardado como PDF que muestra el video. Se valida con SHA-256 y se ofrece desde el panel autenticado. La E2E debe comprobar que la captura corresponde a la página posterior a la confirmación. Evitar usar nombre, DNI o número de trámite en los nombres de archivo.
- Drive: cuenta de servicio o OAuth con mínimo acceso a carpeta autorizada. Guardar secretos fuera de imagen/Git. Definir política de retención, acceso del gestor y tratamiento de documentos personales antes de producción.
- Observabilidad: conteos de estados, latencias, errores por código y ID interno; no guardar secretos ni PII en logs.

## Contrato de entrada (pestañas Casos y Adjuntos)
Una fila = un caso agrupable para una misma persona/patente.
| Columna | Tipo y ejemplo sintético |
| --- | --- |
| id_caso | Texto: CASE-001 |
| patente | Texto: AA000AA |
| dni | Texto: 00000000 |
| numero_tramite | Texto: 00000000000 |
| sexo | Texto: F/M/X según documento; confirmar opciones reales |
| actas | Texto separado por ; (ACTA-01;ACTA-02) |
| causas_esperadas_portal | Texto numérico: 2 |
| deuda_objetivo | Texto ARS: 175500.00 |
| autorizado | SI / NO; aprobación de presentación para la fila concreta |

La cantidad objetivo se deriva de `actas` y el motivo se fija como `DESCARGO_GENERICO`.
En `Adjuntos`, una fila por documento con `id_caso`, `rol` y `drive_file_id`.
El rol define si es DESCARGO, DNI, cédula, una cara específica o una foto
combinada. El demo admite referencias ficticias; la integración real debe verificar
vigencia, contenido/tamaño, asociaciones y disponibilidad de todos los documentos.
Si cambia una fila aprobada, invalidar aprobación o exigir nueva aprobación.

El contrato admite tres PDFs/documentos históricos, un descargo más dos fotos
combinadas, o un descargo más cuatro fotos separadas. La app verifica orden,
roles, integridad y tamaño preventivo. La aceptación del paquete de cinco
archivos en el portal real aún requiere comprobación supervisada.

## Salida propuesta
id_caso, acta, estado, fecha_hora, codigo_error, enlace_pdf, id_confirmacion (si el portal lo provee). Una fila por acta en el resultado. No duplicar credenciales personales en resultados.

## Estados
PENDIENTE → PROCESANDO → ENVIANDO → PRESENTADO
- REVISAR: requiere reconciliación, selección no elegible, resultado ambiguo o estado previo detectado.
- ERROR: falla demostrablemente anterior al envío; reintento solo según política explícita.
- BLOQUEADO: sin autorización o datos inválidos (validación de entrada).
- PRESENTADO significa verificación de recepción/presentación, NO aprobación jurídica.
- Evidencia es dimensión separada: PENDIENTE, ARCHIVADA, ERROR. El envío no se repite para solucionar un error de archivo.
- El starter persiste estados por acta. Tras interrupción en PROCESANDO/ENVIANDO conserva el bloqueo y exige reconciliación; los mecanismos de recuperación y archivo real son tareas siguientes.

Para producción, persistir el fingerprint de entrada aprobada y el identificador de revisión; asegurar exclusión mutua, reconciliación, histórico y backups. No dejar secretos en SQLite; guardar solamente IDs operativos de caso y acta, y estados; restringir el acceso a la base.

## Capacidad
70 casos/día no justifica paralelismo de entrada. Medir duración por caso; usar ejecución serial, detener lote ante cambios estructurales y aumentar concurrencia solo si el portal lo permite y la capacidad lo exige.
