@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === ControlGastos (JMCM): creando JMCM_ControlGastos.exe ===

if not exist ".venv\Scripts\python.exe" (
    echo Creando el entorno de Python...
    py -m venv .venv || goto error
)

echo Instalando PyInstaller...
".venv\Scripts\python" -m pip install --quiet -r requirements.txt || goto error

echo Empaquetando (1 o 2 minutos)...
".venv\Scripts\python" -m PyInstaller --onefile --noconsole --clean --name JMCM_ControlGastos JMCM_ControlGastos.py || goto error

echo.
echo Listo: dist\JMCM_ControlGastos.exe
explorer dist
pause
exit /b 0

:error
echo.
echo Ocurrio un error. Copia el mensaje de arriba.
pause
exit /b 1
