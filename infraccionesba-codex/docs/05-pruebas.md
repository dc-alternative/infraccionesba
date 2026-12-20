# Pruebas y recuperación del simulador

Ejecutá los comandos desde `infraccionesba-codex`. Usá datos ficticios en
`var/`, que Git excluye. El simulador no necesita credenciales ni red.

## Pruebas automáticas

Con el paquete instalado, ejecutá `python -m unittest discover -s tests -v`.
Si Python está aislado y ya tiene openpyxl, podés cargar el código local así

```powershell
python -B -c "import sys,unittest;sys.path.insert(0,'src');unittest.main(module=None,argv=['test','discover','-s','tests','-v'])"
```

## Prueba manual de reinicio

Elegí una carpeta nueva para cada ensayo independiente. Las dos ejecuciones
de esta prueba deben compartir carpeta y base SQLite.

```powershell
python ejecutar.py generar --work-dir var/control
python ejecutar.py aprobar --work-dir var/control
python ejecutar.py simular --work-dir var/control
python ejecutar.py simular --work-dir var/control
```

La primera ejecución debe informar 68 envíos virtuales para 70 casos.
Dos casos quedan fuera del envío y uno de los intentos termina en timeout.
La segunda debe informar cero envíos nuevos. En ambas, verificá las 140 filas
de datos de `resultados.xlsx` y los 133 HTML en `evidencia/`.

| Caso | Escenario | Estado esperado por acta |
| --- | --- | --- |
| DEMO-002 | Sin autorización | Dos BLOQUEADO |
| DEMO-003 | Actas no elegibles | Dos REVISAR |
| DEMO-004 | Respuesta incierta | Dos REVISAR |
| DEMO-005 | Confirmación parcial | Una PRESENTADO y una REVISAR |
| Otros 66 casos | Confirmación completa | 132 PRESENTADO |

## Cómo interpretar el resultado

`estado_registrado` muestra el estado de SQLite para la combinación de caso
y acta, o BLOQUEADO si no hay registro. `control_actual` explica la ejecución
más reciente. Al repetir, ACTA_REGISTRADA_NO_REENVIAR conserva el estado previo.
La tabla `historial` registra las transiciones de las actas reservadas.
Los bloqueos previos a la reserva solo aparecen en el informe de la ejecución.

## Diagnóstico

- **APROBACION_NO_COINCIDE**. En otro lote, modificá el motivo de DEMO-001
  después de aprobar y antes de simular. Las dos actas deben quedar bloqueadas.
  La aprobación se guarda en un JSON local y solo detecta cambios si ese archivo
  se mantiene íntegro. Falta autenticar al aprobador para uso real.
- **ERROR_ARCHIVO**. Recuperá el acceso de escritura a la carpeta de evidencia
  y repetí `simular` con la misma base. Los HTML se reconstruyen a partir del
  estado guardado. No son comprobantes del portal.
- **Excel abierto**. Cerrá el archivo de resultados y repetí `simular`.
  Cada ejecución reemplaza el informe. Guardá una copia si necesitás comparar.
- **Envío incierto**. Conservá la base y revisá el caso. Borrar la base elimina
  la protección contra duplicados. La consulta al portal para resolver un
  resultado incierto sigue pendiente.
