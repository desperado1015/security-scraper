@echo off
chcp 65001 >nul
echo ============================================
echo   보안 뉴스 스크래퍼 - EXE 빌드
echo ============================================
echo.

REM 가상환경 생성
if not exist "venv" (
    echo [1/4] 가상환경 생성중...
    python -m venv venv
)

REM 가상환경 활성화 & 패키지 설치
echo [2/4] 패키지 설치중...
call venv\Scripts\activate.bat
pip install -r requirements.txt -q

REM PyInstaller 빌드
echo [3/4] EXE 빌드중...
pyinstaller --onefile --name "보안뉴스스크래퍼" --console main.py

echo.
echo [4/4] 빌드 완료!
echo   EXE 파일 위치: dist\보안뉴스스크래퍼.exe
echo ============================================
pause
