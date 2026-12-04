"""Imports every platform's operations, registering them for both adapters."""

from .core.operation import OPERATIONS
from .instagram import ops as instagram_ops

__all__ = ["OPERATIONS", "instagram_ops"]
