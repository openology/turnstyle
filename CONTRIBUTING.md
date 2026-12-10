# Contributing

Contributions are welcome as pull requests from a fork, or as commits pushed by
anyone with write access.  Either way, the same checks apply.

## Before you commit

This repository uses [pre-commit](https://pre-commit.com).  Install the hooks
once per clone with `pre-commit install`, unless your machine already runs
pre-commit from a global git hook.

The hooks include two checks against publishing something private:

* **gitleaks** scans for secrets.
* **check-forbidden-terms** rejects staged content matching any term in your
  machine's private term files: names of clients, employers, hosts or people
  that must never appear here.  The terms stay on your machine; see
  `docs/forbidden-terms.md`, and `docs/forbidden-terms.example.txt` for a
  complete example.

## What belongs here

Only what is useful to anyone: rules, hooks, skills and tools with no personal
paths, hostnames, account names or private references.  Personal and
per-machine material belongs in an overlay (`docs/overlays.md`), which this
repository never tracks.
