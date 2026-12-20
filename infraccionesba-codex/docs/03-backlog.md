# Backlog (orden recomendado)

## P0 — relevamiento y contrato
- [ ] Obtener Excel real anonimizado, motivo exacto y adjuntos requeridos.
- [ ] Confirmar autorización explícita, requisitos de acceso y tratamiento/retención de datos.
- [ ] Probar manualmente un caso autorizado; comprobar acceso desde Chile.
- [ ] Mapear DOM login, sexo, listado/paginación, acción de descargo por acta, agrupamiento, carga, confirmación, estados y página imprimible.
- [ ] Definir política de varios casos del mismo titular y actas ya presentadas.
- [ ] Confirmar si existe comprobante oficial, además de la impresión del video.

## P1 — MVP
- [x] Contratos de dominio, ingesta de Excel, worker simulado, persistencia, pruebas base.
- [x] Ensayo local de 70 casos con catálogo ficticio, control de cambios de fila y adjuntos, historial, exportación y recuperación de respaldos HTML.
- [x] Consulta real de una página en Mi Web desde Excel con Playwright e informe local.
- [ ] Verificar identidad de sesión, listado vacío, paginación, otros estados y elegibilidad por acta.
- [x] Adaptador de lectura de Excel desde Drive con sincronización manual en panel e historial idempotente.
- [ ] Configurar y validar el adaptador con la carpeta y cuenta de servicio productivas.
- [ ] Descargar adjuntos referenciados por cada fila y colocar los casos validados en una cola.
- [ ] Validar documentos reales y snapshot/hash de la aprobación.
- [x] Implementar preparación local de PDF/JPEG en orden y control de integridad antes de seleccionar el acta.
- [x] Panel local de seguimiento de solo lectura y Compose con base SQLite persistente.
- [x] Probar orden, integridad y conversión de adjuntos con fixtures sintéticos.
- [ ] Verificar motivo, formatos, límites y carga múltiple en el formulario autorizado. Conectar el control de archivos y verificar cada carga antes de cualquier envío.
- [ ] Preparación de descargo con selección exacta, dry-run y mock de envío.
- [ ] Envío explícitamente habilitado con autorización por caso, estados por acta y reconciliación.
- [ ] Generar PDF real y subirlo; persistir fase de evidencia.
- [ ] Exportar resultados por acta y recuperar actualizaciones tras conflicto de Excel.
- [ ] Worker periódico, lock, proxy HTTPS, secrets, healthcheck y límites.
- [ ] Añadir autenticación/roles al panel antes de exponerlo fuera de localhost.

## P2 — robustez
- [ ] Pruebas e2e en fixtures y cuenta autorizada.
- [ ] Reintentos limitados exclusivamente en operaciones seguras; alertas y revisión manual.
- [ ] Recuperación tras caídas y reconciliación de ENVIANDO; nunca reintento ciego.
- [ ] Backups, política de retención, auditoría y métricas.
- [ ] Piloto supervisado; medir tasa de éxito, tiempo por caso, errores y duplicados.

## Criterios de aceptación críticos
- CA01: fila inválida/no aprobada no produce actividad de envío.
- CA02: dos IDs seleccionados coinciden exactamente con patente; una tercera acta queda intacta.
- CA03: acta inexistente, patente errónea o estado no elegible bloquean el caso.
- CA04: segundo procesamiento de la misma acta no genera segunda presentación.
- CA05: timeout posterior al clic detiene el caso; no lo reenvía.
- CA06: confirmación del portal sin PDF deja presentación verificada y evidencia pendiente, no reenvía.
- CA07: confirmación parcial mantiene estados individualizados y requiere revisión.
- CA08: PDF muestra la evidencia real, se archiva en carpeta privada y se enlaza en el resultado.
- CA09: reinicio conserva estados; las credenciales y documentos no aparecen en logs.
- CA10: procesar lote de 70 casos con portal mock sin duplicados y con resultados trazables.
