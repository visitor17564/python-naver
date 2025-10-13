# NaverLand Collector - EXE 빌드 가이드

## 빠른 빌드 방법

### 1. 의존성 설치
```powershell
pip install pyinstaller
```

### 2. 기본 EXE 빌드
```powershell
# GUI 애플리케이션 빌드 (콘솔 창 숨김)
pyinstaller --onefile --windowed --name "NaverLandCollector" src/naver_land/gui_collect.py
```

### 3. 완전한 빌드 (CSV 포함)
```powershell
pyinstaller --onefile --windowed ^
    --name "NaverLandCollector" ^
    --add-data "tx_cd_adrs_202509140147.csv;." ^
    --hidden-import playwright ^
    src/naver_land/gui_collect.py
```

## 결과물
- `dist/NaverLandCollector.exe` 생성
- 크기: 약 50-100MB (Playwright 제외)

## 배포 시 주의사항

### 1. Playwright 브라우저 설치 필요
EXE 실행 전 대상 컴퓨터에서:
```powershell
python -m playwright install chromium
```

### 2. 포터블 배포 (브라우저 포함)
더 복잡하지만 완전한 포터블 애플리케이션을 원한다면:
1. Playwright 브라우저 바이너리 다운로드
2. 상대 경로로 브라우저 실행하도록 코드 수정
3. 전체 폴더 배포

### 3. MSI 설치형 패키지 (권장)
완전한 MSI 설치 패키지로 배포:

#### 방법 1: cx_Freeze + MSI
```powershell
pip install cx_freeze
```

`setup_msi.py` 생성:
```python
from cx_Freeze import setup, Executable
import sys

# MSI 빌드 옵션
build_exe_options = {
    "packages": ["tkinter", "playwright"],
    "include_files": [("tx_cd_adrs_202509140147.csv", "tx_cd_adrs_202509140147.csv")],
    "excludes": ["unittest"],
    "zip_include_packages": ["encodings", "PySide6"],
}

# MSI 설치 옵션
bdist_msi_options = {
    "upgrade_code": "{12345678-1234-1234-1234-123456789012}",
    "add_to_path": False,
    "initial_target_dir": r"[ProgramFilesFolder]\NaverLandCollector",
    "install_icon": "icon.ico"  # 아이콘 파일이 있다면
}

setup(
    name="NaverLandCollector",
    version="1.0.0",
    description="네이버 부동산 모텔/여관 수집기",
    options={
        "build_exe": build_exe_options,
        "bdist_msi": bdist_msi_options
    },
    executables=[
        Executable(
            "src/naver_land/gui_collect.py",
            base="Win32GUI",  # GUI 애플리케이션
            target_name="NaverLandCollector.exe",
            icon="icon.ico"  # 아이콘 파일이 있다면
        )
    ]
)
```

MSI 빌드:
```powershell
python setup_msi.py bdist_msi
```

#### 방법 2: PyInstaller + WiX Toolset
1. PyInstaller로 EXE 생성
2. WiX Toolset으로 MSI 래핑

```powershell
# 1. EXE 빌드
pyinstaller --onefile --windowed --name "NaverLandCollector" src/naver_land/gui_collect.py

# 2. WiX 설치 (https://wixtoolset.org/)
# 3. MSI 생성 (Product.wxs 파일 필요)
candle Product.wxs
light -ext WixUIExtension Product.wixobj
```

#### MSI 설치 패키지 특징
- ✅ **자동 의존성 설치**: Python, Playwright 브라우저 자동 설치
- ✅ **시작 메뉴 등록**: 프로그램 메뉴에 자동 추가
- ✅ **제거 프로그램**: Windows 제어판에서 깔끔한 제거
- ✅ **업그레이드 지원**: 새 버전 설치 시 기존 버전 자동 업그레이드
- ✅ **디지털 서명**: 코드 서명 인증서로 신뢰성 확보
- ✅ **관리자 권한**: 필요시 UAC 승격 자동 처리

## 실행 명령

### GUI 수집기만 EXE로 변환
```powershell
python build_exe.py
```

### 모든 스크립트를 개별 EXE로
```powershell
# CLI 도구
pyinstaller --onefile --name "naver-land-cli" src/naver_land/cli.py

# 브라우저 수집기
pyinstaller --onefile --name "browser-collect" src/naver_land/browser_collect.py

# 전국 수집기
pyinstaller --onefile --name "nationwide-collect" src/naver_land/nationwide_collect.py
```

## 테스트 방법
1. EXE 빌드
2. 다른 컴퓨터로 복사
3. `python -m playwright install chromium`
4. EXE 실행하여 GUI 확인

## 크기 최적화 (선택사항)
```powershell
# UPX로 압축 (설치 후)
pyinstaller --onefile --windowed --upx-dir=upx_path src/naver_land/gui_collect.py
```