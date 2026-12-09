"""Windows: `import pymmcore` before Qt protects device adapters from Qt's old
msvcp140.dll (micro-manager/pymmcore#119, pymmcore-plus/pymmcore-nano#110).

Only meaningful against a built wheel (which bundles a renamed msvcp140.dll, so the
extension module itself doesn't load the system one).  cibuildwheel runs these.
"""

from __future__ import annotations

import ctypes
import subprocess
import sys
from importlib.util import find_spec

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="windows only")

LOADED_FROM = """
import ctypes, ctypes.wintypes, pathlib
import pymmcore
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.GetModuleHandleW.restype = ctypes.wintypes.HMODULE
handle = k32.GetModuleHandleW("msvcp140.dll")
buf = ctypes.create_unicode_buffer(32768)
if handle:
    k32.GetModuleFileNameW(ctypes.wintypes.HMODULE(handle), buf, len(buf))
print("LOADED_FROM:" + buf.value)
"""

QT_THEN_ADAPTER = """
import pymmcore
from PyQt5.QtWidgets import QApplication
from mm_test_adapters import device_adapter_path

app = QApplication([])
core = pymmcore.CMMCore()
core.setDeviceAdapterSearchPaths([str(device_adapter_path())])
core.loadDevice("Camera", "DemoCamera", "DCam")
core.initializeAllDevices()
core.setCameraDevice("Camera")
core.snapImage()
print(core.getImage().shape)
core.unloadAllDevices()
"""


def _run(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=120
    )


def test_import_loads_system_msvcp140() -> None:
    result = _run(LOADED_FROM)
    assert result.returncode == 0, result.stderr
    # (an editable install may print rebuild output to stdout first)
    lines = [ln for ln in result.stdout.splitlines() if ln.startswith("LOADED_FROM:")]
    loaded = lines[-1].removeprefix("LOADED_FROM:").strip().lower()
    sysdir = ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetSystemDirectoryW(sysdir, len(sysdir))  # type: ignore
    assert loaded.startswith(sysdir.value.lower()), f"msvcp140 loaded from {loaded!r}"


@pytest.mark.skipif(find_spec("PyQt5") is None, reason="needs PyQt5")
def test_pyqt5_after_pymmcore_then_device_adapter() -> None:
    result = _run(QT_THEN_ADAPTER)
    # a mismatched msvcp140.dll crashes with an access violation (0xC0000005)
    assert result.returncode == 0, (
        f"exit code {result.returncode:#x}\n{result.stdout}\n{result.stderr}"
    )
