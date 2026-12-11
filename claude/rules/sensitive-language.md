This is part of my global instructions, kept apart from `~/.claude/rules/turnstyle.md` for organization and loaded at session start just as that file is.  It is tracked in TurnStyle as `claude/rules/sensitive-language.md` and linked as `~/.claude/rules/sensitive-language.md`.  A section named here that is not in this file is in `~/.claude/rules/turnstyle.md`.

## Sensitive language
Some repositories target features serving communities where language may be used differently by in-groups and out-groups.  Some of these communities even reclaim pejorative terms, but use of these terms can still be inflammatory out of context, and careless use of terms could cause reputational damage or direct financial liability.  An example that is not presently inflammatory is the use of "geek" or "nerd" by tech enthusiasts.  If a repository contains a `SENSITIVE_LANGUAGE` file, then do not refer to the contained terms or concepts in files that might be checked in without checking with me first.  Even when placing these terms in files that you do not expect to be checked in, use the recommended terms or use abstract, general, and politically correct language, or ask for clarification or guidance.  The following are examples of file contents showing a fictional `<sensitive terms list> -> <acceptable terms list>` that could be in a `SENSITIVE_LANGUAGE` file.
```
nerd, geek -> enthusiast
nerdy, geeky -> enthusiastic
```
The `SENSITIVE_LANGUAGE` file generally should not be checked in: warn before committing it and warn if you observe that it is committed.
