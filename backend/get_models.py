"""Download Lumira's speech models into DATA_DIR/models. Safe to run again.

Run from backend/ by scripts/setup.ps1. After this, Lumira needs no internet for speech.
"""

import hashlib
import shutil
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

import httpx

from core.config import StorageSettings

_RELEASES = "https://github.com/k2-fsa/sherpa-onnx/releases/download"


class ModelError(Exception):
    """A model could not be installed. The message is shown as is."""


@dataclass(frozen=True)
class SpeechModel:
    name: str  # also the folder inside the archive
    url: str
    sha256: str


# Hears visitors. English only. NVIDIA Open Model License.
PARAKEET = SpeechModel(
    "sherpa-onnx-nemo-parakeet-unified-en-0.6b-int8-non-streaming",
    f"{_RELEASES}/asr-models/sherpa-onnx-nemo-parakeet-unified-en-0.6b-int8-non-streaming.tar.bz2",
    "99f63605b3a85a54c250c0869670a687b7d6598a47bf2421515e1f839a76e150",
)

# Speaks answers. Ten English-capable voices. OpenRAIL licence.
SUPERTONIC = SpeechModel(
    "sherpa-onnx-supertonic-3-tts-int8-2026-05-11",
    f"{_RELEASES}/tts-models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2",
    "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427",
)

MODELS = (PARAKEET, SUPERTONIC)


def install(model: SpeechModel, models_dir: Path) -> None:
    """Download, verify and unpack a model. It appears in models_dir only once complete."""
    target = models_dir / model.name
    if target.exists():
        print(f"{model.name}: already installed")
        return
    models_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=models_dir, prefix=".download-") as work:
        archive = Path(work) / "model.tar.bz2"
        _download(model, archive)
        try:
            with tarfile.open(archive) as tar:
                tar.extractall(work, filter="data")  # refuses paths outside `work`
            shutil.move(Path(work) / model.name, target)
        except (tarfile.TarError, OSError) as exc:
            raise ModelError(f"{model.name} could not be unpacked: {exc}") from exc
    print(f"{model.name}: installed")


def _download(model: SpeechModel, archive: Path) -> None:
    print(f"{model.name}: downloading", flush=True)
    digest = hashlib.sha256()
    try:
        with (
            httpx.stream("GET", model.url, follow_redirects=True, timeout=60) as response,
            archive.open("wb") as file,
        ):
            response.raise_for_status()
            for chunk in response.iter_bytes(1 << 20):
                digest.update(chunk)
                file.write(chunk)
    except httpx.HTTPError as exc:
        raise ModelError(f"{model.name} could not be downloaded: {exc}") from exc
    if digest.hexdigest() != model.sha256:
        raise ModelError(f"{model.name} was refused: its checksum is not the expected one")


def main() -> int:
    try:
        for model in MODELS:
            install(model, StorageSettings().data_dir / "models")
    except ModelError as exc:
        print(exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
