# shout

<!-- mcp-name: io.github.eukosh/shout -->

[![CI](https://github.com/eukosh/shout/actions/workflows/ci.yml/badge.svg)](https://github.com/eukosh/shout/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/shout?cacheSeconds=3600)](https://pypi.org/project/shout/)
[![Python](https://img.shields.io/pypi/pyversions/shout?cacheSeconds=3600)](https://pypi.org/project/shout/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/eukosh/shout/blob/main/LICENSE)

CLI (`shout`) and MCP server for Instagram, Facebook Pages and Threads, built on Meta's official APIs. Let Claude Code, Codex, Cursor or Claude Desktop publish, reply, moderate, answer messages and read insights on your accounts, or run the same commands in your own terminal.

shout is an independent open-source project. It is not affiliated with, endorsed by or sponsored by Meta.

## Quick start

```sh
uv tool install shout
shout auth login      # one-time Meta app setup, then sign in
```

Or run it without installing: `uvx shout auth login`.

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), an Instagram professional account linked to a Facebook Page, a Page, a Threads account, or any mix of them, and your own Meta developer app. `shout auth login` walks you through creating the app: it opens each dashboard page, says what to click, and signs you in. The app stays in development mode, so there is no business verification and no App Review. To post local files to Instagram and Threads, also install [`cloudflared`](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/).

```sh
shout ig profile get                               # your Instagram account
shout ig post list --since 30d --metric reach      # last month's posts with their reach
shout fb comment list POST                         # comments on a Page post
shout th post create photo.jpg --text "Hello"      # a Threads image post
```

Every command prints JSON. `shout --help` lists them all.

## Use it from your agent

### Skill: Claude Code, Codex, Cursor and other shell agents

A skill teaches the agent the CLI. It loads only when a task touches Instagram, Facebook or Threads.

```sh
claude plugin install shout --marketplace eukosh/shout   # Claude Code
codex plugin marketplace add eukosh/shout                     # Codex, then:
codex plugin add shout@shout
npx skills add eukosh/shout -g                                # Cursor and others
```

The plugin carries the skill only. Install `shout` itself with `uv tool install shout`.

### MCP: Claude Desktop and other MCP clients

`shout mcp` serves the same operations as tools. In Claude Code:

```sh
claude mcp add shout -- uvx shout mcp
```

In clients configured with JSON:

```json
{
  "mcpServers": {
    "shout": { "command": "uvx", "args": ["shout", "mcp"] }
  }
}
```

The server uses the logins from `shout auth login`, which you run in your own terminal: sign-ins and secrets never pass through the agent. Not set up yet? The model can walk you through the dashboard steps with the `setup_guide` tool.

## Files and environment variables

App credentials and logins live in the user config directory (`~/Library/Application Support/shout/` on macOS, `~/.config/shout/` on Linux) as owner-only files. These environment variables override them:

| Variable | Purpose |
|---|---|
| `SHOUT_CONFIG_DIR` | The whole config directory |
| `SHOUT_META_APP_ID`, `SHOUT_META_APP_SECRET` | Your Meta app's ID and secret |
| `SHOUT_META_THREADS_APP_ID`, `SHOUT_META_THREADS_APP_SECRET` | Your Meta app's Threads ID and secret |
| `SHOUT_INSTAGRAM`, `SHOUT_FACEBOOK`, `SHOUT_THREADS` | The account or Page to work on by default |

## Privacy and terms

shout runs on your machine with your own Meta app. Your tokens go only to Meta. [PRIVACY.md](https://github.com/eukosh/shout/blob/main/PRIVACY.md) says what it stores and who it talks to, and how to delete everything; [TERMS.md](https://github.com/eukosh/shout/blob/main/TERMS.md) covers use. What Meta's APIs don't let shout do is in [known limitations](https://github.com/eukosh/shout/blob/main/docs/known-limitations.md).

## Contributing

See [CONTRIBUTING.md](https://github.com/eukosh/shout/blob/main/CONTRIBUTING.md). Report security issues privately, as [SECURITY.md](https://github.com/eukosh/shout/blob/main/SECURITY.md) describes.

## License

[MIT](https://github.com/eukosh/shout/blob/main/LICENSE). shout is not affiliated with Meta. Instagram, Facebook and Threads are trademarks of Meta Platforms, Inc.
