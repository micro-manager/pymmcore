"""Compare pymmcore (nanobind) against the last SWIG release, pymmcore 12.5.1.75.0.

Throwaway check for the SWIG -> nanobind switch (micro-manager/pymmcore#187).
Each binding must be installed in its own environment (both import as `pymmcore`),
e.g. (from the repo root):

    uv run --isolated --no-project --with pymmcore==12.5.1.75.0 \
        --with "mm-test-adapters~=75.0" \
        python scripts/swig_diff/swig_diff.py dump swig.json
    uv run --isolated --no-project --with <nanobind pymmcore> \
        --with "mm-test-adapters~=75.0" \
        python scripts/swig_diff/swig_diff.py dump nano.json
    uv run --isolated --no-project --with numpy \
        python scripts/swig_diff/swig_diff.py compare swig.json nano.json

`dump` runs the same calls against the demo config and records, for each one, the
result's type and value (arrays: dtype, shape, strides, flags) or the exception
class.  `compare` fails on any difference that isn't one of the intentional
differences listed in the README.
"""

from __future__ import annotations

import enum
import gc
import hashlib
import json
import os
import sys
import time
import warnings
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:
    from collections.abc import Callable

DEMO_CFG = Path(__file__).parent / "MMConfig_demo.cfg"

# ---------------------------------------------------------------------------
# dump
# ---------------------------------------------------------------------------


def describe(obj: Any, depth: int = 0) -> Any:
    """JSON-able description of a return value."""
    if isinstance(obj, np.ndarray):
        return {
            "type": "ndarray",
            "dtype": str(obj.dtype),
            "shape": list(obj.shape),
            "strides": list(obj.strides),
            "c_contiguous": bool(obj.flags.c_contiguous),
            "writeable": bool(obj.flags.writeable),
        }
    if obj is None or isinstance(obj, (bool, int, float, str)):
        out = {"type": type(obj).__name__, "value": obj}
        if isinstance(obj, enum.IntEnum):
            out["value"] = int(obj)
            out["intenum"] = True
        return out
    if isinstance(obj, bytes):
        return {"type": "bytes", "value": obj.hex()}
    if isinstance(obj, (list, tuple)):
        return {
            "type": type(obj).__name__,
            "items": [describe(x, depth + 1) for x in obj] if depth < 3 else "...",
        }
    if isinstance(obj, dict):
        return {
            "type": "dict",
            "items": {str(k): describe(v, depth + 1) for k, v in obj.items()},
        }
    return {"type": type(obj).__name__}


# values that depend on the environment, not the binding
ENV_DEPENDENT = {"core.getDeviceAdapterSearchPaths()"}


def outcome(fn: Callable[[], Any]) -> dict:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            result = fn()
    except Exception as e:
        return {
            "raises": type(e).__name__,
            "mro": [k.__name__ for k in type(e).__mro__],
        }
    return {"returns": describe(result)}


def rgb_digest(img: Any) -> str:
    """Hash of an RGB image normalized to (h, w, 3) RGB, whichever binding made it."""
    if img.ndim == 2:  # SWIG: packed BGRA (uint32) or BGRA16 (uint64)
        chan = np.uint8 if img.dtype == np.uint32 else np.uint16
        img = img.view(chan).reshape(*img.shape, 4)[..., 2::-1]  # BGRA -> RGB
    return hashlib.sha256(np.ascontiguousarray(img).tobytes()).hexdigest()


def new_core(pymmcore: Any, adapter_path: str) -> Any:
    core = pymmcore.CMMCore()
    core.setDeviceAdapterSearchPaths([adapter_path])
    core.loadSystemConfiguration(str(DEMO_CFG))
    return core


GETTER_PREFIXES = ("get", "is", "has", "supports", "debugLogEnabled", "stderrLog")
# getters that block, need hardware, or change state; covered by explicit cases
SKIP_GETTERS = {
    "getImage",
    "getLastImage",
    "popNextImage",
    "getLastImageMD",
    "popNextImageMD",
    "getNBeforeLastImageMD",
    "getImageBufferSize",  # covered below with a camera snapped
    "getCircularBufferMemoryFootprint",
}


