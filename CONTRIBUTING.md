# Contributing

Thanks for helping. Bug reports, ideas and pull requests are all welcome. For a larger
change, open an issue first so we can agree on the shape.

## Setup

You need [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/eukosh/social-kit
cd social-kit
uv run skit --help
```

## Checks

CI runs these on every pull request. Run them before you push:

```sh
uv run pytest                                      # offline; Meta is faked
uv run ruff check --fix . && uv run ruff format .  # lint and format
```

Tests never call Meta: every Graph request goes to `FakeGraph` (`tests/conftest.py`).

## How the code fits together

[docs/spec.md](docs/spec.md) is the design, [GLOSSARY.md](GLOSSARY.md) its vocabulary,
[docs/adr/](docs/adr/) the decisions that are hard to reverse, and [AGENTS.md](AGENTS.md)
the working rules. In short:

- An operation is one `@operation` function in `src/social_kit/<platform>/ops/<noun>.py`.
  The CLI command and the grouped MCP tool are built from it, and its docstring is the help
  text on both, so write it for both.
- `core/` stays platform-neutral ([ADR 0003](docs/adr/0003-platform-neutral-core.md));
  `tests/test_surface.py` enforces it.
- Every MCP method needs a sample in `tests/samples.py`. Changing an operation's signature,
  docstring or model changes the MCP tools: regenerate the snapshots with
  `UPDATE_SNAPSHOTS=1 uv run pytest tests/test_surface.py` and include the diff in your
  pull request.
- Docs never show a token or secret passed as an argument or in a URL, and never
  `pip install` anything but `social-kit`. `tests/test_packaging.py` checks.

## Pull request titles

Pull requests are squash-merged, and the title becomes both the commit message and the
changelog line. Titles follow [Conventional Commits](https://www.conventionalcommits.org/),
and a check enforces it:

| Type | Use for | In the changelog |
|---|---|---|
| `feat` | something users can now do | Added |
| `fix` | a bug users could hit | Fixed |
| `perf`, `revert` | other behavior changes | Changed |
| `docs`, `refactor`, `test`, `build`, `ci`, `chore` | everything else | hidden |

Write the title for users: `feat(ig): hide and unhide comments`, not
`feat: add hide param`. Mark a breaking change with `!` (`feat!: rename --since to --from`)
and explain the migration in the description. Until 1.0, both `feat` and breaking changes
bump the minor version, and `fix` the patch version.

To correct the changelog entry of a pull request that is already merged, edit its
description and add the text to use instead:

```
BEGIN_COMMIT_OVERRIDE
fix(th): report a clear error when a reply is too long
END_COMMIT_OVERRIDE
```

## Releasing (maintainers)

[Release Please](https://github.com/googleapis/release-please) keeps a release pull
request open that bumps the version in `pyproject.toml`, `uv.lock`,
`.claude-plugin/plugin.json` and `server.json`, and adds the changelog entry. Merging it
tags the release and creates the GitHub release. The Release workflow then runs the tests,
publishes to PyPI, publishes `server.json` to the MCP Registry, and attaches the built
files to the GitHub release.

The release pull request shows no checks, because pull requests opened by GitHub Actions
don't trigger workflows. That's expected: the release job runs the tests again before it
publishes.

If publishing fails, rerun the failed jobs, or run the Release workflow by hand with the
release's tag.

### Repository settings

- Settings → General → Pull Requests: allow only squash merging, with "Pull request title"
  as the default commit message. Otherwise a one-commit pull request lands with its commit
  message, and the changelog misses it.
- Settings → Actions → General: allow GitHub Actions to create pull requests.

### First release

Release Please only takes over once a release exists, so `v0.1.0` is made by hand. All
version files already say `0.1.0`.

1. Settings → Environments: create an environment named `pypi`.
2. On PyPI, add a [pending trusted publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
   for the project `social-kit`: owner `eukosh`, repository `social-kit`, workflow
   `release.yml`, environment `pypi`.
3. Tag the release commit on `main` and create its GitHub release:

   ```sh
   git tag v0.1.0 && git push origin v0.1.0
   gh release create v0.1.0 --title v0.1.0 --notes "First release."
   ```

4. Run the Release workflow with that tag. It builds, publishes to PyPI (which turns the
   pending publisher into a regular one), publishes to the MCP Registry and attaches the
   files:

   ```sh
   gh workflow run release.yml -f tag=v0.1.0
   ```

5. If Release Please opened a release pull request before the tag existed, close it. The
   next push to `main` opens one that starts from `v0.1.0`.

The MCP Registry needs no setup: the workflow signs in with GitHub OIDC as the repository
owner, which owns the `io.github.eukosh/` namespace, and the registry checks the
`mcp-name` comment in the README on PyPI.
