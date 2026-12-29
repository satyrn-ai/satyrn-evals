"""Prove Linux NVIDIA device discovery and selection."""

from __future__ import annotations

from io import StringIO
from pathlib import Path
from typing import override

import pytest

from satyrn_evals.sandbox.gpu import available_nvidia_devices, select_nvidia_device


class _Terminal(StringIO):
    @override
    def isatty(self) -> bool:
        return True


def test_available_nvidia_devices_lists_sorted_device_indices(tmp_path: Path) -> None:
    for name in ("nvidia5", "nvidia0", "nvidiactl", "other"):
        (tmp_path / name).touch()

    assert available_nvidia_devices(tmp_path) == (0, 5)


def test_single_device_is_selected_without_a_prompt() -> None:
    assert select_nvidia_device(None, (5,)) == "/dev/nvidia5"


def test_explicit_device_index_is_selected() -> None:
    assert select_nvidia_device(1, (0, 1)) == "/dev/nvidia1"


def test_missing_device_fails() -> None:
    with pytest.raises(ValueError, match="No NVIDIA GPU device nodes"):
        select_nvidia_device(None, ())


@pytest.mark.parametrize("index", [2, -1])
def test_unknown_device_index_lists_available_indices(index: int) -> None:
    with pytest.raises(ValueError, match="Available NVIDIA device indices: 0, 1"):
        select_nvidia_device(index, (0, 1))


def test_multiple_devices_without_terminal_fails() -> None:
    with pytest.raises(ValueError, match="Pass --gpu-device"):
        select_nvidia_device(None, (0, 1), stdin=StringIO("0\n"))


def test_multiple_devices_prompt_once_on_terminal() -> None:
    stdin = _Terminal("1\n")
    prompt = StringIO()

    selected = select_nvidia_device(None, (0, 1), stdin=stdin, prompt=prompt)

    assert selected == "/dev/nvidia1"
    assert "Available NVIDIA GPU device indices: 0, 1" in prompt.getvalue()
    assert stdin.read() == ""
