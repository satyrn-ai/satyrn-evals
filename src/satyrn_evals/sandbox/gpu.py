"""Select the NVIDIA GPU device node for one Linux run."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import TextIO

_DEVICE_NAME = re.compile(r"^nvidia([0-9]+)$")


def available_nvidia_devices(dev_root: Path = Path("/dev")) -> tuple[int, ...]:
    """Return the sorted NVIDIA GPU indices that the host exposes."""
    try:
        entries = tuple(dev_root.iterdir())
    except OSError:
        return ()
    indices: list[int] = []
    for entry in entries:
        match = _DEVICE_NAME.fullmatch(entry.name)
        if match is not None:
            indices.append(int(match.group(1)))
    return tuple(sorted(indices))


def select_nvidia_device(
    index: int | None,
    devices: Sequence[int],
    *,
    stdin: TextIO | None = None,
    prompt: TextIO | None = None,
) -> str:
    """Return the selected device path, or raise a clear selection error."""
    available = ", ".join(str(device) for device in devices)
    if not devices:
        raise ValueError(
            "No NVIDIA GPU device nodes were found in /dev. "
            "Expose /dev/nvidia[0-9]+ in the container."
        )
    if index is not None:
        if index not in devices:
            raise ValueError(
                f"GPU device index {index} is not available. "
                f"Available NVIDIA device indices: {available}."
            )
        return f"/dev/nvidia{index}"
    if len(devices) == 1:
        return f"/dev/nvidia{devices[0]}"
    output = prompt if prompt is not None else sys.stderr
    if stdin is not None and stdin.isatty():
        print(
            f"Available NVIDIA GPU device indices: {available}. "
            "Enter the GPU device index: ",
            end="",
            file=output,
            flush=True,
        )
        response = stdin.readline().strip()
        try:
            selected = int(response)
        except ValueError as error:
            raise ValueError(
                f"GPU device index must be one of: {available}."
            ) from error
        if selected not in devices:
            raise ValueError(
                f"GPU device index {selected} is not available. "
                f"Available NVIDIA device indices: {available}."
            )
        return f"/dev/nvidia{selected}"
    raise ValueError(
        f"Multiple NVIDIA GPU device nodes are available: {available}. "
        "Pass --gpu-device <index> to select one."
    )
