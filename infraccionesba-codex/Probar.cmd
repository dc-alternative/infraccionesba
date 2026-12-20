@echo off
cd /d "%~dp0"
if exist var\lote\aprobacion.json goto simular
if exist var\lote goto pendiente
python ejecutar.py generar || goto fin
python ejecutar.py aprobar || goto fin
:simular
python ejecutar.py simular || goto fin
echo Abrir var\lote\resultados.xlsx para ver el detalle.
goto fin
:pendiente
echo Hay un lote sin aprobar. Revisa los datos y usa python ejecutar.py aprobar.
:fin
pause
