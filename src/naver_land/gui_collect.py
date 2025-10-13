import csv
import json
import os
import subprocess
import sys
import threading
import time
import random
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import tkinter as tk
from tkinter import ttk, messagebox

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError  # type: ignore

CSV_PATH_DEFAULT = 'tx_cd_adrs_202509140147.csv'

def get_resource_path(relative_path: str) -> str:
    """PyInstaller EXE 환경에서 번들된 리소스 파일 경로 반환"""
    try:
        # PyInstaller로 빌드된 EXE에서는 _MEIPASS에 리소스가 압축 해제됨
        base_path = sys._MEIPASS
    except AttributeError:
        # 일반 Python 환경에서는 현재 디렉토리 사용
        base_path = os.path.abspath(".")
    
    return os.path.join(base_path, relative_path)

def is_exe_environment() -> bool:
    """PyInstaller로 빌드된 EXE 환경인지 확인"""
    return getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS')

def get_browser_executable_path() -> Optional[str]:
    """EXE 환경에서 사용할 브라우저 경로 찾기"""
    if not is_exe_environment():
        return None
    
    # 시스템에 설치된 Chrome/Chromium 찾기
    possible_paths = [
        # Chrome 사용자 설치
        os.path.expanduser(r'~\AppData\Local\Google\Chrome\Application\chrome.exe'),
        # Chrome 시스템 전체 설치
        r'C:\Program Files\Google\Chrome\Application\chrome.exe',
        r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
        # Edge (Chromium 기반)
        r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        # Playwright 사용자 설치 경로
        os.path.expanduser(r'~\AppData\Local\ms-playwright\chromium-*\chrome-win\chrome.exe'),
    ]
    
    for path_pattern in possible_paths:
        if '*' in path_pattern:
            # glob 패턴 처리
            import glob
            matches = glob.glob(path_pattern)
            if matches:
                return matches[0]
        elif os.path.isfile(path_pattern):
            return path_pattern
    
    return None

def check_playwright_browser() -> bool:
    """Playwright 브라우저(chromium) 설치 여부 확인"""
    try:
        with sync_playwright() as p:
            # EXE 환경에서는 시스템 브라우저 사용
            if is_exe_environment():
                exe_path = get_browser_executable_path()
                if exe_path:
                    browser = p.chromium.launch(headless=True, executable_path=exe_path)
                    browser.close()
                    return True
                else:
                    return False
            else:
                # 일반 환경에서는 Playwright 기본 브라우저 사용
                browser = p.chromium.launch(headless=True)
                browser.close()
                return True
    except Exception:
        return False

def install_playwright_browser() -> bool:
    """Playwright 브라우저 자동 설치"""
    try:
        # EXE 환경에서는 시스템 브라우저 사용 방식 안내
        if is_exe_environment():
            # 시스템 브라우저 찾기
            exe_path = get_browser_executable_path()
            if exe_path:
                return True  # 이미 사용가능한 브라우저 있음
            else:
                return False  # 시스템 브라우저 없음
        
        # 일반 환경에서는 Playwright 브라우저 설치
        result = subprocess.run(
            [sys.executable, '-m', 'playwright', 'install', 'chromium'],
            capture_output=True,
            text=True,
            timeout=300  # 5분 타임아웃
        )
        return result.returncode == 0
    except Exception:
        return False

def show_browser_install_dialog() -> bool:
    """브라우저 설치 안내 다이얼로그"""
    if is_exe_environment():
        # EXE 환경: 시스템 브라우저 설치 안내
        msg = (
            "네이버랜드 수집기를 사용하려면 브라우저가 필요합니다.\n\n"
            "현재 Chrome 또는 Edge 브라우저가 설치되지 않았습니다.\n\n"
            "아래 사이트에서 Chrome을 다운로드하여 설치해주세요:\n"
            "https://www.google.com/chrome\n\n"
            "또는 이미 설치된 Edge 브라우저를 사용할 수도 있습니다.\n\n"
            "브라우저 설치 후 프로그램을 다시 시작해주세요."
        )
        messagebox.showinfo('브라우저 설치 필요', msg)
        return False
    else:
        # 일반 환경: Playwright 브라우저 자동 설치
        msg = (
            "네이버랜드 수집기를 사용하려면 브라우저가 필요합니다.\n\n"
            "자동으로 설치하시겠습니까?\n\n"
            "• 예: 자동 설치 (약 2-3분 소요)\n"
            "• 아니오: 수동 설치 안내"
        )
        return messagebox.askyesno('브라우저 설치 필요', msg)

def show_manual_install_guide():
    """수동 설치 안내"""
    if is_exe_environment():
        # EXE 환경: 시스템 브라우저 설치 안내
        msg = (
            "브라우저 설치 안내:\n\n"
            "1. Chrome 브라우저 다운로드:\n"
            "   https://www.google.com/chrome\n\n"
            "2. Chrome 설치 후 프로그램 다시 시작\n\n"
            "또는 Microsoft Edge 브라우저도 사용 가능합니다."
        )
    else:
        # 일반 환경: Playwright 브라우저 설치 안내
        msg = (
            "브라우저를 수동으로 설치해주세요:\n\n"
            "1. PowerShell 또는 명령프롬프트 실행\n"
            "2. 다음 명령 실행:\n"
            "   python -m playwright install chromium\n\n"
            "3. 설치 완료 후 프로그램 재시작"
        )
    messagebox.showinfo('수동 설치 안내', msg)

