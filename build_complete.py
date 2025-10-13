"""
NaverLand Collector - 완전한 배포 패키지 빌드 스크립트
Python 3.13에서 cx_Freeze MSI 지원 제한으로 인한 대안 제공
"""
import subprocess
import sys
import shutil
from pathlib import Path

def build_exe():
    """PyInstaller로 EXE 빌드"""
    print("🚀 NaverLand Collector EXE 빌드 시작...")
    
    # 빌드 명령
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",                    # 단일 exe 파일
        "--windowed",                   # 콘솔 창 숨김 (GUI용)
        "--name", "NaverLandCollector", # exe 파일명
        "--add-data", "tx_cd_adrs_202509140147.csv;.",  # CSV 파일 포함
        "--hidden-import", "playwright",
        "--hidden-import", "tkinter",
        "--hidden-import", "naver_land",
        "src/naver_land/gui_collect.py"
    ]
    
    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print("✅ EXE 빌드 성공!")
        return True
        
    except subprocess.CalledProcessError as e:
        print("❌ EXE 빌드 실패!")
        print(f"오류: {e}")
        print(f"stdout: {e.stdout}")
        print(f"stderr: {e.stderr}")
        return False

def create_portable_package():
    """포터블 배포 패키지 생성"""
    print("📦 포터블 패키지 생성 중...")
    
    dist_dir = Path("dist")
    package_dir = Path("NaverLandCollector_Portable")
    
    # 패키지 디렉터리 생성
    if package_dir.exists():
        shutil.rmtree(package_dir)
    package_dir.mkdir()
    
    # EXE 파일 복사
    exe_file = dist_dir / "NaverLandCollector.exe"
    if exe_file.exists():
        shutil.copy2(exe_file, package_dir / "NaverLandCollector.exe")
        print(f"✅ EXE 파일 복사: {exe_file}")
    
    # 필수 파일들 복사
    files_to_copy = [
        "tx_cd_adrs_202509140147.csv",
        "BUILD_EXE_GUIDE.md",
        "MSI_BUILD_GUIDE.md"
    ]
    
    for file_name in files_to_copy:
        src_file = Path(file_name)
        if src_file.exists():
            shutil.copy2(src_file, package_dir / file_name)
            print(f"✅ 파일 복사: {src_file}")
    
    # 설치 가이드 생성
    create_install_guide(package_dir)
    
    # 배치 파일 생성 (브라우저 자동 설치용)
    create_batch_files(package_dir)
    
    print(f"📁 포터블 패키지 생성 완료: {package_dir}")
    return True

def create_install_guide(package_dir: Path):
    """설치 가이드 생성"""
    guide_content = """# NaverLand Collector 포터블 버전

## 🚀 빠른 시작

### 1단계: 브라우저 설치
처음 사용하시는 경우, 다음 중 하나를 실행해주세요:

**방법 1: 자동 설치 (권장)**
- `install_browser.bat` 더블클릭

**방법 2: 수동 설치**
- PowerShell을 관리자 권한으로 실행
- 다음 명령 입력: `python -m playwright install chromium`

### 2단계: 프로그램 실행
- `NaverLandCollector.exe` 더블클릭
- GUI가 나타나면 지역 선택 후 "수집" 버튼 클릭

## 📋 주요 기능

- **3단계 지역 선택**: 시/도 → 구/군 → 동
- **모텔/여관 자동 필터링**: "모텔"이 포함된 매물만 수집
- **상세 정보 수집**: 가격, 면적, 방향, 난방 등 상세 데이터
- **CSV 내보내기**: 수집된 데이터를 Excel에서 열 수 있는 형태로 저장

## ⚙️ 옵션 설명

- **상세 수집**: 매물의 상세 정보 페이지 방문하여 추가 데이터 수집
- **스크롤 시도**: 페이지 끝까지 스크롤하여 모든 매물 로드
- **디버그 로그**: 상세한 로그 출력 (문제 해결용)
- **detail JSON 컬럼**: CSV에 전체 JSON 데이터 포함

## 🆘 문제 해결

### 브라우저 오류
```
[브라우저] Chromium이 설치되지 않음 ⚠️
```
→ `install_browser.bat` 실행 또는 수동 설치

### 수집 실패
- 인터넷 연결 확인
- 네이버 랜드 사이트 접속 가능 여부 확인
- 방화벽/백신 프로그램 예외 추가

### CSV 파일 열기 오류
- 메모장으로 열어서 데이터 확인
- Excel에서 "데이터 → 텍스트/CSV 가져오기" 사용
- UTF-8 인코딩으로 열기

## 📞 지원

문제가 계속되면 로그 창의 내용을 복사하여 문의해주세요.

---
NaverLand Collector v1.0.0
빌드 날짜: 2025-10-13
"""
    
    with open(package_dir / "README.txt", "w", encoding="utf-8") as f:
        f.write(guide_content)
    
    print("✅ 설치 가이드 생성: README.txt")

def create_batch_files(package_dir: Path):
    """편의용 배치 파일들 생성"""
    
    # 브라우저 설치 배치 파일
    browser_install_bat = '''@echo off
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
'''
    
    with open(package_dir / "install_browser.bat", "w", encoding="utf-8") as f:
        f.write(browser_install_bat)
    
    # 프로그램 실행 배치 파일
    run_app_bat = '''@echo off
echo NaverLand Collector 실행 중...
start "" "NaverLandCollector.exe"
'''
    
    with open(package_dir / "실행.bat", "w", encoding="utf-8") as f:
        f.write(run_app_bat)
    
    print("✅ 배치 파일 생성: install_browser.bat, 실행.bat")

def main():
    """메인 빌드 프로세스"""
    print("🏗️ NaverLand Collector 빌드 시작")
    print("=" * 50)
    
    # 1. EXE 빌드
    if not build_exe():
        print("❌ 빌드 실패!")
        return False
    
    # 2. 포터블 패키지 생성
    if not create_portable_package():
        print("❌ 패키지 생성 실패!")
        return False
    
    print("\n🎉 빌드 완료!")
    print("=" * 50)
    print("📁 결과물:")
    print("  - dist/NaverLandCollector.exe (단일 EXE)")
    print("  - NaverLandCollector_Portable/ (완전 패키지)")
    print("\n📋 배포 방법:")
    print("  1. 간단 배포: NaverLandCollector.exe만 공유")
    print("  2. 완전 배포: NaverLandCollector_Portable 폴더 전체 압축하여 공유")
    print("\n⚠️ 주의사항:")
    print("  - 대상 PC에서 python -m playwright install chromium 필요")
    print("  - 또는 install_browser.bat 실행")
    
    return True

if __name__ == "__main__":
    main()