def zero_arg_getters(core: Any) -> list[str]:
    names = []
    for name in dir(type(core)):
        if name.startswith("_") or name in SKIP_GETTERS:
            continue
        if name.startswith(GETTER_PREFIXES) and callable(getattr(core, name)):
            names.append(name)
    return sorted(names)


def run_cases(pymmcore: Any, adapter_path: str) -> dict[str, dict]:
    core = new_core(pymmcore, adapter_path)
    cases: dict[str, Callable[[], Any]] = {}

    # --- every no-argument getter on CMMCore (both bindings get the same list:
    # names only in one binding are reported by the API surface check)
    for name in zero_arg_getters(core):
        cases[f"core.{name}()"] = lambda name=name: getattr(core, name)()

    # --- getters with arguments
    cam = "Camera"
    cases.update(
        {
            "getProperty(Camera, Exposure)": lambda: core.getProperty(cam, "Exposure"),
            "getPropertyType(Camera, Exposure)": lambda: core.getPropertyType(
                cam, "Exposure"
            ),
            "getAllowedPropertyValues(Camera, PixelType)": (
                lambda: core.getAllowedPropertyValues(cam, "PixelType")
            ),
            "getDevicePropertyNames(Camera)": lambda: core.getDevicePropertyNames(cam),
            "getDeviceType(Camera)": lambda: core.getDeviceType(cam),
            "int(getDeviceType(Camera))": lambda: int(core.getDeviceType(cam)),
            "getDeviceType(Camera) == CameraDevice": (
                lambda: core.getDeviceType(cam) == pymmcore.CameraDevice
            ),
            "getPropertyLowerLimit(Camera, Exposure)": (
                lambda: core.getPropertyLowerLimit(cam, "Exposure")
            ),
            "hasPropertyLimits(Camera, Exposure)": (
                lambda: core.hasPropertyLimits(cam, "Exposure")
            ),
            "isPropertyReadOnly(Camera, CameraName)": (
                lambda: core.isPropertyReadOnly(cam, "CameraName")
            ),
            "getAvailableConfigs(Channel)": lambda: core.getAvailableConfigs("Channel"),
            "getConfigData(Channel, DAPI)": lambda: core.getConfigData(
                "Channel", "DAPI"
            ),
            "getConfigData(Channel, DAPI).size()": (
                lambda: core.getConfigData("Channel", "DAPI").size()
            ),
            "getConfigData(Channel, DAPI).getVerbose()": (
                lambda: core.getConfigData("Channel", "DAPI").getVerbose()
            ),
            "getConfigData(...).getSetting(0)": (
                lambda: core.getConfigData("Channel", "DAPI").getSetting(0)
            ),
            "getConfigData(...).getSetting(0) fields": lambda: [
                (
                    s := core.getConfigData("Channel", "DAPI").getSetting(0)
                ).getDeviceLabel(),
                s.getPropertyName(),
                s.getPropertyValue(),
            ],
            "getSystemState().size() > 0": lambda: core.getSystemState().size() > 0,
            "getStateLabels(Objective)": lambda: core.getStateLabels("Objective"),
            "getState(Objective)": lambda: core.getState("Objective"),
            "getNumberOfStates(Objective)": lambda: core.getNumberOfStates("Objective"),
            "getLoadedDevicesOfType(CameraDevice)": (
                lambda: core.getLoadedDevicesOfType(pymmcore.CameraDevice)
            ),
            "getLoadedDevicesOfType(DeviceType.CameraDevice)": (
                lambda: core.getLoadedDevicesOfType(pymmcore.DeviceType.CameraDevice)
                if hasattr(pymmcore, "DeviceType")
                else core.getLoadedDevicesOfType(pymmcore.CameraDevice)
            ),
            "getLoadedDevicesOfType(99)": lambda: core.getLoadedDevicesOfType(99),
            "getAvailableDevices(DemoCamera)": (
                lambda: core.getAvailableDevices("DemoCamera")
            ),
            "getAvailableDeviceTypes(DemoCamera)": (
                lambda: core.getAvailableDeviceTypes("DemoCamera")
            ),
            "getPixelSizeAffineByID(Res10x)": (
                lambda: core.getPixelSizeAffineByID("Res10x")
            ),
            "getPosition(Z)": lambda: core.getPosition("Z"),
            "getXPosition(XY)": lambda: core.getXPosition("XY"),
            "getXYPosition(XY)": lambda: core.getXYPosition("XY"),
        }
    )

    # --- setters, with the python types people actually pass
    cases.update(
        {
            "setExposure(12)": lambda: core.setExposure(12),
            "setExposure(12.5)": lambda: core.setExposure(12.5),
            "setExposure(Camera, 13)": lambda: core.setExposure(cam, 13),
            "setExposure('12')": lambda: core.setExposure("12"),
            "setProperty(Camera, Exposure, str)": (
                lambda: core.setProperty(cam, "Exposure", "14")
            ),
            "setProperty(Camera, Exposure, int)": (
                lambda: core.setProperty(cam, "Exposure", 15)
            ),
            "setProperty(Camera, Exposure, float)": (
                lambda: core.setProperty(cam, "Exposure", 15.5)
            ),
            "setProperty(Camera, Exposure, bool)": (
                lambda: core.setProperty(cam, "Exposure", True)
            ),
            "getProperty after setProperty(bool)": (
                lambda: core.getProperty(cam, "Exposure")
            ),
            "setXYPosition(int, int)": lambda: core.setXYPosition(1, 2),
            "setXYPosition(float, float)": lambda: core.setXYPosition(1.5, 2.5),
            "setPosition(int)": lambda: core.setPosition(3),
            "setPosition(Z, float)": lambda: core.setPosition("Z", 3.5),
            "setRelativePosition(1)": lambda: core.setRelativePosition(1),
            "setROI(int x4)": lambda: core.setROI(10, 20, 100, 200),
            "getROI after setROI": lambda: core.getROI(),
            "setROI(float x4)": lambda: core.setROI(10.0, 20.0, 100.0, 200.0),
            "clearROI()": lambda: core.clearROI(),
            "setConfig(Channel, FITC)": lambda: core.setConfig("Channel", "FITC"),
            "getCurrentConfig(Channel)": lambda: core.getCurrentConfig("Channel"),
            "setState(Objective, 2)": lambda: core.setState("Objective", 2),
            "setStateLabel(Objective, ...)": lambda: core.setStateLabel(
                "Objective", core.getStateLabels("Objective")[1]
            ),
            "setShutterOpen(True)": lambda: core.setShutterOpen(True),
            "getShutterOpen()": lambda: core.getShutterOpen(),
            "setShutterOpen(False)": lambda: core.setShutterOpen(False),
            "setAutoShutter(0)": lambda: core.setAutoShutter(0),
            "setAutoShutter(True)": lambda: core.setAutoShutter(True),
            "defineConfig(G, C, Camera, Binning, 2)": lambda: core.defineConfig(
                "G", "C", cam, "Binning", "2"
            ),
            "getAvailableConfigs(G)": lambda: core.getAvailableConfigs("G"),
            "setPixelSizeAffine(Res10x, list)": lambda: core.setPixelSizeAffine(
                "Res10x", [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]
            ),
            "setPixelSizeAffine(Res10x, tuple)": lambda: core.setPixelSizeAffine(
                "Res10x", (1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
            ),
            "getPixelSizeAffineByID after set": (
                lambda: core.getPixelSizeAffineByID("Res10x")
            ),
        }
    )

    # --- errors
    cases.update(
        {
            "err: getProperty(NoSuchDevice, x)": (
                lambda: core.getProperty("NoSuchDevice", "x")
            ),
            "err: getProperty(Camera, NoSuchProp)": (
                lambda: core.getProperty(cam, "NoSuchProp")
            ),
            "err: setProperty(Camera, Binning, 99)": (
                lambda: core.setProperty(cam, "Binning", "99")
            ),
            "err: setProperty(Camera, Exposure, None)": (
                lambda: core.setProperty(cam, "Exposure", None)
            ),
            "err: setConfig(Channel, Nope)": lambda: core.setConfig("Channel", "Nope"),
            "err: loadDevice(x, NoSuchLib, y)": (
                lambda: core.loadDevice("x", "NoSuchLib", "y")
            ),
            "err: setExposure(None)": lambda: core.setExposure(None),
            "err: getState(Camera)": lambda: core.getState(cam),
            "err: getConfigData(...).getSetting(99)": (
                lambda: core.getConfigData("Channel", "DAPI").getSetting(99)
            ),
            "err: setXYPosition('a', 'b')": lambda: core.setXYPosition("a", "b"),
            "err: getImage() before snap": lambda: new_core(
                pymmcore, adapter_path
            ).getImage(),
            "err: popNextImage() empty buffer": lambda: core.popNextImage(),
            "err: getLastImage() empty buffer": lambda: core.getLastImage(),
            "err: getXYPosition(Camera)": lambda: core.getXYPosition(cam),
            "err: too many args": lambda: core.getExposure(1, 2, 3),
            "getMultiROI(4 lists)": lambda: core.getMultiROI([], [], [], []),
        }
    )

    # --- module/enum behavior
    dev_type = getattr(pymmcore, "DeviceType", None)
    cases.update(
        {
            "pymmcore.CameraDevice": lambda: pymmcore.CameraDevice,
            "str(DeviceType.CameraDevice)": (
                lambda: str(dev_type.CameraDevice) if dev_type else "n/a"
            ),
            "pymmcore.g_Keyword_Exposure": lambda: pymmcore.g_Keyword_Exposure,
            "pymmcore.g_Keyword_Meatdata_Exposure": (
                lambda: pymmcore.g_Keyword_Meatdata_Exposure
            ),
            "pymmcore.MM_CODE_OK": lambda: pymmcore.MM_CODE_OK,
            "pymmcore.DEVICE_OK": lambda: pymmcore.DEVICE_OK,
            "core.foo = 1": lambda: setattr(core, "foo", 1),
            "Metadata()": lambda: pymmcore.Metadata(),
            "Configuration()": lambda: pymmcore.Configuration(),
            "err: Metadata().GetSingleTag(nope)": (
                lambda: pymmcore.Metadata().GetSingleTag("nope")
            ),
            "err: Metadata().GetArrayTag(nope)": (
                lambda: pymmcore.Metadata().GetArrayTag("nope")
            ),
            "PropertySetting(a, b, c).getKey()": (
                lambda: pymmcore.PropertySetting("a", "b", "c").getKey()
            ),
        }
    )
    for alias in ("StrVector", "DoubleVector", "LongVector", "CharVector", "StrMap"):
        cases[f"pymmcore.{alias}([])"] = lambda a=alias: getattr(pymmcore, a)()

    results = {name: outcome(fn) for name, fn in cases.items()}
    for name in ENV_DEPENDENT:
        results[name] = _types_only(results[name])

    # --- images: one fresh core per pixel type, so the order doesn't matter
    for pix in ("8bit", "16bit", "32bit", "32bitRGB", "64bitRGB"):
        c = new_core(pymmcore, adapter_path)

        def setup(c: Any = c, pix: str = pix) -> Any:
            c.setProperty(cam, "PixelType", pix)
            c.setProperty(cam, "Mode", "Color Test Pattern")
            return None

        results[f"img[{pix}]: setup"] = outcome(setup)
        img_cases: dict[str, Callable[[], Any]] = {
            "getImageBitDepth()": c.getImageBitDepth,
            "getBytesPerPixel()": c.getBytesPerPixel,
            "getNumberOfComponents()": c.getNumberOfComponents,
            "getImageBufferSize()": c.getImageBufferSize,
            "snapImage()": c.snapImage,
            "getImage()": c.getImage,
            "getImage(0)": lambda c=c: c.getImage(0),
            "getImage() is new array each call": (
                lambda c=c: c.getImage() is not c.getImage()
            ),
            "getImage() is writeable copy": lambda c=c: _mutates(c),
            "getImage() unchanged by next snap": lambda c=c: _survives_snap(c),
        }
        for name, fn in img_cases.items():
            results[f"img[{pix}]: {name}"] = outcome(fn)
        if pix.endswith("RGB"):
            results[f"img[{pix}]: rgb digest matches across bindings"] = outcome(
                lambda c=c: rgb_digest(c.getImage())
            )

        # sequence acquisition
        def seq(c: Any = c) -> Any:
            c.startSequenceAcquisition(3, 0, True)
            while c.isSequenceRunning():
                time.sleep(0.01)
            return c.getRemainingImageCount()

        results[f"img[{pix}]: sequence of 3"] = outcome(seq)
        results[f"img[{pix}]: popNextImage() survives buffer overwrite"] = outcome(
            lambda c=c: _survives_overwrite(c)
        )
        results[f"img[{pix}]: sequence of 3 (again)"] = outcome(seq)
        results[f"img[{pix}]: getLastImage()"] = outcome(c.getLastImage)
        md_cases = {
            "getLastImageMD(md)": lambda c=c: c.getLastImageMD(pymmcore.Metadata()),
            "popNextImageMD(md)": lambda c=c: c.popNextImageMD(pymmcore.Metadata()),
            "popNextImageMD(md) keys": lambda c=c: _md_keys(pymmcore, c),
            "popNextImage()": c.popNextImage,
            "getRemainingImageCount()": c.getRemainingImageCount,
        }
        for name, fn in md_cases.items():
            results[f"img[{pix}]: {name}"] = outcome(fn)

    # --- callbacks (keeping our own reference: SWIG crashes without one)
    results.update(callback_cases(pymmcore, adapter_path))
    return results


def _mutates(core: Any) -> bool:
    img = core.getImage()
    img[0] = 0
    return True


def _survives_snap(core: Any) -> bool:
    core.snapImage()
    img = core.getImage()
    before = img.copy()
    core.snapImage()
    core.getImage()
    return bool(np.array_equal(img, before))


def _survives_overwrite(core: Any) -> bool:
    core.startSequenceAcquisition(2, 0, True)
    while core.isSequenceRunning():
        time.sleep(0.01)
    img = core.popNextImage()
    before = img.copy()
    core.startSequenceAcquisition(core.getBufferTotalCapacity() + 5, 0, False)
    while core.isSequenceRunning():
        time.sleep(0.01)
    core.clearCircularBuffer()
    return bool(np.array_equal(img, before))


def _md_keys(pymmcore: Any, core: Any) -> list[str]:
    md = pymmcore.Metadata()
    core.popNextImageMD(md)
    keys = md.GetKeys()
    tag = md.GetSingleTag("Camera")
    return [sorted(keys), type(tag).__name__, tag.GetValue()]


def callback_cases(pymmcore: Any, adapter_path: str) -> dict[str, dict]:
    calls: list[tuple] = []

    class CB(pymmcore.MMEventCallback):
        def onPropertyChanged(self, *args: Any) -> None:
            calls.append(("onPropertyChanged", *args))

        def onExposureChanged(self, *args: Any) -> None:
            calls.append(("onExposureChanged", *args))

        def onStagePositionChanged(self, *args: Any) -> None:
            calls.append(("onStagePositionChanged", *args))

        def onXYStagePositionChanged(self, *args: Any) -> None:
            calls.append(("onXYStagePositionChanged", *args))

        def onConfigGroupChanged(self, *args: Any) -> None:
            calls.append(("onConfigGroupChanged", *args))

        def onShutterOpenChanged(self, *args: Any) -> None:
            calls.append(("onShutterOpenChanged", *args))

        def onPixelSizeAffineChanged(self, *args: Any) -> None:
            calls.append(("onPixelSizeAffineChanged", *args))

    core = new_core(pymmcore, adapter_path)
    cb = CB()
    core.registerCallback(cb)
    out = {}
    triggers: dict[str, Callable[[], Any]] = {
        "setExposure(21)": lambda: core.setExposure(21),
        "setProperty(Camera, Binning, 2)": lambda: core.setProperty(
            "Camera", "Binning", "2"
        ),
        "setPosition(Z, 5)": lambda: core.setPosition("Z", 5),
        "setXYPosition(XY, 6, 7)": lambda: core.setXYPosition("XY", 6, 7),
        "setConfig(Channel, DAPI)": lambda: core.setConfig("Channel", "DAPI"),
        "setShutterOpen(White Light Shutter, True)": lambda: core.setShutterOpen(
            "White Light Shutter", True
        ),
    }

    # the demo stages keep firing position callbacks while they "move", so wait
    # for quiet before and after each trigger
    def settle() -> None:
        core.waitForSystem()
        deadline = time.monotonic() + 10
        n = -1
        while n != len(calls) and time.monotonic() < deadline:
            n = len(calls)
            time.sleep(0.3)

    # XY last: the demo XY stage is the slowest to settle
    xy = triggers.pop("setXYPosition(XY, 6, 7)")
    triggers["setXYPosition(XY, 6, 7)"] = xy
    for name, fn in triggers.items():
        settle()
        calls.clear()
        fn()
        settle()
        # names, arg types and string args; float args (e.g. positions reported
        # while a demo stage is still moving) and call counts depend on timing
        sigs = {
            tuple(a if isinstance(a, str) else type(a).__name__ for a in call)
            for call in calls
        }
        out[f"callback: {name}"] = {"returns": describe(sorted(sigs))}
    core.registerCallback(None)
    del cb
    gc.collect()
    return out


def api_surface(pymmcore: Any) -> dict:
    core = pymmcore.CMMCore()
    return {
        "module": sorted(n for n in dir(pymmcore) if not n.startswith("_")),
        "CMMCore": sorted(n for n in dir(type(core)) if not n.startswith("_")),
        "Metadata": sorted(n for n in dir(pymmcore.Metadata) if not n.startswith("_")),
        "Configuration": sorted(
            n for n in dir(pymmcore.Configuration) if not n.startswith("_")
        ),
        "MMEventCallback": sorted(
            n for n in dir(pymmcore.MMEventCallback) if not n.startswith("_")
        ),
    }


def _types_only(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: "<env>" if k == "value" else _types_only(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_types_only(x) for x in obj]
    return obj


def mark_volatile(a: dict, b: dict) -> dict:
    """Keep only the type of values that differ between two runs of one binding."""
    out = {}
    for k, va in a.items():
        vb = b.get(k)
        out[k] = va if va == vb else _strip_values(va, vb)
    return out


def _strip_values(a: Any, b: Any) -> Any:
    if isinstance(a, dict) and isinstance(b, dict):
        out = {}
        for k, va in a.items():
            if k == "value" and va != b.get(k):
                out[k] = "<volatile>"
            else:
                out[k] = _strip_values(va, b.get(k))
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [_strip_values(x, y) for x, y in zip(a, b, strict=False)]
    return a


def dump(out_path: str) -> None:
    import mm_test_adapters

    import pymmcore

    adapter_path = str(mm_test_adapters.device_adapter_path())
    run1 = run_cases(pymmcore, adapter_path)
    run2 = run_cases(pymmcore, adapter_path)
    data = {
        "binding": getattr(pymmcore, "BINDING", "swig"),
        "pymmcore": pymmcore.__version__,
        "numpy": np.__version__,
        "python": sys.version,
        "platform": sys.platform,
        "api": api_surface(pymmcore),
        "cases": mark_volatile(run1, run2),
    }
    Path(out_path).write_text(json.dumps(data, indent=1, sort_keys=True))
    print(f"wrote {len(data['cases'])} cases for {data['binding']} to {out_path}")


# ---------------------------------------------------------------------------
# compare
# ---------------------------------------------------------------------------

# Names that only exist in the SWIG module, and aren't part of the API.
SWIG_ONLY_OK = {
    "SwigPyIterator",
    "weakref_proxy",
    "cvar",
    "this",
    "thisown",
    "pymmcore_swig",
    "builtins",
    "pymmcore",  # the SWIG module re-exports itself
    # SwigPyObject methods and director helpers
    "acquire",
    "append",
    "disown",
    "next",
    "own",
    "noop",
    "disown_MMEventCallback",
    # README: deprecated aliases, accessed lazily via module __getattr__
    "StrVector",
    "DoubleVector",
    "LongVector",
    "UnsignedVector",
    "CharVector",
    "StrMap",
    "pair_ss",
}

TUPLE_NOT_LIST = (  # README: these return tuples instead of lists
    "getROI",
    "getXYPosition",
    "getGalvoPosition",
)


def intentional(case: str, swig: dict, nano: dict) -> str | None:
    """Return the README reason if this difference is intentional, else None."""
    s_ret, n_ret = swig.get("returns", {}), nano.get("returns", {})
    if (
        any(m in case for m in TUPLE_NOT_LIST)
        and s_ret.get("type") == "list"
        and n_ret.get("type") == "tuple"
        and s_ret.get("items") == n_ret.get("items")
    ):
        return "returns a tuple instead of a list"
    if "RGB]" in case and s_ret.get("type") == n_ret.get("type") == "ndarray":
        h, w = s_ret["shape"]
        want_dtype = {"uint32": "uint8", "uint64": "uint16"}.get(s_ret["dtype"])
        if n_ret["shape"] == [h, w, 3] and n_ret["dtype"] == want_dtype:
            return "RGB image is (h, w, 3) instead of packed BGRA"
    if case == "str(DeviceType.CameraDevice)":
        return "enums are IntEnum members"
    if case == "getLoadedDevicesOfType(99)" and "TypeError" in nano.get("mro", ()):
        return "invalid enum value raises TypeError"
    if (
        case == "err: setProperty(Camera, Exposure, None)"
        and swig.get("raises") == "ValueError"
        and nano.get("raises") == "TypeError"
    ):
        return "setProperty(..., None) raises TypeError instead of ValueError"
    if case == "core.foo = 1" and nano.get("raises") == "AttributeError":
        return "CMMCore has no __dict__"
    if case.startswith("pymmcore.") and case.endswith("([])"):
        if s_ret.get("type") in {"StrVector", "DoubleVector", "LongVector"} | {
            "CharVector",
            "StrMap",
        } and n_ret.get("type") in {"list", "dict"}:
            return "SWIG container classes are aliases for list/dict"
    if case.startswith("callback: ") and swig.get("returns") and nano.get("returns"):
        if _strip_tuple_list(s_ret) == _strip_tuple_list(n_ret):
            return "(callback args only differ in list/tuple container type)"
    return None


def _strip_tuple_list(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: (
                "seq"
                if k == "type" and v in ("list", "tuple")
                else _strip_tuple_list(v)
            )
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_strip_tuple_list(x) for x in obj]
    return obj


def _mask_volatile(a: Any, b: Any) -> Any:
    """Mask values in `a` that are volatile in `b` (only types are compared)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return {
            k: "<volatile>"
            if k == "value" and b.get(k) == "<volatile>"
            else _mask_volatile(v, b.get(k))
            for k, v in a.items()
        }
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [_mask_volatile(x, y) for x, y in zip(a, b)]
    return a


def exc_compatible(swig: dict, nano: dict) -> bool:
    """nano raises a subclass of what SWIG raised, so `except` clauses still work."""
    return "raises" in swig and swig["raises"] in nano.get("mro", ())


def intenum_return(swig: dict, nano: dict) -> bool:
    s, n = swig.get("returns", {}), nano.get("returns", {})
    return s.get("type") == "int" and n.get("intenum") and s["value"] == n["value"]


# Differences that aren't in the README, but that we've looked at and accepted.
# Listed in the report, but don't fail it.  Keys are case names or `api: X.y`.
REVIEWED = {
    "core.getMultiROI()": "SWIG can't call it (C++ out-params); nano returns a tuple",
    "api: module.MaxStrLength": "MM::MaxStrLength (1024), a C string buffer size",
    "api: module.MetadataError": (
        "SWIG wrapped it as a plain object, not an exception (SWIG raised ValueError;"
        " nano raises MetadataKeyError, a KeyError and ValueError subclass)"
    ),
    "api: Metadata.readLine": "internal helper for Metadata.Restore()",
}


def compare(swig_path: str, nano_path: str) -> int:
    swig = json.loads(Path(swig_path).read_text())
    nano = json.loads(Path(nano_path).read_text())
    lines = [
        f"## SWIG `{swig['pymmcore']}` vs nanobind `{nano['pymmcore']}` "
        f"({nano['platform']}, numpy {nano['numpy']})",
        "",
    ]
    unexpected: list[str] = []
    allowed: list[str] = []
    exc_renamed: list[str] = []
    reviewed: list[str] = []

    for section, s_names in swig["api"].items():
        n_names = set(nano["api"][section])
        missing = sorted(set(s_names) - n_names - SWIG_ONLY_OK)
        added = sorted(n_names - set(s_names))
        for name in missing:
            if (key := f"api: {section}.{name}") in REVIEWED:
                reviewed.append(f"`{section}.{name}` missing: {REVIEWED[key]}")
            else:
                unexpected.append(f"`{section}.{name}` exists in SWIG but not nanobind")
        if added:
            lines.append(
                f"- only in nanobind `{section}`: " + ", ".join(f"`{n}`" for n in added)
            )

    identical = 0
    for case in sorted(set(swig["cases"]) | set(nano["cases"])):
        s, n = swig["cases"].get(case), nano["cases"].get(case)
        if s is None or n is None:
            where = "SWIG" if n is None else "nanobind"
            unexpected.append(f"`{case}`: only ran on {where}")
            continue
        s, n = _mask_volatile(s, n), _mask_volatile(n, s)
        if s == n:
            identical += 1
            continue
        if reason := intentional(case, s, n):
            allowed.append(f"`{case}`: {reason}")
        elif intenum_return(s, n):
            allowed.append(f"`{case}`: returns `{n['returns']['type']}` (IntEnum)")
        elif exc_compatible(s, n):
            exc_renamed.append(f"`{case}`: SWIG `{s['raises']}`, nano `{n['raises']}`")
        elif case in REVIEWED:
            reviewed.append(f"`{case}`: {REVIEWED[case]}")
        else:
            unexpected.append(
                f"`{case}`\n  - SWIG: `{json.dumps(s)}`\n  - nano: `{json.dumps(n)}`"
            )

    lines += [
        "",
        f"**{identical} identical, {len(allowed)} intentional (README), "
        f"{len(exc_renamed)} compatible exception subclasses, "
        f"{len(reviewed)} reviewed (not in README), {len(unexpected)} unexpected**",
        "",
    ]
    for title, items in (
        ("Unexpected differences", unexpected),
        ("Reviewed differences (not in README)", reviewed),
        ("nano raises a subclass of the SWIG exception", exc_renamed),
        ("Intentional differences (documented in README)", allowed),
    ):
        if items:
            lines += [f"### {title}", "", *(f"- {i}" for i in items), ""]

    report = "\n".join(lines)
    print(report)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as f:
            f.write(report + "\n")
    return 1 if unexpected else 0


if __name__ == "__main__":
    cmd, *args = sys.argv[1:]
    if cmd == "dump":
        dump(*args)
    elif cmd == "compare":
        sys.exit(compare(*args))
    else:
        sys.exit(f"unknown command {cmd!r}")
