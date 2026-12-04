"""Imports every platform, registering it and its operations for both adapters."""

from . import threads
from .core.operation import OPERATIONS
from .facebook import ops as facebook_ops
from .instagram import ops as instagram_ops

__all__ = ["OPERATIONS", "facebook_ops", "instagram_ops", "threads"]
