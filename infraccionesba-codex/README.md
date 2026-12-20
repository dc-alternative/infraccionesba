# Automatización de descargos — InfraccionesBA

Alcance inicial en Provincia de Buenos Aires. El objetivo es procesar 70 casos diarios desde Drive.
La versión actual permite ensayar ese volumen localmente con datos ficticios.

## Portal real en Windows

Abrí `AbrirPortal.cmd` o ejecutá `python ejecutar.py portal`. Requiere Microsoft
Edge, openpyxl y Playwright. Para instalar las dependencias en otro equipo
desde esta carpeta usá `python -m pip install -e ".[integrations]"`.

Se abre una sesión temporal de Edge. El programa sigue el enlace Mi Web de
https://infraccionesba.gba.gob.ar/ y selecciona RENAPER en sso.gba.gob.ar.
Verificá que el formulario esté en https://sso-renaper.gba.gob.ar/ antes de
ingresar datos de una cuenta autorizada. Si aparece un aviso o desafío,
revisalo manualmente. Cerrá Edge al terminar.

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

Revisá el resultado en Edge. Ante un desafío o una respuesta incierta,
resolvelo en la ventana abierta. No hay reintentos automáticos ni verificación
de acceso exitoso. La consulta de actas y la presentación siguen siendo manuales.

## Prueba local en Windows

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
- Adaptadores reales de portal y Drive pendientes de implementar. **No envía descargos reales.**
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
