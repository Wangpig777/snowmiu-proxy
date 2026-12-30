@echo off
chcp 65001 >nul
setlocal
rem 雪缪代理 SnowMiu v0.2.0 - Windows build script
rem Run from the project root (this file's folder). PyInstaller must NOT be
rem invoked from a directory containing __init__.py (pyside6_desktop rule 43);
rem sources live under src\ for exactly that reason.
cd /d "%~dp0"
echo ============================================
echo  雪缪代理 SnowMiu v0.2.0 打包
echo ============================================

where py >nul 2>nul
if %errorlevel%==0 (
  set "PY=py -3"
) else (
  set "PY=python"
)
%PY% --version
if errorlevel 1 (
  echo [错误] 没找到 Python，请先安装 Python 3.10+ 并勾选 Add to PATH。
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/4] 创建虚拟环境 .venv ...
  %PY% -m venv .venv
  if errorlevel 1 goto :fail
)
call ".venv\Scripts\activate.bat"

echo [2/4] 安装依赖 ...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :fail

echo [3/4] 运行核心逻辑单测 ...
python -m unittest discover -s tests -v
if errorlevel 1 goto :fail

echo [4/4] PyInstaller 打包（项目根目录运行，onedir）...
python -m PyInstaller --noconfirm --clean clashclone.spec
if errorlevel 1 goto :fail

rem Ship an empty core\ folder next to the exe for the Mihomo binary.
if not exist "dist\SnowMiu\core" mkdir "dist\SnowMiu\core"
copy /y "core\README.txt" "dist\SnowMiu\core\README.txt" >nul

rem Ship an empty data\ folder for the optional built-in subscription.
rem Personal package only: put the real link in
rem dist\SnowMiu\data\default-subscription.txt AFTER building; it must
rem never be committed or shipped in a public build.
if not exist "dist\SnowMiu\data" mkdir "dist\SnowMiu\data"
copy /y "data\README.txt" "dist\SnowMiu\data\README.txt" >nul

echo.
echo 打包完成：dist\SnowMiu\SnowMiu.exe
echo 下一步：把官方 Mihomo 核心改名为 mihomo.exe 放进 dist\SnowMiu\core\ ，
echo 然后双击 SnowMiu.exe，在「订阅」页粘贴订阅链接导入。
pause
exit /b 0

:fail
echo.
echo [失败] 上一步出错，看上面的报错。常见原因：网络拉不到 pip 包、杀毒软件拦截。
pause
exit /b 1
