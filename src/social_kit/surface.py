"""Imports every platform, registering it and its operations for both adapters."""

from . import facebook, threads
from .core.operation import OPERATIONS
from .instagram import ops as instagram_ops

__all__ = ["OPERATIONS", "facebook", "instagram_ops", "threads"]
