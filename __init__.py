"""ComfyUI custom-node entry point for comfyui-wasm2.

Drop (or symlink) this repository into ``ComfyUI/custom_nodes/`` and restart:
the WAM 2 nodes appear under the ``WAM 2`` category.  Imports are resilient so
a broken install logs an error instead of taking ComfyUI down.
"""

import os
import sys
import traceback

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

try:
    from comfyui_wam2.nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS
except Exception:  # pragma: no cover - defensive, never crash ComfyUI
    traceback.print_exc()
    NODE_CLASS_MAPPINGS = {}
    NODE_DISPLAY_NAME_MAPPINGS = {}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
