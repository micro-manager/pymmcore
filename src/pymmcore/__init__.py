# windows: preload the system C++ runtimes for device adapters (see module docstring)
from . import _msvc_runtime  # noqa: F401  # isort: skip
from ._pymmcore import *  # noqa
from ._pymmcore import __version__ as __version__  # type: ignore [attr-defined]

# which binding generator produced this module (pymmcore <= 12.5.1.75.0 was SWIG,
# with no such attr)
BINDING = "nanobind"


# pymmcore (SWIG) wraps these C++ containers as classes.  Here, plain python
# containers are converted automatically, so the old names are just deprecated
# aliases for the builtin types.
_SWIG_CONTAINER_ALIASES = {
    "CharVector": list,
    "LongVector": list,
    "UnsignedVector": list,
    "DoubleVector": list,
    "StrVector": list,
    "StrMap": dict,
    "pair_ss": tuple,
}


def __getattr__(name: str):
    if name in _SWIG_CONTAINER_ALIASES:
        import warnings

        builtin = _SWIG_CONTAINER_ALIASES[name]
        warnings.warn(
            f"{name} is only provided for compatibility with pymmcore (SWIG) "
            f"and will be removed. Use a {builtin.__name__} instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return builtin
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
