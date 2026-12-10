#!/usr/bin/env python3
"""Search across consolidated Claude Code session archives.

Usage:
    claude-search --archive DIR [options] QUERY [QUERY ...]

Options:
    -a, --archive DIR   Archive root (required); one subdirectory per host
    -H, --host HOST     Limit search to a specific host
    -n, --count N       Max matching sessions to show (default: 20)
    -C, --context N     Lines of text to show per match (default: 3)
    --no-color          Disable color output

Examples:
    claude-search -a ARCHIVE rust borrow checker
    claude-search -a ARCHIVE -H myhost "database migration"
    claude-search -a ARCHIVE --host myhost -n 5 "openssl"
"""

import argparse
import json
import re
import sys
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

# --- ANSI colors -----------------------------------------------------------

RESET = '\033[0m'
BOLD = '\033[1m'
DIM = '\033[2m'
GREEN = '\033[32m'
YELLOW = '\033[33m'
CYAN = '\033[36m'

USE_COLOR = sys.stdout.isatty()


def c(code: str, text: str) -> str:
    """Wraps text in an ANSI color code when color output is enabled."""
    return f'{code}{text}{RESET}' if USE_COLOR else text


# --- Text extraction -------------------------------------------------------


def extract_text(message: dict[str, Any]) -> str:
    """Returns plain text from a message dict (user or assistant)."""
    content = message.get('content', '')
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'text':
                parts.append(block.get('text', ''))
            elif block.get('type') == 'tool_use':
                # Include tool name and text input fields for searchability.
                parts.append(f'[tool:{block.get("name", "")}]')
                inp = block.get('input', {})
                if isinstance(inp, dict):
                    for v in inp.values():
                        if isinstance(v, str):
                            parts.append(v)
            # Skip: thinking, tool_result signatures, etc.
        return '\n'.join(parts)
    return ''


# --- Session parsing -------------------------------------------------------


def iter_session_messages(path: Path) -> Iterator[dict[str, Any]]:
    """Yields parsed JSON objects for user/assistant messages in a session."""
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get('type') in ('user', 'assistant') and 'message' in obj:
                    yield obj
    except OSError:
        pass


def session_summary(
    path: Path, pattern: re.Pattern[str], context_lines: int
) -> dict[str, Any] | None:
    """Summarizes a session if it contains any match.

    Args:
        path: Session JSONL file.
        pattern: Regex matching any query term.
        context_lines: Number of lines of text to show per match.

    Returns:
        A dict with keys first_ts, cwd, session_id and snippets, or None if the
        session has no match.
    """
    messages = list(iter_session_messages(path))
    if not messages:
        return None

    first_ts = messages[0].get('timestamp', '')
    cwd = messages[0].get('cwd', '')

    snippets: list[str] = []
    for obj in messages:
        role = obj['message'].get('role', '')
        text = extract_text(obj['message'])
        if not text:
            continue
        if not pattern.search(text):
            continue
        # Build a short snippet around the first match.
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if pattern.search(line):
                start = max(0, i - 1)
                end = min(len(lines), i + context_lines)
                chunk = '\n'.join(lines[start:end]).strip()
                label = c(CYAN, role.upper())
                snippets.append(f'{label}: {chunk}')
                break  # One snippet per message is enough.

    if not snippets:
        return None

    return {
        'first_ts': first_ts,
        'cwd': cwd,
        'session_id': path.stem,
        'snippets': snippets,
    }


# --- Path display ----------------------------------------------------------


def decode_project_dir(dirname: str) -> str:
    """Best-effort decode of a project dir name such as '-a-b-c' to '/a/b/c'.

    Ambiguous when the original path contained hyphens, but readable.
    """
    if dirname.startswith('-'):
        return '/' + dirname[1:].replace('-', '/')
    return dirname


def format_timestamp(ts: str) -> str:
    """Formats an ISO timestamp as local 'YYYY-MM-DD HH:MM'."""
    try:
        dt = datetime.fromisoformat(ts.replace('Z', '+00:00'))
        local = dt.astimezone()
        return local.strftime('%Y-%m-%d %H:%M')
    except (ValueError, OSError):
        return ts[:16] if ts else 'unknown'


# --- Main ------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    """Parses command-line arguments."""
    p = argparse.ArgumentParser(
        description='Search consolidated Claude Code session archives.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument('query', nargs='+', help='Search terms (all must appear)')
    p.add_argument(
        '-a',
        '--archive',
        required=True,
        help='Archive root directory (one subdirectory per host)',
    )
    p.add_argument('-H', '--host', help='Limit to a specific host')
    p.add_argument(
        '-n',
        '--count',
        type=int,
        default=20,
        metavar='N',
        help='Max sessions to display (default: 20)',
    )
    p.add_argument(
        '-C',
        '--context',
        type=int,
        default=3,
        metavar='N',
        help='Lines of context per match (default: 3)',
    )
    p.add_argument('--no-color', action='store_true', help='Disable color output')
    return p.parse_args()


def main() -> None:
    """Runs the search and prints results."""
    args = parse_args()

    global USE_COLOR
    if args.no_color:
        USE_COLOR = False

    archive = Path(args.archive).expanduser()
    if not archive.is_dir():
        sys.exit(f'Archive directory not found: {archive}')

    # Build a combined regex requiring all query terms (case-insensitive).
    terms = [re.escape(t) for t in args.query]
    # All terms must be present somewhere in the session; search per message
    # with a pattern matching any term, then filter sessions containing all.
    any_pattern = re.compile('|'.join(terms), re.IGNORECASE)
    all_patterns = [re.compile(t, re.IGNORECASE) for t in terms]

    # Collect session files.
    if args.host:
        host_dirs = [archive / args.host]
    else:
        host_dirs = sorted(d for d in archive.iterdir() if d.is_dir())

    results: list[tuple[str, str, str, dict[str, Any]]] = []

    for host_dir in host_dirs:
        host = host_dir.name
        projects_dir = host_dir / 'projects'
        if not projects_dir.is_dir():
            continue
        for proj_dir in projects_dir.iterdir():
            if not proj_dir.is_dir():
                continue
            for session_file in proj_dir.glob('*.jsonl'):
                summary = session_summary(session_file, any_pattern, args.context)
                if summary is None:
                    continue
                # Verify all terms appear somewhere across collected snippets.
                combined = ' '.join(summary['snippets'])
                if not all(p.search(combined) for p in all_patterns):
                    # Fallback: re-read and check full session text.
                    full_text = ' '.join(
                        extract_text(obj['message'])
                        for obj in iter_session_messages(session_file)
                    )
                    if not all(p.search(full_text) for p in all_patterns):
                        continue
                results.append((summary['first_ts'], host, proj_dir.name, summary))

    # Sort newest-first.
    results.sort(key=lambda r: r[0], reverse=True)

    if not results:
        print(c(YELLOW, f'No sessions found matching: {" ".join(args.query)}'))
        return

    shown = results[: args.count]
    print(c(BOLD, f'Found {len(results)} session(s), showing {len(shown)}:\n'))

    for first_ts, host, proj_dirname, summary in shown:
        # Header line.
        ts_str = format_timestamp(first_ts)
        cwd = summary['cwd'] or decode_project_dir(proj_dirname)
        session_id = summary['session_id']
        print(
            c(BOLD, f'[{ts_str}]  {c(GREEN, host)}  {c(CYAN, cwd)}')
            + c(DIM, f'  ({session_id})')
        )

        # Snippets.
        for snippet in summary['snippets'][:3]:
            for line in snippet.splitlines():
                print(f'  {line}')
            print()


if __name__ == '__main__':
    main()
