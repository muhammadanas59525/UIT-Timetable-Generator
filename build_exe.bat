@echo off
setlocal
echo === Building SmartTimetableGenerator.exe (Windows) ===
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --clean --noconfirm SmartTimetableGenerator.spec
echo.
if exist "dist\SmartTimetableGenerator.exe" (
    echo SUCCESS! Executable created at: dist\SmartTimetableGenerator.exe
) else (
    echo BUILD FAILED — check messages above.
)
pause
