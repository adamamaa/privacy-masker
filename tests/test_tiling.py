from PIL import Image

from app.ocr.windows_ocr import run_tiled


def test_long_image_tiles_and_maps_back():
    # 1500 x 5000 이미지, 원본 좌표 y=4500 에 "끝줄" 이 있다고 가정
    img = Image.new("RGB", (1500, 5000), "white")
    calls = []

    def fake_tile(tile):
        calls.append(tile.size)
        # 각 타일의 y 범위를 알 수 없으므로 타일 높이 기준으로 맨 아래 근처에 한 줄씩 돌려줌
        return [[("줄", 10.0, float(tile.size[1] - 50), 40.0, 20.0)]]

    res = run_tiled(img, max_dim=2000, ocr_tile=fake_tile, upscale_below=1200, overlap=200)
    assert len(calls) == 3                      # 0, 1800, 3600
    assert all(h <= 2000 for _, h in calls)
    assert res.width == 1500 and res.height == 5000
    assert max(ln.box[1] for ln in res.lines) > 4800


def test_small_image_upscaled_then_mapped():
    img = Image.new("RGB", (500, 300), "white")
    seen = []

    def fake_tile(tile):
        seen.append(tile.size)
        return [[("글자", 100.0, 100.0, 50.0, 20.0)]]   # 2배 확대된 좌표

    res = run_tiled(img, max_dim=10000, ocr_tile=fake_tile)
    assert seen == [(1000, 600)]
    assert res.lines[0].words[0].box == (50, 50, 25, 10)


def test_overlap_duplicates_removed():
    img = Image.new("RGB", (1500, 3000), "white")

    def fake_tile(tile):
        # 모든 타일이 같은 원본 위치(겹침 구간)를 읽었다고 흉내
        return [[("중복", 10.0, 1850.0 - (0 if tile.size[1] == 2000 else 1800), 40.0, 20.0)]]

    res = run_tiled(img, max_dim=2000, ocr_tile=fake_tile, overlap=200)
    assert len(res.lines) == 1
