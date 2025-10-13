"""
NaverLand Collector MSI 설치 패키지 빌드 스크립트
cx_Freeze를 사용하여 완전한 MSI 설치 패키지 생성
"""
from cx_Freeze import setup, Executable
import sys
from pathlib import Path

# 프로젝트 정보
APP_NAME = "NaverLandCollector"
APP_VERSION = "1.0.0"
APP_DESCRIPTION = "네이버 부동산 모텔/여관 수집기"
APP_AUTHOR = "Auto"

# 포함할 파일들
include_files = []

# CSV 데이터 파일
csv_file = "tx_cd_adrs_202509140147.csv"
if Path(csv_file).exists():
    include_files.append((csv_file, csv_file))

# 아이콘 파일 (있다면)
icon_file = "icon.ico"
icon_path = icon_file if Path(icon_file).exists() else None

# 빌드 옵션
build_exe_options = {
    "packages": [
        "tkinter", 
        "playwright", 
        "requests", 
        "pathlib",
        "csv",
        "json",
        "threading",
        "time",
        "random",
        "dataclasses",
        "typing"
    ],
    "include_files": include_files,
    "excludes": [
        "unittest", 
        "test", 
        "distutils",
        "email",
        "html",
        "http",
        "urllib",
        "xml"
    ],
    "zip_include_packages": ["encodings"],
    "include_msvcrt": True,
    "optimize": 2,
}

# MSI 설치 관련 옵션
bdist_msi_options = {
    # 고유 업그레이드 코드 (변경하지 마세요!)
    "upgrade_code": "{A1B2C3D4-E5F6-4789-AB12-123456789ABC}",
    
    # 설치 경로
    "initial_target_dir": r"[ProgramFilesFolder]\NaverLandCollector",
    
    # 시작 메뉴에 추가하지 않음 (False로 설정하면 추가)
    "add_to_path": False,
    
    # 설치 요약 정보
    "summary_data": {
        "author": APP_AUTHOR,
        "comments": APP_DESCRIPTION,
        "keywords": "naver,land,collector,motel,inn"
    },
    
    # 아이콘 (있다면)
    "install_icon": icon_path,
}

# 실행 파일 정의
executables = [
    Executable(
        script="src/naver_land/gui_collect.py",
        base="Win32GUI",  # GUI 애플리케이션 (콘솔 창 숨김)
        target_name=f"{APP_NAME}.exe",
        icon=icon_path,
        shortcut_name=APP_NAME,
        shortcut_dir="ProgramMenuFolder",  # 시작 메뉴에 바로가기 생성
    )
]

# 설치 패키지 설정
setup(
    name=APP_NAME,
    version=APP_VERSION,
    description=APP_DESCRIPTION,
    author=APP_AUTHOR,
    options={
        "build_exe": build_exe_options,
        "bdist_msi": bdist_msi_options,
    },
    executables=executables,
)

# 사용법 안내
if __name__ == "__main__":
    print(f"""
{APP_NAME} MSI 빌드 스크립트

사용법:
1. 의존성 설치: pip install cx_freeze
2. MSI 빌드: python setup_msi.py bdist_msi
3. 결과물: dist/{APP_NAME}-{APP_VERSION}-win-amd64.msi

주의사항:
- Playwright 브라우저는 별도 설치 필요
- 대상 PC에서: python -m playwright install chromium
""")