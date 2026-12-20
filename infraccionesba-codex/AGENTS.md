# Instrucciones del proyecto para Codex

- Leer README y docs antes de implementar.
- Objetivo: automatizar descargos de InfraccionesBA, no CABA.
- Python; Playwright/Chromium; OpenPyXL; Drive API; SQLite; Docker Linux.
- Mantener el flujo determinístico. No agregar IA, Redis, microservicios ni infraestructura innecesaria.
- No inventar selectores, endpoints, estados o reglas del portal; verificar en sesión autorizada. No intentar eludir desafíos de acceso: pasar el caso a revisión humana.
- No ejecutar envíos reales durante desarrollo o pruebas. Usar fixtures ficticios; modo simulado por defecto. Para un envío real, exigir aprobación explícita del caso y habilitación de producción.
- No loguear DNI, número de trámite, nombres, cookies, tokens, documentos o capturas sensibles. No guardar credenciales en Git. Aislar contextos por cliente. Acceso mínimo a Drive.
- Nunca emitir descargo para un acta no incluida en la selección aprobada; comprobar dominio, IDs exactos y disponibilidad.
- Persistir inmediatamente antes de enviar. Si hay incertidumbre tras el clic, verificar estado antes de cualquier reintento; nunca repetir a ciegas.
- Distinguir presentación verificada, resolución legal y evidencia archivada. Un PDF impreso no equivale a aprobación del descargo.
- Mantener pruebas unitarias y de adapters mediante fixtures; evitar dependencia de un sitio real en CI.
- Documentar supuestos, errores y decisiones en docs. Priorizar cambios pequeños y comprobables.
