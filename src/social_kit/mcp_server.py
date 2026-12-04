"""MCP adapter: groups the operations into one tool per platform, noun and safety class.

A tool's `method` is the CLI verb. Its parameters are the flat union of its methods' parameters, all
defaulting to null; its output is `{method, result}`, published as an object-root `oneOf` because
FastMCP would wrap a union under a second `result` and strip the discriminator.
"""

import functools
import inspect
import json
from collections import defaultdict
from collections.abc import Callable, Collection
from importlib.metadata import version
from typing import Annotated, Any, get_type_hints

import anyio.to_thread
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.tools import Tool, ToolResult
from fastmcp.tools.function_parsing import ParsedFunction
from fastmcp.utilities.json_schema import compress_schema, dereference_refs
from pydantic import BaseModel, Field, TypeAdapter, ValidationError, create_model
from pydantic.json_schema import SkipJsonSchema

from . import surface
from .core import errors
from .core.operation import info
from .core.output import jsonable

INSTRUCTIONS = """\
Instagram professional accounts, Facebook Pages and Threads, through Meta's official APIs.

- Tools are named <platform>_<noun>_read or _write; `method` picks the operation.
- Every platform tool takes `asset`: which of the user's assets (Instagram accounts, Facebook Pages, Threads
  accounts) to act as, by id, @username or exact name. Omit it for the platform's default asset; the user may
  have several, so make sure which one they mean before writing.
"""


class GroupedTool(Tool):
    """One platform, noun and safety class; `method` picks the operation."""

    operations: Annotated[SkipJsonSchema[dict[str, Callable]], Field(exclude=True)]

    async def run(self, arguments: dict[str, Any]) -> ToolResult:
        given = {name: value for name, value in arguments.items() if value is not None}
        method = given.pop("method", None)
        if method not in self.operations:
            raise _tool_error(errors.InvalidRequest(f"No method {method!r}. Methods: {', '.join(self.operations)}."))
        operation = self.operations[method]
        accepted = inspect.signature(operation).parameters
        if stray := [name for name in given if name not in accepted]:
            raise _tool_error(
                errors.InvalidRequest(f"{method} takes no {', '.join(stray)}. Its parameters: {', '.join(accepted)}.")
            )
        try:
            validated = _arguments(operation).model_validate(given)
        except ValidationError as e:
            raise _tool_error(errors.InvalidRequest(f"Invalid parameters for {method}: {e}")) from e
        call = functools.partial(operation, **{name: getattr(validated, name) for name in given})
        try:
            result = await anyio.to_thread.run_sync(call)
        except errors.SkitError as e:
            raise _tool_error(e) from e
        return ToolResult(structured_content={"method": method, "result": jsonable(result)})


def build_server(platforms: Collection[str] | None = None, *, read_only: bool = False) -> FastMCP:
    """`platforms` (names) limits the platforms served; None serves all."""
    server = FastMCP("social-kit", version=version("social-kit"), instructions=INSTRUCTIONS, mask_error_details=True)
    groups: dict[str, list[Callable]] = defaultdict(list)
    for operation in surface.OPERATIONS:
        meta = info(operation)
        if (platforms is None or meta.platform.name in platforms) and (meta.safety == "read" or not read_only):
            groups[tool_name(operation)].append(operation)
    # Read-only tools first, so the safe ones lead the list clients show.
    for name, operations in sorted(groups.items(), key=lambda group: info(group[1][0]).safety != "read"):
        server.add_tool(_grouped_tool(name, operations))
    return server


def tool_name(operation: Callable) -> str:
    meta = info(operation)
    return f"{meta.platform.tool_prefix}_{meta.noun}_{meta.safety}"


def _grouped_tool(name: str, operations: list[Callable]) -> GroupedTool:
    safety = info(operations[0]).safety
    parsed = {info(op).verb: ParsedFunction.from_function(op) for op in operations}
    description = "\n\n".join(f"method {verb}: {fn.description}" for verb, fn in parsed.items())
    if safety == "read":
        annotations = {"read_only_hint": True}
    else:
        annotations = {"read_only_hint": False, "destructive_hint": True, "idempotent_hint": False}
    return GroupedTool(
        name=name,
        description=description,
        parameters=_input_schema(parsed, {info(op).verb: op for op in operations}),
        output_schema=_output_schema(operations),
        annotations=annotations,
        operations={info(op).verb: op for op in operations},
    )


