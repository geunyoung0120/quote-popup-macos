@echo off
rem Quote Popup preview for Windows. Requires Python 3.8+ (python.org installer, includes tkinter).
setlocal
set "QP_SCRIPT=%~dp0quote_popup.py"
if not exist "%QP_SCRIPT%" set "QP_SCRIPT=%~dp0..\quote_popup.py"
rem Pause at the end only when started by double-click, so the result stays visible.
set "QP_PAUSE="
echo "%cmdcmdline%" | findstr /i /l /c:"%~nx0" >nul && set "QP_PAUSE=1"
if defined QP_NO_PAUSE set "QP_PAUSE="
set "QP_PY="
py -3 -c "import sys, tkinter; sys.exit(sys.version_info < (3, 8))" >nul 2>nul && set "QP_PY=py -3"
if not defined QP_PY python -c "import sys, tkinter; sys.exit(sys.version_info < (3, 8))" >nul 2>nul && set "QP_PY=python"
if not defined QP_PY (
    echo Python 3.8 or later with tkinter is required. Install it from https://www.python.org/downloads/windows/ 1>&2
    set "QP_RC=1"
    goto end
)
%QP_PY% "%QP_SCRIPT%" preview %*
set "QP_RC=%errorlevel%"
:end
if defined QP_PAUSE pause
exit /b %QP_RC%
