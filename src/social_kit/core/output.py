"""What adapters send out: JSON-ready values with nulls dropped."""

from typing import Any

import pydantic_core


def jsonable(result: Any) -> Any:
    return pydantic_core.to_jsonable_python(result, exclude_none=True)
