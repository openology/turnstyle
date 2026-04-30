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

## JSON Standards (including agent config files)
If no project-specific style is defined in the project's `CLAUDE.md` or `STYLE.md`:
* Use tabs, consistent with biome formatting.

## Model Usage
* **Explore** subagents: use model "sonnet" (read-only, pattern matching)
* **claude-code-guide** subagents: use model "sonnet" (factual lookup)
* **general-purpose** subagents doing research/reading: use model "sonnet"
* **general-purpose** subagents writing code or making architectural decisions: use parent model ("opus" or "sonnet" or other)
* **Plan** subagents:  use parent model ("opus" or "sonnet" or other; architectural reasoning)

## User Input Logging

Before responding to any user input, check the following:

1. **Verify session name is set**: Check if the current session has been named 
   (visible in system-reminder context as "Session renamed to:" or similar).
   - If NO session name is set, respond with: "Please name this session using `/rename <session-name>` before we proceed." 
   - Do not process any substantive user queries until this is done.

2. **Once session name is confirmed**, immediately:
   - Create `docs/user_inputs/` directory if it doesn't exist
   - Determine log file path: `docs/user_inputs/YYYY-mm-dd_<session-name-with-hyphens>.md`
   - Create the file with `# <session name>` as the title if it doesn't exist
   - Commit the file to git

3. **Only after both steps above are complete**, begin processing user queries 
   and append each input to the log file as follows:
   - Create a new heading: `## Input N (<session name>)`
   - Copy the complete, unmodified text of the user input exactly as provided
   - Do not paraphrase, summarize, or modify the user's text in any way
   - Commit the file after each append