@dataclass
class DongRow:
    si_nm: str
    gu_nm: str
    dn_nm: str
    si_cd: str
    gu_cd: str
    dn_cd: str
    pnu: str
    x: float
    y: float


def load_hierarchy(csv_path: str) -> Tuple[Dict[str, Dict[str, List[DongRow]]], Dict[str, DongRow]]:
    hierarchy: Dict[str, Dict[str, List[DongRow]]] = {}
    by_pnu: Dict[str, DongRow] = {}
    
    # PyInstaller EXE 환경에서 올바른 리소스 경로 사용
    resolved_path = get_resource_path(csv_path)
    
    with open(resolved_path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            si_nm = row['si_nm'].strip()
            gu_nm = row['gu_nm'].strip()
            dn_nm = row['dn_nm'].strip()
            si_cd = row['si_cd'].strip()
            gu_cd = row['gu_cd'].strip()
            dn_cd = row['dn_cd'].strip()
            pnu = row['_pnu'].strip()
            try:
                x = float(row['x'])
                y = float(row['y'])
            except Exception:
                x = 0.0
                y = 0.0
            dr = DongRow(si_nm, gu_nm, dn_nm, si_cd, gu_cd, dn_cd, pnu, x, y)
            if si_nm not in hierarchy:
                hierarchy[si_nm] = {}
            if gu_nm not in hierarchy[si_nm]:
                hierarchy[si_nm][gu_nm] = []
            hierarchy[si_nm][gu_nm].append(dr)
            by_pnu[pnu] = dr
    return hierarchy, by_pnu


class CollectorGUI:
    def __init__(self, master: tk.Tk, csv_path: str):
        self.master = master
        self.master.title('Naver Land 모텔 수집기')
        self.csv_path = csv_path
        
        # PyInstaller EXE 환경에서 올바른 CSV 경로 사용
        try:
            self.hierarchy, self.by_pnu = load_hierarchy(csv_path)
        except FileNotFoundError:
            # CSV 파일을 찾을 수 없으면 기본 샘플 데이터로 대체
            messagebox.showerror(
                '파일 오류',
                f'CSV 데이터 파일을 찾을 수 없습니다: {csv_path}\n\n'
                f'프로그램과 같은 위치에 {CSV_PATH_DEFAULT} 파일이 있는지 확인해주세요.'
            )
            # 비어있는 기본 데이터로 초기화
            self.hierarchy = {}
            self.by_pnu = {}

        self.frame = ttk.Frame(master, padding=8)
        self.frame.pack(fill='both', expand=True)

        # Comboboxes
        self.si_var = tk.StringVar()
        self.gu_var = tk.StringVar()
        self.dn_var = tk.StringVar()

        ttk.Label(self.frame, text='시/도').grid(row=0, column=0, sticky='w')
        self.si_cb = ttk.Combobox(self.frame, textvariable=self.si_var, state='readonly')
        self.si_cb.grid(row=0, column=1, sticky='ew')
        self.si_cb.bind('<<ComboboxSelected>>', self.on_si_change)

        ttk.Label(self.frame, text='구/군').grid(row=1, column=0, sticky='w')
        self.gu_cb = ttk.Combobox(self.frame, textvariable=self.gu_var, state='readonly')
        self.gu_cb.grid(row=1, column=1, sticky='ew')
        self.gu_cb.bind('<<ComboboxSelected>>', self.on_gu_change)

        ttk.Label(self.frame, text='동').grid(row=2, column=0, sticky='w')
        self.dn_cb = ttk.Combobox(self.frame, textvariable=self.dn_var, state='readonly')
        self.dn_cb.grid(row=2, column=1, sticky='ew')

        # Buttons
        self.collect_btn = ttk.Button(self.frame, text='수집', command=self.start_collect)
        self.collect_btn.grid(row=0, column=2, rowspan=2, padx=6, pady=2, sticky='ns')

        self.export_btn = ttk.Button(self.frame, text='CSV 저장', command=self.export_csv, state='disabled')
        self.export_btn.grid(row=2, column=2, padx=6, pady=2)

        # Options
        self.detail_var = tk.BooleanVar(value=True)
        self.scroll_var = tk.BooleanVar(value=True)
        self.debug_var = tk.BooleanVar(value=False)
        self.detail_api_log_var = tk.BooleanVar(value=False)  # 상세 API 네트워크 캡처
        self.force_detail_fetch_var = tk.BooleanVar(value=False)  # /api/articles/{id} 강제 fetch
        self.detail_raw_save_var = tk.BooleanVar(value=False)  # 상세 RAW 저장
        self.detail_json_column_var = tk.BooleanVar(value=False)  # detail 전체 JSON 컬럼 포함
        opts_frame = ttk.LabelFrame(self.frame, text='옵션')
        opts_frame.grid(row=3, column=0, columnspan=3, sticky='ew', pady=4)
        ttk.Checkbutton(opts_frame, text='상세 수집', variable=self.detail_var).grid(row=0, column=0, sticky='w')
        ttk.Checkbutton(opts_frame, text='스크롤 시도', variable=self.scroll_var).grid(row=0, column=1, sticky='w')
        ttk.Checkbutton(opts_frame, text='디버그 로그', variable=self.debug_var).grid(row=0, column=2, sticky='w')
        ttk.Checkbutton(opts_frame, text='상세 API 로깅', variable=self.detail_api_log_var).grid(row=0, column=3, sticky='w')
        ttk.Checkbutton(opts_frame, text='강제 상세 fetch', variable=self.force_detail_fetch_var).grid(row=0, column=4, sticky='w')
        ttk.Checkbutton(opts_frame, text='상세 RAW 저장', variable=self.detail_raw_save_var).grid(row=0, column=5, sticky='w')
        ttk.Checkbutton(opts_frame, text='detail JSON 컬럼', variable=self.detail_json_column_var).grid(row=0, column=6, sticky='w')

        # Log Text
        self.log = tk.Text(self.frame, height=18, width=110)
        self.log.grid(row=4, column=0, columnspan=3, pady=4, sticky='nsew')
        self.frame.rowconfigure(4, weight=1)
        self.frame.columnconfigure(1, weight=1)

        # Progress
        self.progress = ttk.Progressbar(self.frame, mode='determinate')
        self.progress.grid(row=5, column=0, columnspan=3, sticky='ew')

        self.status_var = tk.StringVar(value='준비')
        ttk.Label(self.frame, textvariable=self.status_var).grid(row=6, column=0, columnspan=3, sticky='w')

        self.results: List[dict] = []
        self.collect_thread: Optional[threading.Thread] = None

        self.populate_si()
        
        # 브라우저 설치 상태 체크 (UI 초기화 후)
        self.check_and_install_browser()

    def check_and_install_browser(self):
        """브라우저 설치 상태 체크 및 자동 설치"""
        if is_exe_environment():
            self.log_append('[브라우저] EXE 환경: 시스템 브라우저 사용 모드')
            exe_path = get_browser_executable_path()
            if exe_path:
                self.log_append(f'[브라우저] 브라우저 발견: {exe_path} ✅')
            else:
                self.log_append('[브라우저] 사용가능한 브라우저를 찾을 수 없음 ⚠️')
                show_manual_install_guide()
                return
        
        if check_playwright_browser():
            if not is_exe_environment():
                self.log_append('[브라우저] Chromium 설치 확인됨 ✅')
            return
        
        self.log_append('[브라우저] Chromium이 설치되지 않음 ⚠️')
        
        # 설치 확인 다이얼로그
        if show_browser_install_dialog():
            self.log_append('[브라우저] 자동 설치 시작...')
            self.master.update()  # UI 업데이트
            
            # 진행 상태 표시
            self.status_var.set('브라우저 설치 중... (2-3분 소요)')
            self.collect_btn['state'] = 'disabled'
            self.master.update()
            
            # 백그라운드에서 설치
            install_thread = threading.Thread(
                target=self._install_browser_worker,
                daemon=True
            )
            install_thread.start()
        else:
            show_manual_install_guide()
            self.log_append('[브라우저] 수동 설치 안내 표시')
    
    def _install_browser_worker(self):
        """브라우저 설치 워커 스레드"""
        try:
            success = install_playwright_browser()
            
            # UI 스레드에서 업데이트
            self.master.after(0, self._on_browser_install_complete, success)
        except Exception as e:
            self.master.after(0, self._on_browser_install_complete, False, str(e))
    
    def _on_browser_install_complete(self, success: bool, error: str = ''):
        """브라우저 설치 완료 콜백"""
        self.collect_btn['state'] = 'normal'
        self.status_var.set('준비')
        
        if success:
            self.log_append('[브라우저] 설치 완료! ✅')
            messagebox.showinfo('설치 완료', '브라우저 설치가 완료되었습니다.\n이제 수집을 시작할 수 있습니다.')
        else:
            self.log_append(f'[브라우저] 설치 실패: {error}')
            msg = (
                f'자동 설치에 실패했습니다.\n\n'
                f'오류: {error}\n\n'
                f'수동으로 설치해주세요:\n'
                f'python -m playwright install chromium'
            )
            messagebox.showerror('설치 실패', msg)

    # Hierarchy population
    def populate_si(self):
        items = sorted(self.hierarchy.keys())
        self.si_cb['values'] = ['전체'] + items
        self.si_cb.current(0)
        self.populate_gu(reset=True)

    def populate_gu(self, reset=False):
        sel_si = self.si_var.get()
        gu_map = {}
        if sel_si and sel_si != '전체' and sel_si in self.hierarchy:
            gu_map = self.hierarchy[sel_si]
        else:
            # 전체면 모든 gu 수집
            for si_nm, gu_dict in self.hierarchy.items():
                for g, rows in gu_dict.items():
                    gu_map.setdefault(g, []).extend(rows)
        gu_list = sorted(gu_map.keys())
        self.gu_cb['values'] = ['전체'] + gu_list
        if reset:
            self.gu_cb.current(0)
        self.populate_dn(reset=True)

    def populate_dn(self, reset=False):
        sel_si = self.si_var.get()
        sel_gu = self.gu_var.get()
        dn_rows: List[DongRow] = []
        if sel_si and sel_si != '전체' and sel_gu and sel_gu != '전체':
            dn_rows = [r for r in self.hierarchy[sel_si][sel_gu]]
        elif sel_si and sel_si != '전체' and (not sel_gu or sel_gu == '전체'):
            for g, rows in self.hierarchy[sel_si].items():
                dn_rows.extend(rows)
        elif (not sel_si or sel_si == '전체') and sel_gu and sel_gu != '전체':
            # 시 전체 + 특정 구 => 모든 시에서 해당 구명 찾기 (동명이며 통합 가능성)
            for si_nm, gu_dict in self.hierarchy.items():
                if sel_gu in gu_dict:
                    dn_rows.extend(gu_dict[sel_gu])
        else:
            # 전체
            for si_nm, gu_dict in self.hierarchy.items():
                for g, rows in gu_dict.items():
                    dn_rows.extend(rows)
        dn_names = sorted({r.dn_nm for r in dn_rows if r.dn_nm})
        self.dn_cb['values'] = ['전체'] + dn_names
        if reset:
            self.dn_cb.current(0)

    # Event handlers
    def on_si_change(self, _ev=None):
        self.populate_gu(reset=True)

    def on_gu_change(self, _ev=None):
        self.populate_dn(reset=True)

    # Logging helper
    def log_append(self, msg: str):
        self.log.insert('end', msg + '\n')
        self.log.see('end')

    # Selection resolution -> list of DongRow
    def resolve_selection(self) -> List[DongRow]:
        sel_si = self.si_var.get()
        sel_gu = self.gu_var.get()
        sel_dn = self.dn_var.get()
        result: List[DongRow] = []
        if sel_si == '전체':
            for si_nm, gu_dict in self.hierarchy.items():
                for g, rows in gu_dict.items():
                    result.extend(rows)
            return result
        if sel_gu == '전체':
            for g, rows in self.hierarchy[sel_si].items():
                result.extend(rows)
            return result
        if sel_dn == '전체':
            result.extend(self.hierarchy[sel_si][sel_gu])
            return result
        # specific dn
        for r in self.hierarchy[sel_si][sel_gu]:
            if r.dn_nm == sel_dn:
                result.append(r)
        return result

    # Start collection thread
    def start_collect(self):
        if self.collect_thread and self.collect_thread.is_alive():
            messagebox.showwarning('진행중', '이미 수집 작업이 실행 중입니다.')
            return
        dongs = self.resolve_selection()
        if not dongs:
            messagebox.showerror('오류', '선택된 행정동이 없습니다.')
            return
        self.results.clear()
        self.export_btn['state'] = 'disabled'
        self.progress['value'] = 0
        self.progress['maximum'] = len(dongs)
        self.status_var.set(f'동 {len(dongs)}개 수집 시작')
        self.log_append(f'[START] 대상 동 수: {len(dongs)}')
        self.collect_thread = threading.Thread(target=self.run_collect, args=(dongs,), daemon=True)
        self.collect_thread.start()

    # Worker logic (placeholder integration with browser_collect)
    def run_collect(self, dongs: List[DongRow]):
        motel_key = '모텔'
        detail_enabled = self.detail_var.get()
        scroll_enabled = self.scroll_var.get()
        debug = self.debug_var.get()
        total_motel = 0
        start_ts = time.time()

        def debug_log(msg: str):
            if debug:
                self.log_append('[DBG] ' + msg)

        try:
            with sync_playwright() as p:
                # EXE 환경에서 브라우저 실행 옵션 설정
                launch_options = {
                    'headless': False,
                    'args': ['--disable-blink-features=AutomationControlled']
                }
                
                if is_exe_environment():
                    exe_path = get_browser_executable_path()
                    if exe_path:
                        launch_options['executable_path'] = exe_path
                        debug_log(f'EXE 환경: 브라우저 경로 = {exe_path}')
                    else:
                        self.log_append('[FATAL] EXE 환경에서 사용가능한 브라우저를 찾을 수 없습니다.')
                        self.log_append('[INFO] Chrome 또는 Edge 브라우저를 설치해주세요.')
                        return
                
                browser = p.chromium.launch(**launch_options)
                context = browser.new_context(
                    viewport={'width': 1280, 'height': 880},
                    locale='ko-KR'
                )
                page = context.new_page()
                # Warm-up (쿠키/세션)
                try:
                    page.goto('https://land.naver.com', wait_until='domcontentloaded')
                    page.wait_for_timeout(400)
                    page.goto('https://new.land.naver.com', wait_until='domcontentloaded')
                    page.wait_for_timeout(400)
                except Exception as warm_e:  # noqa: BLE001
                    if debug:
                        debug_log(f'warm-up 실패: {warm_e}')

                # page.evaluate 인자 전달용 fetch 함수
                fetch_js = """
                (q) => {
                  return (async () => {
                    const url = 'https://new.land.naver.com/api/articles?' + q;
                                        const res = await fetch(url, {
                                            method: 'GET',
                                            credentials: 'include',
                                            headers:{
                                                'Accept':'application/json, text/plain, */*',
                                                'Referer':'https://new.land.naver.com/',
                                                'Origin':'https://new.land.naver.com',
                                                'Cache-Control':'no-cache'
                                            }
                                        });
                    const txt = await res.text();
                    let j=null; try { j = JSON.parse(txt); } catch(e){ j={parseError:e.toString(), raw:txt}; }
                    return {status: res.status, data: j};
                  })();
                }
                """

                # 네트워크 응답 캡처 저장 (디버그용)
                net_articles_cache: Dict[str, dict] = {}
                # 상세 API 캡처 저장소 (articleNo -> json)
                detail_api_captured: Dict[str, dict] = {}
                def on_response(resp):  # type: ignore
                    try:
                        url = resp.url
                        if '/api/articles?' in url and resp.status == 200:
                            txt = resp.text()
                            key = url.split('cortarNo=')[-1].split('&')[0]
                            if key not in net_articles_cache:
                                try:
                                    net_articles_cache[key] = json.loads(txt)
                                    if debug:
                                        debug_log(f'network cache set cortarNo={key} size={len(net_articles_cache[key].get("articleList") or [])}')
                                except Exception:
                                    pass
                        # 상세 API 패턴: /api/articles/{articleNo} (질문표 미포함)
                        if self.detail_api_log_var.get() and '/api/articles/' in url and '/api/articles?' not in url and resp.status == 200:
                            art_no = url.rsplit('/', 1)[-1].split('?')[0]
                            if art_no and art_no.isdigit() and art_no not in detail_api_captured:
                                try:
                                    raw = resp.text()
                                    data_j = None
                                    try:
                                        data_j = json.loads(raw)
                                    except Exception:
                                        data_j = {'_raw': raw[:5000]}
                                    detail_api_captured[art_no] = data_j
                                    if debug:
                                        debug_log(f'detail API 캡처 articleNo={art_no} keys={list(data_j.keys())[:6]}')
                                    # 파일 즉시 append(JSONL)
                                    try:
                                        detail_dir = Path('data/detail_api')
                                        detail_dir.mkdir(parents=True, exist_ok=True)
                                        with open(detail_dir / 'detail_api.jsonl', 'a', encoding='utf-8') as fw:
                                            fw.write(json.dumps({'articleNo': art_no, 'data': data_j}, ensure_ascii=False) + '\n')
                                    except Exception as fe:  # noqa: BLE001
                                        if debug:
                                            debug_log(f'detail API 파일쓰기 실패: {fe}')
                                except Exception:
                                    pass
                    except Exception:
                        pass
                context.on('response', on_response)

                for idx, dr in enumerate(dongs, start=1):
                    per_dong_motel = 0
                    self.status_var.set(f'{idx}/{len(dongs)} {dr.si_nm} {dr.gu_nm} {dr.dn_nm}')
                    self.log_append(f'[동 시작] {dr.si_nm} {dr.gu_nm} {dr.dn_nm} pnu={dr.pnu}')
                    # offices 탭으로 이동 (ms=lat,lon,zoom, 분해: y=lat, x=lon)
                    zoom = 16
                    # 1차 쿼리: a=GM (모텔 추정), b=A1(매물타입 임시), e 제외 (RETAIL 제거)
                    base_query_primary = 'a=GM&b=A1&ad=true'
                    # 2차 fallback 쿼리: showR0 없이 단순
                    base_query_fallback = 'a=GM&ad=true'
                    # cortarNo 유지하여 행정동 기준 결과 확보 시도
                    navigate_url = f'https://new.land.naver.com/offices?ms={dr.y},{dr.x},{zoom}&{base_query_primary}&cortarNo={dr.pnu}'
                    page.goto(navigate_url, wait_until='domcontentloaded')
                    page.wait_for_timeout(random.randint(400,800))
                    all_articles: List[dict] = []
                    page_num = 1
                    invariant_q = base_query_primary + '&order=rank&showR0=true'
                    while True:
                        query = f'cortarNo={dr.pnu}&page={page_num}&{invariant_q}'
                        try:
                            result = page.evaluate(fetch_js, query)  # type: ignore  (query 문자열 인자 전달)
                            if debug:
                                debug_log(f'evaluate ok page={page_num}')
                        except PlaywrightTimeoutError:
                            self.log_append(f'  [warn] page evaluate timeout page={page_num}')
                            break
                        except Exception as e:  # noqa: BLE001
                            self.log_append(f'  [err] evaluate 실패: {e}')
                            break
                        status = result.get('status') if isinstance(result, dict) else None
                        data = (result or {}).get('data', {}) if isinstance(result, dict) else {}
                        articles = data.get('articleList') or []
                        is_more = data.get('isMoreData')
                        self.log_append(f'  page={page_num} status={status} count={len(articles)} more={is_more}')
                        if not isinstance(articles, list):
                            break
                        all_articles.extend(articles)
                        if not is_more:
                            break
                        page_num += 1
                        if not scroll_enabled and page_num > 1:
                            # 스크롤 비활성이면 첫 페이지만
                            break
                        # 살짝 인간 행동 흉내
                        page.mouse.wheel(0, random.randint(300,700))
                        page.wait_for_timeout(random.randint(300,600))
                        if page_num > 15:  # 안전 상한
                            break

                    # Fallback: API 0건이면 fallback 쿼리 재시도
                    if not all_articles:
                        self.log_append('  [fallback] primary 쿼리 0건 → fallback 시도')
                        page_num = 1
                        invariant_q_fb = base_query_fallback + '&order=rank'
                        while True:
                            query = f'cortarNo={dr.pnu}&page={page_num}&{invariant_q_fb}'
                            try:
                                result = page.evaluate(fetch_js, query)  # type: ignore
                            except Exception as e:  # noqa: BLE001
                                self.log_append(f'  [fallback err] {e}')
                                break
                            status = result.get('status') if isinstance(result, dict) else None
                            data = (result or {}).get('data', {}) if isinstance(result, dict) else {}
                            articles = data.get('articleList') or []
                            is_more = data.get('isMoreData')
                            self.log_append(f'  [fb] page={page_num} status={status} count={len(articles)} more={is_more}')
                            if not isinstance(articles, list):
                                break
                            all_articles.extend(articles)
                            if not is_more:
                                break
                            page_num += 1
                            if page_num > 10:
                                break

                    # Network cache 사용 (페이지 자체가 가져온게 있으면 병합)
                    cached = net_articles_cache.get(dr.pnu)
                    if cached:
                        c_list = cached.get('articleList') or []
                        if c_list:
                            # 중복 제거
                            existing_ids = {a.get('articleNo') for a in all_articles}
                            added = 0
                            for a in c_list:
                                if a.get('articleNo') not in existing_ids:
                                    all_articles.append(a)
                                    added += 1
                            if added and debug:
                                debug_log(f'network cached merge +{added}')

                    # DOM Fallback: still 0이면 DOM에서 카드 추출
                    if not all_articles:
                        try:
                            dom_items = page.eval_on_selector_all('body', '(b)=>{const arr=[]; const nodes=document.querySelectorAll("[class*=Item], [class*=item]"); nodes.forEach(n=>{const t=n.innerText||""; if(t) arr.push({__raw:t});}); return arr;}')  # type: ignore
                            if dom_items:
                                self.log_append(f'  [dom] 추출 {len(dom_items)} raw items (식별 실패 상태)')
                                # raw 텍스트 저장 (분석용)
                                debug_dir = Path('data/debug')
                                debug_dir.mkdir(parents=True, exist_ok=True)
                                Path(debug_dir / f'dom_raw_{dr.pnu}.json').write_text(json.dumps(dom_items, ensure_ascii=False, indent=2), encoding='utf-8')
                        except Exception as de:  # noqa: BLE001
                            if debug:
                                debug_log(f'DOM fallback 실패: {de}')

                    # Debug dump (optional)
                    if debug and all_articles:
                        debug_dir = Path('data/debug')
                        debug_dir.mkdir(parents=True, exist_ok=True)
                        Path(debug_dir / f'articles_{dr.pnu}.json').write_text(json.dumps(all_articles[:50], ensure_ascii=False, indent=2), encoding='utf-8')

                    motel_articles: List[dict] = []
                    for a in all_articles:
                        # 여러 필드 결합 후 substring 검사
                        text_parts = []
                        for k in ('articleName','articleTypeName','realEstateTypeName','tradeTypeName','buildingName','sectionName','tagList'):
                            v = a.get(k)
                            if isinstance(v,str):
                                text_parts.append(v)
                            elif isinstance(v,list):
                                text_parts.extend([str(x) for x in v])
                        if motel_key in ' '.join(text_parts):
                            motel_articles.append(a)
                    per_dong_motel = len(motel_articles)
                    total_motel += per_dong_motel
                    self.log_append(f'  motel 매칭: {per_dong_motel} / 전체 {len(all_articles)}')

                    # 상세 수집
                    detailed_rows: List[dict] = []
                    if detail_enabled and motel_articles:
                        for i, ma in enumerate(motel_articles, start=1):
                            art_no = ma.get('articleNo')
                            if not art_no:
                                continue
                            d_url = f'https://new.land.naver.com/offices?a=GM&b=A1&e=RETAIL&ad=true&articleNo={art_no}'
                            try:
                                dpage = context.new_page()
                                dpage.goto(d_url, wait_until='domcontentloaded', timeout=15000)
                                dpage.wait_for_timeout(random.randint(400,900))
                                payload = None
                                try:
                                    payload = dpage.evaluate("() => { const s=document.querySelector('script#__NEXT_DATA__'); if(s){try{return JSON.parse(s.textContent);}catch(e){}} return {title: document.title}; }")
                                except Exception as ee:  # noqa: BLE001
                                    payload = {'error': str(ee)[:120], 'title': dpage.title()}

                                # 강제 상세 fetch 옵션: 이미 네트워크 캡처 없고 payload 빈편이면 직접 /api/articles/{id} 호출
                                if self.force_detail_fetch_var.get() and str(art_no) not in detail_api_captured:
                                    try:
                                        api_url = f'https://new.land.naver.com/api/articles/{art_no}'
                                        api_res = dpage.evaluate("(u)=>fetch(u,{headers:{'Accept':'application/json','Referer':'https://new.land.naver.com/'}}).then(r=>r.text())", api_url)
                                        data_j = None
                                        try:
                                            data_j = json.loads(api_res)
                                        except Exception:
                                            data_j = {'_raw': api_res[:4000]}
                                        detail_api_captured[str(art_no)] = data_j
                                        if debug:
                                            self.log_append(f'    강제 fetch 상세 API {art_no} keys={list(data_j.keys())[:6]}')
                                        # JSONL append
                                        if self.detail_api_log_var.get():
                                            try:
                                                detail_dir = Path('data/detail_api')
                                                detail_dir.mkdir(parents=True, exist_ok=True)
                                                with open(detail_dir / 'detail_api.jsonl', 'a', encoding='utf-8') as fw:
                                                    fw.write(json.dumps({'articleNo': art_no, 'data': data_j}, ensure_ascii=False) + '\n')
                                            except Exception as fe:  # noqa: BLE001
                                                if debug:
                                                    self.log_append(f'    강제 fetch 파일쓰기 실패 {fe}')
                                    except Exception as fe2:  # noqa: BLE001
                                        if debug:
                                            self.log_append(f'    강제 fetch 실패 {art_no} {fe2}')
                                row = {
                                    'si_nm': dr.si_nm,
                                    'gu_nm': dr.gu_nm,
                                    'dn_nm': dr.dn_nm,
                                    'pnu': dr.pnu,
                                    'articleNo': art_no,
                                    'articleName': ma.get('articleName'),
                                    'realEstateTypeName': ma.get('realEstateTypeName'),
                                    'tradeTypeName': ma.get('tradeTypeName'),
                                    'floorInfo': ma.get('floorInfo'),
                                    'dealOrWarrantPrc': ma.get('dealOrWarrantPrc'),
                                    'rentPrc': ma.get('rentPrc'),
                                    # detail 우선순위: 네트워크 캡처된 상세 API > 페이지 __NEXT_DATA__
                                    'detail': detail_api_captured.get(str(art_no), payload),
                                    'detailSource': 'api' if str(art_no) in detail_api_captured else ('next_data' if payload else None),
                                }
                                # flatten (가능하면)
                                try:
                                    det = row['detail'] or {}
                                    # 상세 API 구조에 맞게 articleDetail/articlePrice/articleAddition
                                    article_price = det.get('articlePrice') if isinstance(det, dict) else None
                                    article_add = det.get('articleAddition') if isinstance(det, dict) else None
                                    article_detail = det.get('articleDetail') if isinstance(det, dict) else None
                                    article_fac = det.get('articleFacility') if isinstance(det, dict) else None
                                    article_floor = det.get('articleFloor') if isinstance(det, dict) else None
                                    article_space = det.get('articleSpace') if isinstance(det, dict) else None
                                    article_tax = det.get('articleTax') if isinstance(det, dict) else None
                                    article_realtor = det.get('articleRealtor') if isinstance(det, dict) else None
                                    if isinstance(article_price, dict):
                                        row['price_total'] = article_price.get('totalPrice') or article_price.get('dealPrice')
                                        row['price_rent'] = article_price.get('rentPrice')
                                        row['price_deposit'] = article_price.get('deposit')
                                    if isinstance(article_add, dict):
                                        row['add_supplyArea'] = article_add.get('supplyArea')
                                        row['add_exclusiveArea'] = article_add.get('exclusiveArea')
                                        row['add_direction'] = article_add.get('direction')
                                        row['add_heatType'] = article_add.get('heatType')
                                    if isinstance(article_detail, dict):
                                        row['det_exposureAddress'] = article_detail.get('exposureAddress')
                                        row['det_floorLayerName'] = article_detail.get('floorLayerName')
                                        row['det_lawUsage'] = article_detail.get('lawUsage')
                                        row['det_lat'] = article_detail.get('latitude')
                                        row['det_lon'] = article_detail.get('longitude')
                                        row['det_feature'] = article_detail.get('articleFeatureDescription')
                                    if isinstance(article_fac, dict):
                                        row['fac_directionTypeName'] = article_fac.get('directionTypeName')
                                        row['fac_usageTypeName'] = article_fac.get('usageTypeName')
                                        row['fac_buildingUseAprvYmd'] = article_fac.get('buildingUseAprvYmd')
                                        row['fac_floorAreaRatio'] = article_fac.get('floorAreaRatio')
                                        row['fac_buildingCoverageRatio'] = article_fac.get('buildingCoverageRatio')
                                    if isinstance(article_floor, dict):
                                        row['floor_up'] = article_floor.get('uppergroundFloorCount')
                                        row['floor_down'] = article_floor.get('undergroundFloorCount')
                                    if isinstance(article_space, dict):
                                        row['space_total'] = article_space.get('totalSpace')
                                        row['space_ground'] = article_space.get('groundSpace')
                                    if isinstance(article_tax, dict):
                                        row['tax_total'] = article_tax.get('totalPrice')
                                    if isinstance(article_realtor, dict):
                                        row['realtor_name'] = article_realtor.get('realtorName')
                                        row['realtor_tel'] = article_realtor.get('cellPhoneNo') or article_realtor.get('representativeTelNo')
                                except Exception:
                                    pass
                                detailed_rows.append(row)
                                if debug:
                                    self.log_append(f'    상세 OK {art_no}')
                                # RAW 저장 (옵션)
                                if self.detail_raw_save_var.get() and row.get('detail'):
                                    try:
                                        raw_dir = Path('data/detail_raw')
                                        raw_dir.mkdir(parents=True, exist_ok=True)
                                        # 개별 파일
                                        with open(raw_dir / f'{art_no}.json', 'w', encoding='utf-8') as fw:
                                            json.dump(row['detail'], fw, ensure_ascii=False, indent=2)
                                        # JSONL append (간략)
                                        with open(raw_dir / 'detail_raw.jsonl', 'a', encoding='utf-8') as fw:
                                            fw.write(json.dumps({'articleNo': art_no, 'source': row.get('detailSource'), 'detail': row['detail']}, ensure_ascii=False) + '\n')
                                        if debug:
                                            self.log_append(f'    RAW 저장 {art_no}')
                                    except Exception as re:  # noqa: BLE001
                                        if debug:
                                            self.log_append(f'    RAW 저장 실패 {art_no} {re}')
                            except Exception as de:  # noqa: BLE001
                                self.log_append(f'    상세 실패 {art_no} {de}')
                            finally:
                                try:
                                    dpage.close()
                                except Exception:
                                    pass
                    else:
                        for ma in motel_articles:
                            detailed_rows.append({
                                'si_nm': dr.si_nm,
                                'gu_nm': dr.gu_nm,
                                'dn_nm': dr.dn_nm,
                                'pnu': dr.pnu,
                                'articleNo': ma.get('articleNo'),
                                'articleName': ma.get('articleName'),
                                'realEstateTypeName': ma.get('realEstateTypeName'),
                                'tradeTypeName': ma.get('tradeTypeName'),
                                'floorInfo': ma.get('floorInfo'),
                                'dealOrWarrantPrc': ma.get('dealOrWarrantPrc'),
                                'rentPrc': ma.get('rentPrc'),
                                'detail': None,
                                'detailSource': None,
                            })

                    # 누적 결과 확정
                    self.results.extend(detailed_rows)
                    self.log_append(f'[동 완료] {dr.si_nm} {dr.gu_nm} {dr.dn_nm} 모텔 {per_dong_motel}건 (누적 {len(self.results)})')
                    self.progress['value'] = idx

                context.close()
                browser.close()

        except Exception as e:  # noqa: BLE001
            self.log_append(f'[FATAL] 브라우저 오류: {e}')
        finally:
            elapsed = time.time() - start_ts
            self.status_var.set('완료')
            self.log_append(f'[END] 총 모텔 {total_motel}건 / 레코드 {len(self.results)} / 시간 {elapsed:.1f}s')
            self.export_btn['state'] = 'normal'

    def export_csv(self):
        if not self.results:
            messagebox.showerror('오류', '저장할 결과가 없습니다.')
            return
        out_dir = Path('data')
        out_dir.mkdir(exist_ok=True)
        ts = time.strftime('%Y%m%d_%H%M%S')
        out_path = out_dir / f'gui_collect_{ts}.csv'
        # Decide columns
        # detail flatten 일부 필드만
        cols = ['si_nm','gu_nm','dn_nm','pnu','articleNo','articleName','realEstateTypeName','tradeTypeName','floorInfo','dealOrWarrantPrc','rentPrc','hasDetail']
        # detailSource 추가
        if 'detailSource' in (self.results[0] if self.results else {}):
            cols.append('detailSource')
        # flatten 컬럼 동적 추가 (존재하는 항목만)
        flatten_candidates = [
            'price_total','price_rent','price_deposit',
            'add_supplyArea','add_exclusiveArea','add_direction','add_heatType',
            'det_exposureAddress','det_floorLayerName','det_lawUsage','det_lat','det_lon','det_feature',
            'fac_directionTypeName','fac_usageTypeName','fac_buildingUseAprvYmd','fac_floorAreaRatio','fac_buildingCoverageRatio',
            'floor_up','floor_down','space_total','space_ground','tax_total','realtor_name','realtor_tel'
        ]
        existing_keys = set().union(*(r.keys() for r in self.results)) if self.results else set()
        for fk in flatten_candidates:
            if fk in existing_keys:
                cols.append(fk)
        with open(out_path, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(cols)
            for r in self.results:
                row_out = [
                    r.get('si_nm'), r.get('gu_nm'), r.get('dn_nm'), r.get('pnu'), r.get('articleNo'), r.get('articleName'),
                    r.get('realEstateTypeName'), r.get('tradeTypeName'), r.get('floorInfo'), r.get('dealOrWarrantPrc'),
                    r.get('rentPrc'), 1 if r.get('detail') else 0
                ]
                if 'detailSource' in cols:
                    row_out.append(r.get('detailSource'))
                for fk in flatten_candidates:
                    if fk in cols:
                        row_out.append(r.get(fk))
                if self.detail_json_column_var.get():
                    # 마지막에 전체 detail JSON (minified)
                    try:
                        row_out.append(json.dumps(r.get('detail'), ensure_ascii=False, separators=(',',':')) if r.get('detail') else '')
                    except Exception:
                        row_out.append('')
                w.writerow(row_out)
        if self.detail_json_column_var.get():
            self.log_append('[CSV] detailJson 컬럼 포함')
        self.log_append(f'[CSV] 저장: {out_path}')
        messagebox.showinfo('저장 완료', str(out_path))


def main():
    root = tk.Tk()
    gui = CollectorGUI(root, CSV_PATH_DEFAULT)
    root.mainloop()

if __name__ == '__main__':
    main()
