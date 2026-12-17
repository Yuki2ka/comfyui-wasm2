"""Node class registry for ComfyUI."""

from .effects import WAMEcho, WAMLevel
from .generators import WAMSinGenerator
from .loader import WAMLoader
from .output import WAMOutput

NODE_CLASS_MAPPINGS = {
    "WAMSinGenerator": WAMSinGenerator,
    "WAMEcho": WAMEcho,
    "WAMLevel": WAMLevel,
    "WAMLoader": WAMLoader,
    "WAMOutput": WAMOutput,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "WAMSinGenerator": "Sin Generator",
    "WAMEcho": "Echo",
    "WAMLevel": "Level",
    "WAMLoader": "WAM Loader",
    "WAMOutput": "Output",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
