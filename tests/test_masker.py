import io

from PIL import Image

from app.masker import render, to_png_bytes


def test_solid_masks_inside_only():
    img = Image.new("RGB", (100, 100), "white")
    out = render(img, [[20, 20, 30, 10]], "solid", padding=0)
    assert out.getpixel((25, 25)) == (0, 0, 0)
    assert out.getpixel((10, 10)) == (255, 255, 255)
    assert img.getpixel((25, 25)) == (255, 255, 255)   # 원본은 그대로


def test_padding_and_clipping():
    img = Image.new("RGB", (50, 50), "white")
    out = render(img, [[45, 45, 20, 20]], "solid", padding=4)
    assert out.getpixel((49, 49)) == (0, 0, 0)
    assert out.getpixel((42, 42)) == (0, 0, 0)


def test_pixelate_and_blur_change_pixels():
    img = Image.new("RGB", (100, 100), "white")
    for x in range(0, 100, 2):
        for y in range(40, 60):
            img.putpixel((x, y), (0, 0, 0))
    for style in ("pixelate", "blur"):
        out = render(img, [[0, 40, 100, 20]], style, padding=0)
        assert out.crop((0, 40, 100, 60)).tobytes() != img.crop((0, 40, 100, 60)).tobytes()


def test_png_has_no_metadata():
    img = Image.new("RGB", (10, 10), "white")
    img.info["exif"] = b"Exif\x00\x00fake"
    data = to_png_bytes(img)
    back = Image.open(io.BytesIO(data))
    assert "exif" not in back.info
