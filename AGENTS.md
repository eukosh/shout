# social-kit

CLI (`skit`) and MCP server for Instagram, Facebook Pages and Threads, built on Meta's official APIs. Independent, not affiliated with Meta. Built ticket by ticket from `docs/spec.md` (tracked on issue #27).

## Conventions

- An operation is one `@operation` function in `src/social_kit/<platform>/ops/<noun>.py`; the CLI command and the grouped MCP tool are built from the registry. Its docstring is the help text on both.
- `core/` stays platform-neutral (ADR 0003): no `meta/`, platform package, cyclopts or FastMCP imports, no printing or exiting. `tests/test_surface.py` enforces it.
- Tests run offline against `FakeGraph` (`tests/conftest.py`). Every MCP method needs a sample in `tests/samples.py`; regenerate MCP snapshots with `UPDATE_SNAPSHOTS=1` and review the diff.
- CI runs `ruff check`, `ruff format --check` and pytest.

## Agent skills

### Issue tracker

Issues are tracked as GitHub Issues, operated via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default triage labels, each label string equal to its role name. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
