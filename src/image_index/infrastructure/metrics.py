from __future__ import annotations

import ctypes
import sys
from contextlib import suppress
from ctypes import wintypes

import psutil

from image_index.domain.models import SystemStatus

try:
    import pynvml
except ImportError:  # pragma: no cover - dependency is optional at runtime
    pynvml = None  # type: ignore[assignment]


def windows_reduced_motion() -> bool:
    if sys.platform != "win32":
        return False
    spi_get_client_area_animation = 0x1042
    enabled = wintypes.BOOL()
    try:
        result = ctypes.windll.user32.SystemParametersInfoW(  # type: ignore[attr-defined]
            spi_get_client_area_animation,
            0,
            ctypes.byref(enabled),
            0,
        )
    except (AttributeError, OSError):
        return False
    return bool(result) and not bool(enabled.value)


class LocalSystemMetrics:
    def __init__(self) -> None:
        self._gpu_handle: object | None = None
        if pynvml is not None:
            try:
                pynvml.nvmlInit()
                self._gpu_handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            except pynvml.NVMLError:
                self._gpu_handle = None

    def sample(self, *, queue_depth: int, remote_paused: bool) -> SystemStatus:
        gpu_percent: float | None = None
        gpu_memory_percent: float | None = None
        if pynvml is not None and self._gpu_handle is not None:
            try:
                utilization = pynvml.nvmlDeviceGetUtilizationRates(self._gpu_handle)
                memory = pynvml.nvmlDeviceGetMemoryInfo(self._gpu_handle)
                gpu_percent = float(utilization.gpu)
                gpu_memory_percent = 100.0 * float(memory.used) / float(memory.total)
            except pynvml.NVMLError:
                self._gpu_handle = None
        return SystemStatus(
            cpu_percent=float(psutil.cpu_percent(interval=None)),
            ram_percent=float(psutil.virtual_memory().percent),
            gpu_percent=gpu_percent,
            gpu_memory_percent=gpu_memory_percent,
            database_state="WAL / READY",
            queue_depth=queue_depth,
            remote_paused=remote_paused,
        )

    def close(self) -> None:
        if pynvml is not None and self._gpu_handle is not None:
            with suppress(pynvml.NVMLError):
                pynvml.nvmlShutdown()
            self._gpu_handle = None
