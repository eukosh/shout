# Working through the MCP tools

The MCP tools run the same operations as the CLI, so the platform references' command maps, caveats and SKILL.md's rules all apply. What changes:

- **Tools** are `<platform>_<noun>_read` and `<platform>_<noun>_write`, with the prefixes `ig_`, `fb_` and `threads_`. `method` is the CLI verb: `shout ig post list` is `ig_post_read` with `method: "list"`; `shout fb page settings set` is `fb_page_write` with `method: "settings set"`.
- **Parameters** are flat: the CLI's arguments and options in snake_case (`--alt-text` is `alt_text`, `--from` is `from_`), each applying to the methods its description names. `asset` replaces `--as`. Pass text inline in `text`; the CLI's `--text-file`, `--long-text-file` and `dm get --save` don't exist over MCP. `media` is a list of absolute paths or URLs.
- **Deletes** go only through `<platform>_delete(kind, id, confirm?)`, `kind` being `post`, `story` or `comment` (Threads: `post` or `reply`). The first call, without `confirm`, deletes nothing and answers `confirmation_required` with what it would delete. Show that to the user; after a yes, make the call in `details.rerun` (`{tool, arguments}`). `confirm` comes only from that rerun.
- **Output** is `{method, result}` (deletes: `{kind, result}`), `result` being the CLI's JSON, plus `warnings` (an error's: `details.warnings`) with what the CLI prints as warnings on stderr, pacing ones included.
- **Errors** read `<message> (<type>, <reason>) Details: {json}`, with the same `type`, `reason` and `details` as the CLI: SKILL.md's error table applies.
- **Setup**: `auth_status` lists the logins, the assets and each platform's default, the values `asset` takes. `setup_guide` gives the steps left. Sign-ins stay in the user's terminal (`shout auth login`).
- **A tool you need is missing**: the server was started with `--platform` or `--read-only`. Tell the user which tool is missing and that their MCP configuration leaves it out; the task waits on them.
