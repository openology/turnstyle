# Global Instructions

* Do not run `sudo` commands.  Do not ask for permission to run `sudo` commands.  Instead, ask me to run them.
* Use **pnpm** as the Node.js package manager (located at `/home/user0/.local/share/pnpm/pnpm`). Prefer `pnpm dlx` over `npx`, `pnpm add` over `npm install`, etc.

## Sensitive language
Some repositories target features serving communities where language may be used differently by in-groups and out-groups.  Some of these communities even reclaim pejorative terms, but use of these terms can still be inflammatory out of context, and careless use of terms could cause reputational damage or direct financial liability.  An example that is not presently inflammatory is the use of "geek" or "nerd" by tech enthusiasts.  If a repository contains a `SENSITIVE_LANGUAGE` file, then do not refer to the contained terms or concepts in files that might be checked in without checking with me first.  Even when placing these terms in files that you do not expect to be checked in, use the recommended terms or use abstract, general, and politically correct language, or ask for clarification or guidance.  The following are examples of file contents showing a fictional `<sensitive terms list> -> <acceptable terms list>` that could be in a `SENSITIVE_LANGUAGE` file.
```
nerd, geek -> enthusiast
nerdy, geeky -> enthusiastic
```
The `SENSITIVE_LANGUAGE` file generally should not be checked in: warn before committing it and warn if you observe that it is committed.

## Python Standards
If no project-specific style is defined in the project's `CLAUDE.md` or `STYLE.md`:
* Conform to the **Google Python Style Guide**.
* Always include type hints for function signatures.
* Use f-strings for string formatting.

## C++ Standards
If no project-specific style is defined in the project's `CLAUDE.md` or `STYLE.md`:
* Conform to the **Google C++ Style Guide**.
* Use `clang-format` before finalizing changes.

## Model Usage
* **Explore** subagents: use model "sonnet" (read-only, pattern matching)
* **claude-code-guide** subagents: use model "sonnet" (factual lookup)
* **general-purpose** subagents doing research/reading: use model "sonnet"
* **general-purpose** subagents writing code or making architectural decisions: use parent model ("opus" or "sonnet" or other)
* **Plan** subagents:  use parent model ("opus" or "sonnet" or other; architectural reasoning)

## User Input Logging

At the start of every session:

1. If the session has not been named by the user, pause and ask for a session
   name before proceeding with any other work.
2. Create `docs/user_inputs/` in the project root if it does not already exist.
3. Determine the log file path: `docs/user_inputs/YYYY-mm-dd_<session-name>.md`
   (today's date; replace spaces with hyphens in the session name).
4. If the file does not yet exist, create it with a `# <session name>` title
   header.

After each user input, append it to the log file under a
`## Input N (<session name>)` heading, where N increments from 1 within the
session.

After each append, commit the file (alone or bundled with related edits for
that input), unless `docs/user_inputs` is listed in the project's `.gitignore`.
