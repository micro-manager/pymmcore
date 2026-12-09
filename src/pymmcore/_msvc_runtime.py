"""Preload the system-installed Microsoft Visual C++ runtime DLLs (Windows only).

On Windows, a DLL of a given basename is only loaded once per process.  If another
package (e.g. PyQt5) loads an old copy of a Visual C++ runtime DLL first, device
adapters (separate DLLs that import these runtimes by name) get that old copy, which
can crash (micro-manager/pymmcore#119, pymmcore-plus/pymmcore-nano#110).

pymmcore's own extension module is safe either way, because the Windows wheels
bundle a renamed copy of msvcp140.dll.  Preloading the system runtimes here (before
the extension module is imported) makes `import pymmcore` before Qt protect the
device adapters too.  This relies on the Visual C++ Redistributable being installed
(the Micro-Manager installer does that); if it isn't, this is a no-op.

The list covers the runtimes used by pymmcore and the device adapters and/or bundled
by PyQt.  The full list is at
https://learn.microsoft.com/en-us/cpp/windows/determining-which-dlls-to-redistribute
(Adapted from pymmcore-plus/pymmcore-gui#94.)
"""

from __future__ import annotations

import contextlib
import ctypes
import sys

MSVC_RUNTIMES = (
    "concrt140",
    "msvcp140",
    "msvcp140_1",
    "msvcp140_2",
    "vcruntime140",
    "vcruntime140_1",
)

if sys.platform == "win32":
    for dll in MSVC_RUNTIMES:
        with contextlib.suppress(OSError):
            ctypes.WinDLL(dll)
