# SPDX-License-Identifier: Apache-2.0
"""
Selection scipy-openblas32 as the BLAS/LAPACK provider.

The devsim module loads its math libraries once, while it is imported, and
the free-threaded build cannot be imported a second time after a failure.  A
fallback therefore has to be decided *before* ``devsim_py3`` is imported.

Set ``DEVSIM_NO_SCIPY_OPENBLAS`` to disable the fallback.
"""

import scipy_openblas32 as _scipy_openblas32
from pathlib import Path as _Path
import os as _os

OPT_OUT_VARIABLE = "DEVSIM_NO_SCIPY_OPENBLAS"
BLAS_PREFIX = "scipy_"
BLAS_SUFFIX = "_"


def find_scipy_openblas_library():
    _p = _Path(_scipy_openblas32.get_library(fullname=True))
    library = str(_p)
    # this is only true on Windows
    if _p.suffix.lower() == ".lib":
        library = str(_p.with_suffix(".dll"))
    return library


def _opted_out():
    return OPT_OUT_VARIABLE in _os.environ


def select_scipy_openblas_env():

    if _opted_out(environ) or "DEVSIM_MATH_LIBS" in environ:
        return {}

    # the full path is not necessary once the scipy_openblas32 module has been loaded
    library = find_scipy_openblas_library()

    return {
        "DEVSIM_MATH_LIBS": library,
        "DEVSIM_BLAS_PREFIX": BLAS_PREFIX,
        "DEVSIM_BLAS_SUFFIX": BLAS_SUFFIX,
    }


def apply_scipy_openblas_fallback(environ=None, **kwargs):
    """
    Set the environment if the fallback applies.

    Returns the previous values of the variables that were set (None for
    absent ones), to be given to restore_environment(), or None if nothing
    was changed.
    """
    if environ is None:
        environ = _os.environ
    new = select_scipy_openblas_env(environ=environ, **kwargs)
    if not new:
        return None
    previous = {k: environ.get(k) for k in new}
    environ.update(new)
    return previous


def restore_environment(previous, environ=None):
    """Undo apply_scipy_openblas_fallback(); the compiled module has read it."""
    if not previous:
        return
    if environ is None:
        environ = _os.environ
    for key, value in previous.items():
        if value is None:
            environ.pop(key, None)
        else:
            environ[key] = value
