@echo off
setlocal
cd /d "%~dp0backend"

if not exist ".venv\Scripts\python.exe" (
  echo Creando el entorno de Python...
  py -m venv .venv 2>nul || python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" goto sin_python

echo Revisando dependencias...
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || goto error

if not exist ".env" copy ".env.example" ".env" >nul
".venv\Scripts\python.exe" seed.py --demo || goto error

echo.
echo Sistema listo en http://localhost:8000
echo Usuarios: admin, tecnico, analista, consulta. Las claves estan en backend\.env
echo Para detenerlo cierra esta ventana o pulsa Ctrl+C.
echo.
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8000"
".venv\Scripts\python.exe" -m uvicorn app.main:app
goto fin

:sin_python
echo No se encontro Python. Instalalo desde https://www.python.org/downloads/
echo y marca la casilla "Add python.exe to PATH".
goto fin

:error
echo Ocurrio un error. Revisa el mensaje de arriba.

:fin
pause
