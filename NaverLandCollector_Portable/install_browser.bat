@echo off
echo NaverLand Collector - 브라우저 자동 설치
echo =====================================
echo.
echo Playwright Chromium을 설치합니다...
echo 설치에 2-3분이 소요될 수 있습니다.
echo.
python -m playwright install chromium
if %errorlevel% equ 0 (
    echo.
    echo [OK] 브라우저 설치 완료!
    echo 이제 NaverLandCollector.exe를 실행할 수 있습니다.
) else (
    echo.
    echo [ERROR] 브라우저 설치 실패!
    echo Python이 설치되어 있는지 확인해주세요.
)
echo.
pause
