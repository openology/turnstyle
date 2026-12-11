# Overlays: per-user and per-machine modifications

This repository holds only what is useful to anyone.  Everything personal or
machine-specific lives in an *overlay*: a directory outside this repository,
usually tracked in a private repository of your own, that `install.py` composes
with the base.

## Installing

```sh
./install.py --overlay ~/my-dotfiles/claude-overlay \
             --overlay ~/my-dotfiles/claude-overlay/host/$(hostname)
```

Overlays apply in the order given, so put the per-machine one last.  The list
is saved in `state/install.json`; a later `./install.py` with no `--overlay`
reuses it, and `--no-overlays` installs the base alone.  `--dry-run` shows what
would change.  Add `bin/` to your `PATH` for `desig`, `claude-settings-check`
and the other commands.

## What an overlay may contain

| Path in the overlay | Effect |
|---|---|
| `CLAUDE.md` | Not allowed: `install.py` refuses an overlay that has one.  Personal instructions go in your own `~/.claude/CLAUDE.md`, which TurnStyle never writes, or in the overlay's `rules/`. |
| `rules/<name>.md` | Linked into `~/.claude/rules/`.  A name the base also uses replaces the base's file. |
| `docs/`, `hooks/`, `skills/` | Likewise, into `~/.claude/docs/`, `~/.claude/hooks/` and `~/.claude/skills/`. |
| `settings.json` | A subset of Claude Code settings the live settings must contain; see below. |

Every entry is optional; an empty directory is a valid overlay.

## Settings

Claude Code reads and rewrites `~/.claude/settings.json` itself, so it is not
generated.  `install.py` links it to `state/settings/claude-settings.json`,
which is git-ignored and which you edit by hand (Claude Code edits it too).  To
move an existing file there on first install, pass `--adopt-settings`.

`claude/settings.json` here and each overlay's `settings.json` are *subsets*:
what the live file must contain.  `claude-settings-check` (also run at the end
of every install) works in `state/settings/`:

1. canonicalizes the live file to `canonical-claude-settings.json`;
2. applies `claude/settings.json` to it, giving `generated-claude-settings.json`;
3. applies each overlay's `settings.json` in order and canonicalizes the
   result to `user-generated-claude-settings.json`;
4. diffs that against `canonical-claude-settings.json`.

Applying a subset merges objects key by key, adds each array element the live
array lacks, and replaces any other value.  A subset cannot remove anything.

If the two differ, the check prints a loud banner and the diff, and exits 1.
Then either edit the live file by hand to match
`user-generated-claude-settings.json`, or run
`claude-settings-check --reconcile`, which offers, difference by difference, to
change the overlay that produced it so that it agrees with the live file.  The
check never writes the live file.

## Private forbidden terms

An overlay is also the natural home for the term file that
`bin/hooks/check-forbidden-terms.py` reads; see `CONTRIBUTING.md`.
