"""환경 점검. 실행: python scripts\\check_env.py"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ok_all = True


def report(ok: bool, msg: str, fix: str = "") -> None:
    global ok_all
    print(("[통과] " if ok else "[실패] ") + msg)
    if not ok:
        ok_all = False
        if fix:
            print("       → 해결: " + fix)


def main() -> int:
    v = sys.version_info
    report(v[:2] >= (3, 10), f"Python 버전 {v.major}.{v.minor}.{v.micro}",
           "py -3.11 -m venv .venv 로 가상환경을 다시 만드세요. (3.11 이 아니어도 3.10 이상이면 대체로 동작합니다)")
    report(sys.platform == "win32", f"운영체제 {sys.platform}", "이 도구는 Windows 전용입니다.")

    try:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine as WinOcr
        report(True, "winrt 패키지 불러오기")
    except Exception as e:  # noqa: BLE001
        report(False, f"winrt 패키지 불러오기 ({e})",
               "가상환경을 켠 뒤 pip install -r requirements.txt 를 실행하세요.")
        return 1

    tags = [lang.language_tag for lang in WinOcr.available_recognizer_languages]
    print("       설치된 OCR 언어: " + (", ".join(tags) or "(없음)"))
    ko = any(WinOcr.is_language_supported(Language(t)) for t in ("ko-KR", "ko"))
    report(ko, "한국어 OCR 사용 가능 여부",
           "PowerShell(관리자)에서 Add-WindowsCapability -Online -Name \"Language.OCR~~~ko-KR~0.0.1.0\"")
    if not ko:
        return 1
    print(f"       max_image_dimension = {WinOcr.max_image_dimension}")

    from PIL import Image, ImageDraw, ImageFont

    from app.ocr.windows_ocr import WindowsOcrEngine

    font_path = Path("C:/Windows/Fonts/malgun.ttf")
    font = ImageFont.truetype(str(font_path), 32) if font_path.exists() else ImageFont.load_default()
    img = Image.new("RGB", (800, 200), "white")
    ImageDraw.Draw(img).text((30, 70), "홍길동 010-0000-0000", fill="black", font=font)

    eng = WindowsOcrEngine()
    t = time.perf_counter()
    res = eng.recognize(img)
    ms = (time.perf_counter() - t) * 1000
    text = " / ".join(ln.text for ln in res.lines)
    print(f"       읽은 글자: {text}  ({ms:.0f}ms)")
    compact = text.replace(" ", "")
    report("010-0000-0000" in compact or "01000000000" in compact.replace("-", ""),
           "실제 OCR 테스트 (010-0000-0000 읽기)",
           "읽은 글자가 이상하면 이 출력 전체를 개발자(Claude)에게 보여주세요.")

    print()
    print("모두 통과했습니다. run.bat 으로 실행하세요." if ok_all else "실패 항목을 먼저 해결하세요.")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
