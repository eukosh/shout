"""MCP adapter: grouped tools with a `method`, flat null-default parameters, `{method, result}` output."""

import json
import os
import sys

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError

from social_kit.cli import main
from social_kit.mcp_server import build_server

from .fakes import IG_ID, ig_user, instagram, page, write_login

pytestmark = pytest.mark.anyio
PROFILE_URL = f"graph.facebook.com/v26.0/{IG_ID}"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def mcp():
    async with Client(build_server()) as connected:
        yield connected


async def test_profile_get_returns_method_and_result(mcp, config_dir, fake_graph):
    write_login(config_dir)
    fake_graph.on("GET", PROFILE_URL, ig_user(website=None))

    result = await mcp.call_tool("ig_profile_read", {"method": "get"})

    assert result.structured_content["method"] == "get"
    assert result.structured_content["result"]["username"] == "language_ranch"
    assert "website" not in result.structured_content["result"]


async def test_read_tools_are_marked_read_only(mcp):
    [tool] = [tool for tool in await mcp.list_tools() if tool.name == "ig_profile_read"]

    assert tool.annotations.read_only_hint is True
    assert tool.input_schema["properties"]["method"]["enum"] == ["get"]
    assert tool.input_schema["properties"]["asset"]["default"] is None


async def test_asset_picks_the_asset_per_call(mcp, config_dir, fake_graph):
    write_login(config_dir)
    write_login(config_dir, page("200"), instagram("17841400000000002", "other", via="200"), login_id="facebook-2")
    fake_graph.on("GET", "graph.facebook.com/v26.0/17841400000000002", ig_user(id="17841400000000002"))

    await mcp.call_tool("ig_profile_read", {"method": "get", "asset": "@other"})

    assert fake_graph.calls[-1].url.path == "/v26.0/17841400000000002"


async def test_nulls_are_dropped_before_the_operation_sees_them(mcp, config_dir, fake_graph):
    write_login(config_dir)
    fake_graph.on("GET", PROFILE_URL, ig_user())

    result = await mcp.call_tool("ig_profile_read", {"method": "get", "asset": None})

    assert result.structured_content["method"] == "get"


async def test_a_stray_parameter_is_rejected_with_the_method_parameters(mcp, config_dir, fake_graph):
    with pytest.raises(ToolError, match=r"get takes no limit\. Its parameters: asset"):
        await mcp.call_tool("ig_profile_read", {"method": "get", "limit": 3})
    assert not fake_graph.calls


async def test_an_unknown_method_is_rejected(mcp):
    with pytest.raises(ToolError, match="Methods: get"):
        await mcp.call_tool("ig_profile_read", {"method": "list"})


async def test_errors_carry_type_reason_and_details(mcp, config_dir, fake_graph):
    write_login(config_dir)
    fake_graph.on("GET", PROFILE_URL, {}, status=503)

    with pytest.raises(ToolError) as caught:
        await mcp.call_tool("ig_profile_read", {"method": "get"})

    message, _, details = str(caught.value).partition(" Details: ")
    assert message == "Meta is unavailable (HTTP 503). Retry later. (network, meta_unavailable)"
    assert json.loads(details) == {"reason": "meta_unavailable"}


async def test_unexpected_errors_are_masked(mcp, config_dir, fake_graph):
    write_login(config_dir)
    fake_graph.on("GET", PROFILE_URL, {"unexpected": "shape"})

    with pytest.raises(ToolError) as caught:
        await mcp.call_tool("ig_profile_read", {"method": "get"})

    assert "username" not in str(caught.value)


async def test_platform_and_read_only_flags_fix_the_tool_list():
    async with Client(build_server({"instagram"}, read_only=True)) as only_ig:
        assert "ig_profile_read" in {tool.name for tool in await only_ig.list_tools()}
    async with Client(build_server(set())) as none:
        assert await none.list_tools() == []


async def test_output_schema_is_an_object_root_one_of_with_its_discriminator(mcp):
    [tool] = [tool for tool in await mcp.list_tools() if tool.name == "ig_profile_read"]

    schema = tool.output_schema
    assert schema["type"] == "object"
    assert schema["discriminator"] == {"propertyName": "method"}
    [branch] = schema["oneOf"]
    assert branch["properties"]["method"] == {"const": "get"}
    assert branch["properties"]["result"]["properties"]["biography"] == {"type": "string"}


async def test_skit_mcp_serves_over_stdio_with_its_flags(isolated_env):
    code = "import sys; from social_kit.cli import main; sys.exit(main(sys.argv[1:]))"
    transport = StdioTransport(
        sys.executable,
        ["-c", code, "mcp", "--platform", "ig", "--read-only"],
        env={**os.environ, "SKIT_CONFIG_DIR": str(isolated_env)},
    )
    async with Client(transport) as served:
        assert [tool.name for tool in await served.list_tools()] == ["ig_profile_read"]


def test_skit_mcp_refuses_an_unknown_platform(capsys):
    assert main(["mcp", "--platform", "ig,tiktok"]) == 2
    assert "No platform 'tiktok'" in json.loads(capsys.readouterr().err)["error"]["message"]
