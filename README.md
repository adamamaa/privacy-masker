# 캡처 개인정보 가리기

캡처 이미지 속 이름·전화번호·계좌번호 같은 개인정보를 자동으로 찾아 한 번에 가리는 Windows용 로컬 도구입니다.
이미지는 이 컴퓨터 밖으로 나가지 않고, 외부 AI 서비스도 쓰지 않습니다. 글자 읽기(OCR)는 Windows에 내장된 기능을 씁니다.

## 팀원용: 내 컴퓨터로 받기

필요한 것: Windows 10·11, [Python 3.10 이상](https://www.python.org/downloads/windows/) (설치 화면에서 **Add python.exe to PATH** 체크).

**방법 A — Git을 쓰는 경우**

```powershell
cd $HOME\Documents
git clone https://github.com/adamamaa/privacy-masker.git
cd privacy-masker
.\setup.bat
```

**방법 B — Git이 없는 경우**

1. 이 저장소 페이지에서 초록색 **Code** 버튼 → **Download ZIP**
2. 압축을 원하는 곳(예: 문서 폴더)에 풀기
3. 폴더 안의 `setup.bat` 더블클릭

최신 버전 받기: 방법 A는 폴더에서 `git pull`, 방법 B는 ZIP을 다시 받아 덮어쓰기. (`data/settings.json` 에 저장한 내 정보는 git에 올라가지 않으니 덮어써도 남습니다.)

## 처음 한 번: 설치

1. 이 폴더에서 `setup.bat` 을 더블클릭합니다.
   - 가상환경(.venv)을 만들고, 필요한 패키지를 설치하고, 환경 점검까지 합니다.
2. 마지막에 `모두 통과했습니다` 가 나오면 끝입니다.

직접 하고 싶다면 PowerShell 에서:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-dev.txt
python scripts\check_env.py
```

> Anaconda 가 깔려 있으면 `python` 이 conda 쪽을 가리킬 수 있습니다. 가상환경은 꼭 `py -3.11` 로 만드세요.

### 한국어 OCR 설치 (점검에서 "한국어 OCR 사용 가능 여부" 가 실패할 때만)

PowerShell 을 **관리자 권한**으로 열고:

```powershell
Get-WindowsCapability -Online | Where-Object { $_.Name -Like 'Language.OCR*' }
Add-WindowsCapability -Online -Name "Language.OCR~~~ko-KR~0.0.1.0"
```

설치 후 `setup.bat` 을 다시 실행하세요.

## 실행

`run.bat` 을 더블클릭하면 브라우저에 `http://127.0.0.1:8765` 가 열립니다. 끌 때는 검은 창을 닫으세요.

1. 이미지를 끌어다 놓거나, `Win+Shift+S` 로 캡처한 뒤 `Ctrl+V` 로 붙여넣습니다. 여러 장도 됩니다.
2. 개인정보 위치에 색 박스가 그려집니다. 박스를 클릭하면 가림을 켜고 끕니다. 놓친 곳은 빈 곳을 드래그해서 직접 가립니다.
3. `현재 이미지 복사` / `현재 이미지 저장` / `전체 ZIP 저장` 을 누릅니다.

| 단축키 | 동작 |
| --- | --- |
| `Ctrl+V` | 이미지 붙여넣기 |
| `← →` | 이전/다음 이미지 |
| `Space` 누르고 있기 | 가린 결과 미리보기 |
| `Ctrl+C` | 현재 이미지 복사 |
| `Delete` | 선택한 직접 지정 박스 삭제 |

**설정**에서 내 이름·번호·주소를 "내 정보"로 등록하면 항상 찾아서 가립니다. 이 정보는 이 폴더의 `data/settings.json` 에만 저장됩니다.

## 알아둘 한계

- 자동 탐지는 100%가 아닙니다. **저장하기 전에 결과 보기로 한 번 확인하세요.**
- 사람 이름은 "예금주: ○○○", "○○○님" 같은 형태만 찾습니다. 자주 가리는 이름은 "내 정보"나 "사용자 키워드"에 등록하세요.
- 손글씨, 사진 속 글자, 얼굴·프로필 사진은 찾지 못합니다. 드래그로 직접 가리세요.
- 모자이크·블러는 작은 글자가 복원될 수 있습니다. 검은 박스가 가장 안전합니다.

## 개발자용

```powershell
.\.venv\Scripts\Activate.ps1
pytest -q                                     # 자동 테스트 (OCR 없이 동작)
python scripts\make_samples.py                # 가짜 캡처 샘플 다시 만들기 (맑은 고딕)
python -m app.ocr.windows_ocr tests\samples\delivery.png   # OCR 결과 확인
python -m app.cli tests\samples\delivery.png -o out.png    # 화면 없이 탐지+가림
```

자주 생기는 문제:

| 증상 | 해결 |
| --- | --- |
| `ModuleNotFoundError: winrt...` | 가상환경을 켰는지 확인하고 `pip install -r requirements.txt` 다시 실행. `pip list \| findstr winrt` 로 winrt 패키지 버전이 모두 같은지 확인 |
| 작은 글자를 못 읽음 | `app/config.py` 의 `UPSCALE_IF_WIDTH_BELOW` 를 1600 정도로 올리기 |
| 클립보드 복사 실패 | 주소가 `http://127.0.0.1:8765` 인지 확인. 안 되면 저장 버튼 사용 |
| 포트 8765 사용 중 | 이미 켜져 있는지 확인. 아니면 `app/config.py` 와 `run.bat` 의 포트 변경 |