def _input_schema(parsed: dict[str, ParsedFunction], operations: dict[str, Callable]) -> dict:
    """The flat union of the methods' parameters, each defaulting to null with the methods it applies to."""
    properties: dict[str, dict] = {"method": {"type": "string", "enum": list(parsed)}}
    applies: dict[str, list[str]] = defaultdict(list)
    defs: dict[str, Any] = {}
    for verb, fn in parsed.items():
        defs.update(fn.input_schema.get("$defs", {}))
        for param, schema in fn.input_schema.get("properties", {}).items():
            applies[param].append(verb)
            if param not in properties:
                properties[param] = _nullable(schema, inspect.signature(operations[verb]).parameters[param].default)
    for param, verbs in applies.items():
        note = f"Applies to: {', '.join(verbs)}."
        properties[param]["description"] = " ".join(filter(None, [properties[param].get("description"), note]))
    schema = {"type": "object", "properties": properties, "required": ["method"], "additionalProperties": False}
    return {**schema, "$defs": defs} if defs else schema


def _nullable(schema: dict, default: Any) -> dict:
    """The parameter's schema with null allowed and defaulting to null; a real default moves to the description."""
    schema = {key: value for key, value in schema.items() if key != "default"}
    description = schema.pop("description", None)
    if default is not inspect.Parameter.empty and default is not None:
        description = " ".join(filter(None, [description, f"Default: {json.dumps(jsonable(default))}."]))
    variants = schema.get("anyOf", [schema])
    if {"type": "null"} not in variants:
        schema = {"anyOf": [*variants, {"type": "null"}]}
    return {**schema, "default": None, **({"description": description} if description else {})}


def _output_schema(operations: list[Callable]) -> dict:
    defs: dict[str, Any] = {}
    branches = []
    for operation in operations:
        returned = TypeAdapter(get_type_hints(operation)["return"]).json_schema(ref_template="#/$defs/{model}")
        defs.update(returned.pop("$defs", {}))
        branches.append(
            {
                "type": "object",
                "properties": {"method": {"const": info(operation).verb}, "result": returned},
                "required": ["method", "result"],
            }
        )
    schema = {"type": "object", "oneOf": branches}
    # Inlining $defs strips any discriminator, so it goes on afterwards; FastMCP would inline them later.
    inlined = compress_schema(dereference_refs({**schema, "$defs": defs}), prune_titles=True)
    return {**_never_null(inlined), "discriminator": {"propertyName": "method"}}


def _never_null(schema: Any) -> Any:
    """Output drops nulls, so an optional field's schema is its non-null branch, without the null default."""
    if isinstance(schema, list):
        return [_never_null(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    variants = schema.get("anyOf", [])
    if schema.get("default", ...) is None and len(variants) == 2 and {"type": "null"} in variants:
        rest = {key: value for key, value in schema.items() if key not in ("anyOf", "default")}
        [kept] = [variant for variant in variants if variant != {"type": "null"}]
        schema = {**kept, **rest}
    return {key: value if key in ("const", "enum") else _never_null(value) for key, value in schema.items()}


@functools.cache
def _arguments(operation: Callable) -> type[BaseModel]:
    """A model of the operation's parameters, to validate and coerce what the client sent."""
    hints = get_type_hints(operation, include_extras=True)
    fields = {
        name: (hints[name], ... if param.default is inspect.Parameter.empty else param.default)
        for name, param in inspect.signature(operation).parameters.items()
    }
    return create_model(f"{operation.__name__}_arguments", **fields)  # type: ignore


def _tool_error(error: errors.SkitError) -> ToolError:
    labels = ", ".join(filter(None, [error.type, error.reason]))
    details = f" Details: {json.dumps(error.details, ensure_ascii=False)}" if error.details else ""
    return ToolError(f"{error} ({labels}){details}")
