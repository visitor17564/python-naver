# MSI 설치 패키지 빌드 가이드

## 빠른 MSI 빌드

### 1. cx_Freeze 설치
```powershell
pip install cx_freeze
```

### 2. MSI 패키지 빌드
```powershell
python setup_msi.py bdist_msi
```

### 3. 결과물
- `dist/NaverLandCollector-1.0.0-win-amd64.msi` 생성
- 크기: 약 100-200MB (Python 런타임 포함)

## MSI 설치 패키지 특징

### ✅ 완전 자동 설치
- Python 런타임 내장 (별도 Python 설치 불필요)
- 시작 메뉴 바로가기 자동 생성
- Windows 프로그램 목록에 등록
- 제거 프로그램에서 깔끔한 제거

### ✅ 전문적인 배포
- 디지털 서명 지원 (코드 서명 인증서 필요)
- 업그레이드 설치 지원
- 관리자 권한 자동 승격
- 기업 환경 배포 지원 (GPO)

### ⚠️ 여전히 필요한 수동 작업
Playwright 브라우저는 MSI에 포함되지 않으므로, 설치 후 최초 1회 실행:
```powershell
# 방법 1: 시작메뉴에서 PowerShell 실행 후
python -m playwright install chromium

# 방법 2: 프로그램에서 자동 안내 (권장)
```

## 고급 옵션

### 아이콘 추가
1. `icon.ico` 파일을 프로젝트 루트에 추가
2. MSI 재빌드하면 아이콘 적용

### 디지털 서명
```powershell
# 코드 서명 인증서가 있다면
signtool sign /f certificate.pfx /p password /t http://timestamp.digicert.com dist/*.msi
```

### 자동 브라우저 설치 (고급)
MSI 설치 후 자동으로 Playwright 브라우저를 설치하려면:
1. `setup_msi.py`에서 post-install 스크립트 추가
2. 또는 첫 실행 시 GUI에서 브라우저 설치 안내

## 배포 방법

### 개인/소규모
- MSI 파일을 직접 배포
- 다운로드 링크 제공

### 기업/대규모
- 네트워크 공유 폴더에 MSI 배포
- Group Policy로 자동 설치
- SCCM/Intune 등 관리 도구 활용

## 테스트 체크리스트
1. [ ] MSI 빌드 성공
2. [ ] 새 PC에서 MSI 설치
3. [ ] 시작 메뉴에 바로가기 생성 확인
4. [ ] 프로그램 실행 (GUI 출현)
5. [ ] `python -m playwright install chromium` 실행
6. [ ] 실제 데이터 수집 테스트
7. [ ] 제거 프로그램에서 깔끔한 제거

## 문제 해결

### MSI 빌드 실패
- cx_freeze 설치 확인: `pip show cx_freeze`
- Python 버전 호환성 확인 (3.8-3.12)
- 필수 파일 존재 확인: `tx_cd_adrs_202509140147.csv`

### 설치 실패
- 관리자 권한으로 MSI 실행
- 이전 버전 수동 제거 후 재설치
- Windows Installer 서비스 상태 확인

### 실행 실패
- 브라우저 설치: `python -m playwright install chromium`
- 방화벽/백신 프로그램 예외 추가
- 로그 파일 확인