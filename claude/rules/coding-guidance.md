This is part of my global instructions, kept apart from `~/.claude/rules/turnstyle.md` for organization and loaded at session start just as that file is.  It is tracked in TurnStyle as `claude/rules/coding-guidance.md` and linked as `~/.claude/rules/coding-guidance.md`.  A section named here that is not in this file is in `~/.claude/rules/turnstyle.md`.

## Coding Guidance

### Scripting Language Rules
* **Default to Python**: Use Python for any script or automation task unless a. it is trivial or b. it is a throwaway script. You may use other *languages* without restriction for scripts that will not be checked in. Python written under this rule follows **Python Standards** below.
* **Restrict sh/Bash**: Use sh/Bash only for trivial, short command invocations (e.g., running tests, quick file moves, git operations, binary wrappers). Never write multi-function logic or medium length scripts in Bash, without first asking the user.
* **Where the line is**: Shell has gone out of scope once a script does any *one* of: defines a function, parses flags or options, builds an array or associative array, or exceeds ~40 lines. Any single one of those is enough — write it in Python, or ask, rather than growing the shell script. These are the concrete meaning of "trivial" and "medium length" above.
* **Legacy Bash Migration**: Do not rewrite existing `.sh` files for minor maintenance (e.g., search/replace, line changes). If a task adds new features or complex logic to a legacy script, do not proceed automatically; ask the user first if it should be refactored into Python now or kept in Bash for later refactor.
  * **The direction of the change decides whether you must ask.** *Growing* a legacy `.sh` file — adding lines or adding complexity — triggers the question **every time**, with no "this addition is small enough" exemption and no batching it up to ask once at the end. Stop before making the edit, say what you are about to add, and ask whether to migrate the script to Python now or keep it in Bash for a later refactor. *Shrinking* one — deleting dead code, simplifying, replacing a block with a shorter equivalent — is left to your discretion: proceed without asking. Net-neutral edits (search/replace, renames, in-place fixes that neither lengthen nor complicate) are the "minor maintenance" case above and need no question.
* **Bootstrap shims stay trivial**: When something that should be Python must begin as shell — a bootstrap that runs before Python is available, or an entry point whose consumer requires a shell script — the shell part is a *shim*, not the program. Keep it to ensuring an interpreter and handing off, then put the real logic in Python. Prefer naming the shim for its role (e.g. `bootstrapSetupStuff.sh` → `setupStuff.py`). "It has to be shell" justifies a few lines of shell; it never justifies a shell implementation.

  ```sh
  # bootstrapSetupStuff.sh — the whole thing
  command -v python3 >/dev/null || sudo apt install -y python3
  exec ./setupStuff.py "$@"
  ```

* **Files that are shell *data* are exempt**: A file whose purpose is to be `source`d by shell — a variable/array declaration consumed by other shell scripts (e.g. a `symlink-map.sh` declaring the links a dotfiles repository installs), or a shell rc/profile file — is shell by contract and has nothing to hand off to, so the shim rule does not apply and neither does the Python default, at any length. Keep such files *declarative*: data and settings only. Logic that grows inside one is a signal to move the logic to Python and leave the data behind, not to exempt the logic.

### Python Standards
If no project-specific style is defined in the project's `CLAUDE.md` or `STYLE.md`:
* Conform to the **Google Python Style Guide**.
* Always include type hints for function signatures.
* Use f-strings for string formatting.

### C++ Standards
If no project-specific style is defined in the project's `CLAUDE.md` or `STYLE.md`:
* Conform to the **Google C++ Style Guide**.
* Use `clang-format` before finalizing changes.
