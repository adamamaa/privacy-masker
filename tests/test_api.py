import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import pipeline, settings_store
from app.config import TMP_DIR
from tests.helpers import make_ocr


class FakeEngine:
    name = "fake"

    def recognize(self, image):
        return make_ocr(["홍길동 010-1234-5678", "국민은행 123456-01-123456"])


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "DATA_DIR", tmp_path)
    pipeline.set_engine(FakeEngine())
    from app.main import app
    with TestClient(app) as c:
        yield c
    pipeline.set_engine(None)


def png_bytes(w=400, h=200):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, "PNG")
    return buf.getvalue()


def test_full_flow(client):
    assert client.get("/api/health").json()["ocr_ready"] is True
    r = client.post("/api/images", files=[("files", ("a.png", png_bytes(), "image/png")),
                                          ("files", ("b.txt", b"hello", "text/plain"))])
    body = r.json()
    assert len(body["images"]) == 1 and len(body["rejected"]) == 1
    iid = body["images"][0]["image_id"]

    d = client.post(f"/api/images/{iid}/detect").json()
    cats = {f["category"] for f in d["findings"]}
    assert {"phone_mobile", "account"} <= cats

    boxes = [f["box"] for f in d["findings"] if f["checked"]]
    r = client.post(f"/api/images/{iid}/render", json={"boxes": boxes, "style": "solid"})
    assert r.headers["content-type"] == "image/png"

    m = client.post("/api/same-text", json={"text": "홍길동"}).json()
    assert iid in m["matches"]

    z = client.post("/api/export", json={"items": [{"image_id": iid, "boxes": boxes}], "style": "solid"})
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert names == ["a_masked.png"]

    s = client.put("/api/settings", json={"my_info": [{"kind": "name", "value": "홍길동"}],
                                          "custom_keywords": [], "disabled_categories": [],
                                          "default_style": "solid"}).json()
    assert s["my_info"][0]["value"] == "홍길동"
    rd = client.post("/api/redetect").json()["findings"][iid]
    assert any(f["category"] == "my_info" for f in rd)

    assert client.delete("/api/session").json()["ok"]
    assert client.post(f"/api/images/{iid}/detect").status_code == 404
    assert not any(TMP_DIR.rglob("*.png"))


def test_index_served(client):
    assert client.get("/").status_code == 200
