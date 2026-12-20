# InfraccionesBA

Acceso al portal real y simulador local de descargos de la Provincia de Buenos Aires.
En Windows, [AbrirPortal.cmd](infraccionesba-codex/AbrirPortal.cmd) abre Edge
y navega hasta RENAPER. Para iniciar sesión desde una fila autorizada,
arrastrá la planilla sobre [PortalExcel.cmd](infraccionesba-codex/PortalExcel.cmd)
e ingresá el ID del caso.
La aplicación consulta las actas visibles en Mi Web y abre un informe local.
Quedan pendientes la paginación, la integración con Drive y los descargos reales.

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
