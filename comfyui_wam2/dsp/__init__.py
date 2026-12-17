"""Built-in numpy DSP kernels for the WAM 2 nodes."""

from .sin import sine
from .echo import echo
from .level import gain_db

__all__ = ["sine", "echo", "gain_db"]
