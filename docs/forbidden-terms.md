# Forbidden terms

This repository is public, but the people who contribute to it work for
clients and employers, on machines with names, alongside other people.  Some
of those names must never appear here.  They cannot be listed here either,
because listing them would publish them.  So each contributor keeps their own
list outside the repository, and two tools use it: a pre-commit hook that
keeps new commits clean, and a recipe for redacting history that is already
written.

`forbidden-terms.example.txt`, beside this file, is a complete term file for
an invented company.  Start from it.

## The term file

One Python regular expression per line, matched case-insensitively anywhere in
a line.  Blank lines and lines starting with `#` are ignored.

Write the narrowest pattern that still covers the secret.  A pattern that also
matches ordinary words in this repository fails ordinary commits, and a
contributor who learns to work around the hook has stopped being protected by
it.  The example file shows the trade-off with the word "tree".

Keep the file outside every repository that it protects, or in this
repository's `state/` directory, which is never tracked.

## Checking new commits

`bin/hooks/check-forbidden-terms.py` runs from `.pre-commit-config.yaml`.  It
reads every term file named by

```sh
git config --add turnstyle.forbiddenTermsFile ~/path/to/terms.txt
```

(repeat the command for each file), plus `state/forbidden-terms.txt` when it
exists.  It scans the staged content and path of every file the commit adds or
changes, and fails the commit on a match.  Its output names the path and line,
never the term or the matched text, so a terminal log or CI transcript does not
leak what it protects.

With no term file configured the hook warns and passes, so that a contributor
with nothing private is not blocked.  A machine that does have private terms
should make that case fail:

```sh
git config turnstyle.forbiddenTermsRequired true
```

## Redacting history

The hook protects commits made after it is configured.  Content written before
then, for example when material is extracted from a private repository into
this one, needs its history rewritten.
[git filter-repo](https://github.com/newren/git-filter-repo) can replace every
match with `<REDACTED>` in every file and every commit message.  Its
`--replace-text` file takes one rule per line, so convert the term file first:

```sh
python3 - ~/path/to/terms.txt > /tmp/redact.txt <<'EOF'
import sys
for line in open(sys.argv[1]):
    term = line.strip()
    if term and not term.startswith('#'):
        print(f'regex:(?i){term}==><REDACTED>')
EOF
git filter-repo --replace-text /tmp/redact.txt --replace-message /tmp/redact.txt
```

Run it on a fresh clone.  It rewrites every commit, so do it before the
history is published, never after.  Then search the rewritten history for
each term (`git log -p --all -i -G '<term>'` lists nothing when it is gone),
and delete `/tmp/redact.txt`, which holds the terms.
