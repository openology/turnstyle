# Global Instructions

* Do not run `sudo` commands.  Do not ask for permission to run `sudo` commands.  Instead, ask me to run them.

## Python Standards
* Conform to the **Google Python Style Guide**.
* Always include type hints for function signatures.
* Use f-strings for string formatting.

## C++ Standards
* Conform to the **Google C++ Style Guide**.
* Use `clang-format` before finalizing changes.

## Model Usage
* **Explore** subagents: use model "sonnet" (read-only, pattern matching)
* **claude-code-guide** subagents: use model "sonnet" (factual lookup)
* **general-purpose** subagents doing research/reading: use model "sonnet"
* **general-purpose** subagents writing code or making architectural decisions: use parent model ("opus" or "sonnet" or other)
* **Plan** subagents:  use parent model ("opus" or "sonnet" or other; architectural reasoning)
