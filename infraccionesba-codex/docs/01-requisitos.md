# Especificación funcional

## Objetivo y actores
El gestor/abogado matriculado administra cerca de 70 casos diarios y elige qué infracciones presentar. El sistema ejecuta únicamente las presentaciones expresamente autorizadas, conserva evidencia y actualiza resultados. No redacta ni decide la estrategia legal.

## Relevamiento del video (2:30)
| Intervalo aprox. | Observado |
| --- | --- |
| 00:12–00:37 | Navegación y autenticación RENAPER: número de documento, número de trámite y sexo. |
| 00:37–01:08 | Mi Web / Mis Infracciones; selección de cuatro actas; sección Descargos. |
| 01:12–01:17 | Pantalla Ingresar Descargo y selector de motivo. |
| 01:21–01:40 | Adjunta varios archivos (se ven documentos/imágenes); no se pudo confirmar formato obligatorio de cada uno. |
| 01:41–01:48 | Posible confirmación tras el envío. Falta verificar el mensaje exacto y el estado por acta en una sesión autorizada. |
| 01:55–02:25 | Imprimir la página del portal, elegir Guardar como PDF, nombrar archivo y guardar. Es el PDF de resultado mostrado en el video. No se ve una descarga separada de acuse. |

No se observa CAPTCHA en los fotogramas inspeccionados. El audio no se pudo analizar. El material muestra como respaldo el PDF de la página impresa, sin una descarga separada de acuse. La E2E debe verificar que la impresión se haga sobre la página posterior a la confirmación y que refleje el estado por acta. Confirmar rótulos exactos con DOM real.

## Casos de uso
| ID | Caso | Resultado esperado |
| --- | --- | --- |
| CU01 | Obtener Excel de Drive | Versión identificada y lote local temporal. |
| CU02 | Validar entrada | ID único, datos, actas, motivo, autorización y adjuntos disponibles. |
| CU03 | Autenticar | Sesión aislada del cliente mediante canal habilitado. |
| CU04 | Consultar infracciones | Actas encontradas y estados leídos. |
| CU05 | Seleccionar actas | Coincidencia exacta con dominio e IDs autorizados, sin extras. |
| CU06 | Completar descargo | Motivo exacto aprobado; agrupamiento permitido. |
| CU07 | Adjuntar documentación | Todos los archivos esperados, carga completa comprobada. |
| CU08 | Presentar | Confirmación previa, registro de intento antes del clic. |
| CU09 | Verificar | Estado por acta observado tras confirmar. |
| CU10 | Generar respaldo | PDF guardado desde la página del portal posterior a la confirmación. |
| CU11 | Subir respaldo a Drive | Archivo privado y enlace registrado. |
| CU12 | Actualizar Excel | Estado por caso/acta, timestamp, evidencia y error sanitizado. |
| CU13 | Gestionar errores | Revisión, recuperación segura y reintentos sin duplicados. |

## Flujo principal
1. Leer casos aprobados y pendientes del archivo de entrada.
2. Validar datos y documentos, crear registro persistente.
3. Iniciar sesión y verificar que la identidad consultada corresponda al caso autorizado.
4. Consultar todas las páginas requeridas y buscar cada ID exacto con su patente.
5. Si todas las actas son elegibles, preparar motivo y adjuntos. Verificar la selección previa al envío.
6. Confirmar una sola vez y volver a consultar estados individuales.
7. Guardar evidencia del estado observado. Subirla a Drive y completar Excel.
8. Si una etapa posterior a la presentación falla, recuperar solo la etapa faltante, nunca volver a presentar a ciegas.

## Excepciones
- Datos faltantes, acta inexistente, duplicada o patente distinta: detener caso; no enviar.
- Acta ya presentada: no reenviar; distinguir estado existente de presentación propia.
- Actas parcialmente elegibles: revisión humana; no presentar subconjunto sin aprobación.
- Credenciales inválidas, desafío de acceso o sesión vencida: revisión o reautenticación controlada mediante canal permitido.
- Error de carga o archivo faltante: detener antes de confirmar.
- Timeout o caída después de confirmar: estado incierto; reconciliación manual/consulta antes de nuevo intento.
- Confirmación parcial: revisar por acta, preservar evidencia.
- Fallo de PDF o Drive luego de verificar: recuperar respaldo sin repetir presentación.
- Excel modificado concurrentemente: conservar resultados en DB, reconciliar versión antes de publicar.

## Fuera de alcance
CABA, pagos, resolución legal automática, generación por IA, bypass de CAPTCHA, interfaz web en v1, decisiones jurídicas.
