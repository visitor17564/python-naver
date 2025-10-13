"""
NaverLand Collector EXE 빌드 스크립트
PyInstaller를 사용하여 GUI 애플리케이션을 exe로 변환
"""
import subprocess
import sys
from pathlib import Path

def build_exe():
    """GUI 애플리케이션을 exe로 빌드"""
    
    # 필요한 파일 경로
    main_script = "src/naver_land/gui_collect.py"
    csv_file = "tx_cd_adrs_202509140147.csv"
    
    # 빌드 명령
    cmd = [
        "pyinstaller",
        "--onefile",                    # 단일 exe 파일
        "--windowed",                   # 콘솔 창 숨김 (GUI용)
        "--name", "NaverLandCollector", # exe 파일명
        f"--add-data", f"{csv_file};.", # CSV 파일 포함
        "--hidden-import", "playwright",
        "--hidden-import", "tkinter",
        "--icon", "icon.ico" if Path("icon.ico").exists() else None,  # 아이콘 (있다면)
        main_script
    ]
    
    # None 제거
    cmd = [x for x in cmd if x is not None]
    
    print("EXE 빌드 시작...")
    print(f"명령: {' '.join(cmd)}")
    
    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print("✅ 빌드 성공!")
        print(f"EXE 파일 위치: dist/NaverLandCollector.exe")
        print("\n📋 사용 전 준비사항:")
        print("1. Python 설치 (있다면)")
        print("2. playwright install chromium 실행")
        print("3. NaverLandCollector.exe 실행")
        
    except subprocess.CalledProcessError as e:
        print("❌ 빌드 실패!")
        print(f"오류: {e}")
        print(f"stdout: {e.stdout}")
        print(f"stderr: {e.stderr}")
        return False
    
    return True

if __name__ == "__main__":
    # PyInstaller 설치 확인
    try:
        import PyInstaller
    except ImportError:
        print("PyInstaller 설치 중...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])
    
    build_exe()