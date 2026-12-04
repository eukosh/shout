"""Both adapters expose every operation, the MCP surface is pinned, and core stays platform-neutral.

Regenerate the MCP snapshots deliberately with UPDATE_SNAPSHOTS=1 after an intended change or a
FastMCP upgrade, and review the diff.
"""

import ast
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest
from fastmcp import Client

from social_kit import surface
from social_kit.cli import app
from social_kit.core.operation import info
from social_kit.mcp_server import build_server

from .fakes import write_login
from .samples import SAMPLES

SNAPSHOTS = Path(__file__).parent / "snapshots" / "mcp"
CORE = Path(surface.__file__).parent / "core"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def mcp():
    async with Client(build_server()) as connected:
        yield connected


@pytest.mark.parametrize("operation", surface.OPERATIONS, ids=lambda op: op.__name__)
def test_every_operation_is_a_cli_command_under_its_platform_and_alias(operation):
    meta = info(operation)
    for platform in (meta.platform.name, meta.platform.alias):
        command = app[platform][meta.noun][meta.verb].default_command
        assert command.__wrapped__ is operation


@pytest.mark.anyio
async def test_every_operation_is_one_method_of_exactly_one_tool_of_its_class():
    tools = await build_server().list_tools()
    for operation in surface.OPERATIONS:
        meta = info(operation)
        [tool] = [tool for tool in tools if operation in tool.operations.values()]
        assert tool.name == f"{meta.platform.tool_prefix}_{meta.noun}_{meta.safety}"
        assert tool.operations[meta.verb] is operation
        assert tool.annotations.read_only_hint is (meta.safety == "read")


@pytest.mark.anyio
async def test_tool_surface_matches_snapshots(mcp):
    fields = {"description", "input_schema", "output_schema", "annotations"}
    tools = {tool.name: tool.model_dump(mode="json", include=fields) for tool in await mcp.list_tools()}
    if os.environ.get("UPDATE_SNAPSHOTS"):
        shutil.rmtree(SNAPSHOTS, ignore_errors=True)
        SNAPSHOTS.mkdir(parents=True)
        for name, tool in tools.items():
            text = json.dumps(tool, indent=2, sort_keys=True, ensure_ascii=False)
            (SNAPSHOTS / f"{name}.json").write_text(text + "\n")
    snapshots = {path.stem: json.loads(path.read_text()) for path in SNAPSHOTS.glob("*.json")}
    assert sorted(tools) == sorted(snapshots)
    for name, tool in tools.items():
        assert tool == snapshots[name], f"{name} differs from its snapshot"


@pytest.mark.anyio
async def test_every_method_output_validates_against_its_tool_schema(mcp, config_dir, fake_graph):
    write_login(config_dir)
    tools = await mcp.list_tools()
    methods = {(tool.name, method) for tool in tools for method in tool.input_schema["properties"]["method"]["enum"]}
    assert methods == set(SAMPLES), "add a sample for each new method in tests/samples.py"
    schemas = {tool.name: tool.output_schema for tool in tools}
    for (name, method), sample in SAMPLES.items():
        sample.answer(fake_graph)
        result = await mcp.call_tool(name, {"method": method, **sample.arguments})
        jsonschema.validate(result.structured_content, schemas[name])


def test_cli_startup_does_not_import_fastmcp():
    code = "import sys, social_kit.cli; sys.exit('fastmcp' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


FORBIDDEN_IN_CORE = {
    "cyclopts",
    "fastmcp",
    "social_kit.meta",
    "social_kit.instagram",
    "social_kit.facebook",
    "social_kit.threads",
}


@pytest.mark.parametrize("path", sorted(CORE.rglob("*.py")), ids=lambda path: path.name)
def test_core_imports_no_adapter_provider_or_platform_and_never_prints_or_exits(path):
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            # Resolve relative imports against social_kit.core.<module>.
            package = "social_kit.core" if node.level == 1 else "social_kit" if node.level == 2 else ""
            module = ".".join(filter(None, [package, node.module or ""]))
            names = [module, *(f"{module}.{alias.name}" for alias in node.names)]
        else:
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in ("print", "exit"), f"{path.name} calls {node.func.id}"
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                assert (node.value.id, node.attr) != ("sys", "exit"), f"{path.name} exits"
            continue
        for name in names:
            assert not any(name == bad or name.startswith(bad + ".") for bad in FORBIDDEN_IN_CORE), (path.name, name)
