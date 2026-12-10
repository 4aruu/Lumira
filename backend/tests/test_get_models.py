"""get_models.py: speech models are downloaded once, verified, and never left half-installed."""

import hashlib
import http.server
import io
import tarfile
import threading

import pytest

NAME = "tiny-model"


def _archive(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:bz2") as tar:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


@pytest.fixture
def download(request):
    """Serve bytes over HTTP; returns (url_for(bytes), list of requested paths)."""
    files: dict[str, bytes] = {}
    requested: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            requested.append(self.path)
            if self.path.startswith("/go/"):  # GitHub redirects to its file host
                self.send_response(302)
                self.send_header("Location", self.path.replace("/go/", "/file/"))
                self.end_headers()
                return
            body = files[self.path.rsplit("/", 1)[-1]]
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def _serve(body: bytes) -> str:
        files["model.tar.bz2"] = body
        return f"http://127.0.0.1:{server.server_address[1]}/go/model.tar.bz2"

    yield _serve, requested
    server.shutdown()
    server.server_close()


def _model(url: str, body: bytes):
    from get_models import SpeechModel

    return SpeechModel(NAME, url, hashlib.sha256(body).hexdigest())


def test_a_model_is_downloaded_and_unpacked(download, tmp_path):
    from get_models import install

    serve, _ = download
    body = _archive({f"{NAME}/model.onnx": b"weights"})
    install(_model(serve(body), body), tmp_path / "models")
    assert (tmp_path / "models" / NAME / "model.onnx").read_bytes() == b"weights"
    assert [p.name for p in (tmp_path / "models").iterdir()] == [NAME]  # no leftovers


def test_an_installed_model_is_not_downloaded_again(download, tmp_path):
    from get_models import install

    serve, requested = download
    body = _archive({f"{NAME}/model.onnx": b"weights"})
    model = _model(serve(body), body)
    (tmp_path / NAME).mkdir()
    install(model, tmp_path)
    assert requested == []


def test_a_tampered_download_is_refused_and_removed(download, tmp_path):
    from get_models import ModelError, SpeechModel, install

    serve, _ = download
    url = serve(_archive({f"{NAME}/model.onnx": b"evil"}))
    with pytest.raises(ModelError, match="checksum"):
        install(SpeechModel(NAME, url, "0" * 64), tmp_path / "models")
    assert list((tmp_path / "models").iterdir()) == []


def test_files_outside_the_model_folder_are_refused(download, tmp_path):
    from get_models import ModelError, install

    serve, _ = download
    body = _archive({"../evil.txt": b"x"})
    with pytest.raises(ModelError):
        install(_model(serve(body), body), tmp_path / "models")
    assert not (tmp_path / "evil.txt").exists()
    assert not (tmp_path / "models" / NAME).exists()


def test_no_internet_is_explained(tmp_path):
    from get_models import ModelError, SpeechModel, install

    with pytest.raises(ModelError, match="download"):
        install(SpeechModel(NAME, "http://127.0.0.1:9/x.tar.bz2", "0" * 64), tmp_path / "models")
    assert list((tmp_path / "models").iterdir()) == []


def test_every_listed_model_has_a_secure_address_and_a_checksum():
    import re

    from get_models import MODELS

    assert MODELS
    for model in MODELS:
        assert model.url.startswith("https://github.com/k2-fsa/sherpa-onnx/releases/download/")
        assert re.fullmatch(r"[0-9a-f]{64}", model.sha256)
        assert model.url.endswith(f"/{model.name}.tar.bz2")
