@echo off
setlocal
cd /d "%~dp0"
where az >nul 2>nul || (echo Azure CLI is required for your existing Foundry deployment. & exit /b 1)
call az account show --output none 2>nul
if errorlevel 1 call az login --output none
if errorlevel 1 exit /b 1
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if errorlevel 1 exit /b 1
set "MEAL_PY=.venv\Scripts\python.exe"
"%MEAL_PY%" -m pip install -r requirements.txt -r requirements-foundry.txt
if errorlevel 1 exit /b 1
if exist ".env" goto launch
if not defined FOUNDRY_PROJECT_ENDPOINT set /p "FOUNDRY_PROJECT_ENDPOINT=Existing Foundry project endpoint: "
if not defined MEALSHIELD_MODEL_DEPLOYMENT set /p "MEALSHIELD_MODEL_DEPLOYMENT=Existing model deployment name: "
set "MEALSHIELD_FOUNDRY_MODE=model"
:launch
echo In Foundry lab select Three-role assistance workflow. Run only when ready to use the deployment allowance.
"%MEAL_PY%" -m streamlit run app.py
exit /b %errorlevel%
