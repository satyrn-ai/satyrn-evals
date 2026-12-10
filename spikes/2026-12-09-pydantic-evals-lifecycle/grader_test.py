from pathlib import Path
import os


def workspace() -> Path:
    return Path(os.environ["SPIKE_WORKSPACE"])


def test_artifact_exists() -> None:
    assert (workspace() / "artifact.txt").is_file()


def test_artifact_contents() -> None:
    assert (workspace() / "artifact.txt").read_text(encoding="utf-8") == "satyrn\n"
