# InfraccionesBA

Simulador local del flujo de descargos de la Provincia de Buenos Aires.
Trabaja con datos ficticios. La integración con el portal y Drive está pendiente.

Desde la raíz del repositorio, con Python 3.11 o superior y pip disponibles,
ejecutá en PowerShell

```powershell
Set-Location .\infraccionesba-codex
python -m pip install -e .
python ejecutar.py generar
python ejecutar.py aprobar
python ejecutar.py simular
```

En Windows también podés abrir [Probar.cmd](infraccionesba-codex/Probar.cmd)
después de instalar las dependencias. Abrí `var/lote/resultados.xlsx` dentro
de la carpeta del proyecto. Cerralo antes de repetir la simulación.

- [Guía de uso](infraccionesba-codex/README.md)
- [Pruebas, diagnóstico y recuperación](infraccionesba-codex/docs/05-pruebas.md)
- [Requisitos](infraccionesba-codex/docs/01-requisitos.md)
- [Arquitectura propuesta](infraccionesba-codex/docs/02-arquitectura.md)
- [Trabajo pendiente](infraccionesba-codex/docs/03-backlog.md)
