# pymmcore: Python bindings for MMCore

The pymmcore package provides Python 3.x bindings to Micro-Manager's MMCore
(the low-level device control/acquisition interface).

Using pymmcore, you can control and acquire images from all of the microscope
devices supported by Micro-Manager, but without the GUI application or a Java
runtime.

Since version 12.5.1.75.1, pymmcore is built with
[nanobind](https://nanobind.readthedocs.io/) instead of SWIG (these bindings
were previously developed as
[pymmcore-nano](https://github.com/pymmcore-plus/pymmcore-nano)). They are
intended as a drop-in replacement, with a few small, intentional differences
(see [Differences from the SWIG bindings](#differences-from-the-swig-bindings)).

Not to be confused with
[pycro-manager](https://github.com/micro-manager/pycro-manager), which allows
control of the entire Java Micro-Manager application, including its Java APIs,
and more.

You might also be interested in
[pymmcore-plus](https://pymmcore-plus.readthedocs.io) which wraps this library
and provides extra functionality including an acquisition engine.

Note: pymmcore is similar to the legacy MMCorePy module (Python 2.x only),
previously distributed with the Micro-Manager application. However, the Python
package for pymmcore is named `pymmcore` instead of `MMCorePy`. This is in part
to avoid importing the wrong package on systems where `pymmcore` (usually
installed via `pip`) and `MMCorePy` (installed with the Micro-Manager app or
built by the user) both exist.

Because pymmcore is distributed separately from Micro-Manager, it needs to be
"pointed" at an existing Micro-Manager installation to access device adapters.
(See the example below.)

## Installing

Supports Python 3.11 or later and Windows, macOS, and Linux (all 64-bit).

```
pip install pymmcore
```

Or install via conda:

```
conda install -c conda-forge pymmcore
```

You also need a working installation of the Micro-Manager device adapters.
(for a convenient way to install that programmatically, see
the [`mmcore install` command in pymmcore plus](https://pymmcore-plus.github.io/pymmcore-plus/install/#installing-micro-manager-device-adapters))

## Quick example

```python
import pymmcore
import os.path
import os

mm_dir = "C:/Program Files/Micro-Manager-2.0.x"

mmc = pymmcore.CMMCore()

os.environ["PATH"] += os.pathsep.join(["", mm_dir]) # adviseable on Windows
mmc.setDeviceAdapterSearchPaths([mm_dir])
mmc.loadSystemConfiguration(os.path.join(mm_dir, "MMConfig_demo.cfg"))

mmc.snapImage()
mmc.getImage()
```

API documentation for pymmcore is at
<https://micro-manager.github.io/pymmcore/>. There is also [C++
documentation](https://micro-manager.org/apidoc/MMCore/latest/) for MMCore.

## Matching Micro-Manager and pymmcore versions

The version number of pymmcore is independent of the Micro-Manager version
number; instead it tracks the MMCore and device interface versions.

In order to use a given Micro-Manager installation, the _device interface
version_ must match between pymmcore and the Micro-Manager device adapters
(`mmgr_dal_*.dll` on Windows).

The device interface version of a given Micro-Manager installation can be
viewed in **Help** > **About Micro-Manager**.

The device interface version of a given pymmcore version is the fourth part in
the version number, and can also be viewed as follows:

```python
import pymmcore
pymmcore.CMMCore().getAPIVersionInfo()
```

Note that `getAPIVersionInfo()` should not be confused with `getVersionInfo()`,
which returns the version number of MMCore. (The MMCore version is the first 3
parts of the pymmcore version.)

- For example, pymmcore `10.1.1.69.0` is based on MMCore `10.1.1` and has
  device interface version `69`.
- The device interface version can change independently of the MMCore version,
  although it is less common for the device interface version to be incremented
  without a corresponding version change of MMCore.
- Older versions of pymmcore did not include the device interface version in
  their version number.

For a list of device interface versions for each pymmcore version, see the
[Releases](https://github.com/micro-manager/pymmcore/releases) page.

## Loading device adapters on Windows

The majority of device adapters should load once
`setDeviceAdapterSearchPaths()` has been called with the correct directories,
as in the above example. However, you may have trouble with device adapters
that in turn depend on external DLLs (typically equipment vendor libraries).

To fix this, _first ensure that the Micro-Manager application can correctly
load all the devices_ using the same configuration file. Then, use one of the
following:

- Temporarily change the current directory to the Micro-Manager installation
  when loading the configuration file (use `os.chdir()`).

- Add the Micro-Manager directory to the `PATH` environment variable.

The first method mimics how the Micro-Manager application works (it always run
with the current directory set to the installation directory). However, the
second method may be more robust in case the external DLLs in turn load
additional DLLs at a later time.

Please report any cases where the Micro-Manager application can load a
configuration but pymmcore cannot, even when using the above methods.

## Differences from the SWIG bindings

pymmcore 12.5.1.75.1 and later are built with nanobind; earlier versions (up to
12.5.1.75.0) were built with SWIG. The API is the same, apart from these
intentional differences:

- Images from RGB cameras (`getImage()`, `getLastImage()`, `popNextImage()`,
  etc.) are returned as `(height, width, 3)` arrays in RGB order, with dtype
  `uint8` (32bitRGB) or `uint16` (64bitRGB). The SWIG bindings returned a
  `(height, width)` array of packed BGRA pixels (`uint32` or `uint64`).
- `readFromSerialPort()` returns `bytes` instead of a sequence of
  single-character strings.
- `setProperty()` with a value of `None` raises `TypeError` (SWIG:
  `ValueError`).
- `getROI()`, `getXYPosition()` and `getGalvoPosition()` return tuples instead
  of lists. (Methods that return a C++ `std::vector` return tuples, as before.)
- Enums (`DeviceType`, `PropertyType`, etc.) are `enum.IntEnum` members. They
  still compare equal to integers, and the module-level constants (e.g.
  `pymmcore.CameraDevice`) are still plain integers. However,
  `str(pymmcore.DeviceType.CameraDevice)` is `'DeviceType.CameraDevice'`
  (SWIG: `'2'`), and passing an integer that isn't a valid enum value raises
  `TypeError` (e.g. `getLoadedDevicesOfType(99)`, which returned `()` with
  SWIG).
- A plain `CMMCore` instance has no `__dict__`, so arbitrary attributes can't be
  set on it (`core.foo = 1` raises `AttributeError`). Subclasses of `CMMCore`
  are not affected.
- `StrVector`, `DoubleVector`, `LongVector`, `UnsignedVector`, `CharVector`,
  `StrMap` and `pair_ss` are deprecated aliases for `list`, `dict` and `tuple`
  (accessing them emits a `DeprecationWarning`), and will be removed in a future
  release. Use plain Python lists instead.
- Callbacks passed to `registerCallback()` are kept alive by the `CMMCore`
  instance, so you no longer need to hold your own reference to them.

Like the SWIG bindings, `CMMCore` methods only take positional arguments
(pymmcore-nano also accepted keyword arguments), although the type stubs and
`help()` show the argument names.

To check which bindings you have at runtime:

```python
import pymmcore

getattr(pymmcore, "BINDING", "swig")  # "nanobind" for 12.5.1.75.1 and later
```

The last SWIG-based source is on the
[`swig-mmcore-12.5.1`](https://github.com/micro-manager/pymmcore/tree/swig-mmcore-12.5.1)
branch.

## For Developers

### Clone repo

```sh
git clone https://github.com/micro-manager/pymmcore.git
cd pymmcore
```

### Setup dev environment (editable install)

Make sure you have uv installed:
<https://docs.astral.sh/uv/getting-started/installation/>

This project uses `just` as a task runner. If you have `just` installed (e.g.
`brew install just`), you can fully setup the project with:

```sh
just install
```

If you prefer not to install `just` globally, you can install it with the rest
of the project dependencies using uv.  Then activate the environment and call
`just install`

```sh
uv sync --no-install-project
. .venv/bin/activate  # Windows: .venv\Scripts\activate
just install
```

Note that one of the dev dependencies is
[`mm-test-adapters`](https://pypi.org/project/mm-test-adapters/), this brings in
a few device adapters that are useful for testing purposes. (The version of
`mm-test-adapters` should match the device interface version you are building
against.)

### Test

Regardless of whether the environment is active, you can run:

```sh
just test
```

or, if the environment is active and you have already run `just install`

```sh
pytest
```

### Versioning

The version is assembled by
[`scripts/extract_version.py`](./scripts/extract_version.py): the MMCore
version and device interface version come from the pinned MMCore and MMDevice
sources (see below), and the final part comes from `PYMMCORE_BUILD` in
[`src/_pymmcore.cc`](./src/_pymmcore.cc). For example, `PYMMCORE_BUILD = "1"`
with MMCore 12.5.1 and device interface 75 gives `12.5.1.75.1`. Between
releases, `PYMMCORE_BUILD` carries a `.dev0` suffix (e.g. `"2.dev0"`).

`uv run scripts/extract_version.py --update` writes the assembled version into
`meson.build`. (CI also runs this before building, so the published version
always matches the sources.)

### Releasing

Prepare two commits: one setting the release version, and a following one
going back to a `.dev0` version. Tag the first with `v` prefixed to the
version:

```sh
git switch main

# in src/_pymmcore.cc, set PYMMCORE_BUILD to the release value
# (remove .dev0, e.g. "1", or "1rc1" for a release candidate)
uv run scripts/extract_version.py --update
git commit -a -m "Version 12.5.1.75.1"
git tag -a v12.5.1.75.1 -m Release

# set PYMMCORE_BUILD to the next dev value, e.g. "2.dev0"
uv run scripts/extract_version.py --update
git commit -a -m "Version back to dev"

git push <micro-manager/pymmcore remote> main --follow-tags
```

Pushing a tag that starts with `v` triggers the
[`ci.yml`](.github/workflows/ci.yml) workflow, which builds wheels and an
sdist, publishes them to PyPI (using [trusted
publishing](https://docs.pypi.org/trusted-publishers/), so the workflow file
must stay named `ci.yml`), and creates a GitHub release with the files attached.

### Updating `MMCore` and `MMDevice`

The versions of `MMCore` and `MMDevice` that this project builds against are
pinned by the `revision` field in `subprojects/mmcore.wrap` and
`subprojects/mmdevice.wrap`, respectively. To build against a new version:

1. Pick the target mmcore commit and the matching mmdevice commit.
2. Update `revision` in the two wrap files.
3. Delete any existing `subprojects/mmcore` and `subprojects/mmdevice`
   checkouts (Meson does not update them when the wrap file changes, and the
   version is read from them).
4. Reset `PYMMCORE_BUILD` in `src/_pymmcore.cc` to `"0.dev0"`, run
   `uv run scripts/extract_version.py --update`, and re-run `just install`.
5. If the device interface version changed, also update the version of
   `mm-test-adapters` in `pyproject.toml`.
6. If the MMCore API changed, update the bindings in `src/_pymmcore.cc`.
   `tests/test_bindings.py` parses the MMCore and MMDevice headers and fails if
   any public member of `CMMCore`, `MMEventCallback`, `Configuration` or
   `PropertySetting`, or any constant or enum in `MMDeviceConstants.h`, is not
   bound.

## Code of Conduct

This project is covered by the [Micro-Manager Code of Conduct](https://github.com/micro-manager/micro-manager/blob/master/CodeOfConduct.md).

## License

The license for pymmcore itself is LGPL 2.1 (see `LICENSE`). The MMCore
component of Micro-Manager (which gets built into pymmcore) is also under the
same license. Other parts of Micro-Manager are under different licenses.
