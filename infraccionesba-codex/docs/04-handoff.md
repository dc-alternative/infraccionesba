# Prompt para continuar con Codex

Lee AGENTS.md, README.md y los documentos de requisitos, arquitectura y backlog. Ejecuta las pruebas actuales y el demo antes de cambiar código.

El proyecto automatiza el flujo de descargos de InfraccionesBA para un gestor matriculado, a partir de un Excel y adjuntos en Drive. Corre en un Docker Linux en servidor propio. El objetivo es procesar unos 70 casos diarios y guardar evidencia y resultados por acta, sin duplicar presentaciones.

Implementa por fases el backlog. Empezá por P0 y por el adaptador Playwright en modo solo lectura con una cuenta de prueba autorizada. Antes de construir selectores, pedí el acceso o HTML/fixtures anonimizados que falten. No inventes detalles del portal. No envíes descargos reales en pruebas. Preservá el aislamiento de sesiones y evitá registrar credenciales. Mantené la solución sencilla y determinística, sin IA. Explicá qué queda pendiente y agregá pruebas para cada cambio.
