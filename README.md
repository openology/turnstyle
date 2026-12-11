# TurnStyle

Note: although initially developed for use with Claude Code, these rules and
tools are being extended to work with additional agents.

Global instructions, rules, hooks, skills and tools for
[Claude Code](https://claude.com/claude-code), meant to be installed into
`~/.claude` on every machine a person works from.  It is usable on its own or
as a git submodule of a larger dotfiles repository.

The base content here is shared and public.  Anything personal or
machine-specific -- private rules, settings that name local paths, terms that
must never be published -- lives in an *overlay* outside this repository and is
composed with the base at install time.  See `docs/overlays.md`.

## Layout

| Path | What it is |
|---|---|
| `claude/` | What `install.py` links into `~/.claude`: `rules/` (TurnStyle's instructions are `rules/turnstyle.md`), `docs/`, `hooks/`, `skills/`, and `settings.json`, the settings subset the hooks need. |
| `bin/` | Commands; put this directory on `PATH`.  Its subdirectories are not commands. |
| `bin/hooks/` | Git and pre-commit hooks. |
| `bin/internal/` | Library code for the commands. |
| `bin/tests/` | Tests: `python3 bin/tests/<file>.py`. |
| `docs/` | Design notes and references. |
| `state/` | Untracked per-machine state, including the live settings file. |

## Install

```sh
./install.py --adopt-settings            # first time, base only
./install.py --overlay ~/path/to/overlay # with an overlay
```

## Your own `~/.claude/CLAUDE.md`

TurnStyle never writes `~/.claude/CLAUDE.md`; it is yours.  Claude Code loads it
and every rule file in `~/.claude/rules/`, `turnstyle.md` included, at session
start.  Claude Code concatenates instruction files rather than ranking them, so
if your instructions should win where they conflict with TurnStyle's, say so in
your file.

## Contributing

See `CONTRIBUTING.md`.

## License

Apache License 2.0; see `LICENSE`.
