from pathlib import Path

HOST = "127.0.0.1"
PORT = 8765
BASE_DIR = Path(__file__).resolve().parent.parent
TMP_DIR = BASE_DIR / "tmp"
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
SETTINGS_FILE = DATA_DIR / "settings.json"

MAX_FILES_PER_UPLOAD = 50
MAX_FILE_BYTES = 20 * 1024 * 1024
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
MASK_PADDING_PX = 4
UPSCALE_IF_WIDTH_BELOW = 1200   # 작은 이미지는 2배 키워서 OCR
TILE_OVERLAP_PX = 200           # 긴 이미지 분할 시 겹침
