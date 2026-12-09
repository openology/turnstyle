"""The ``desig`` command line.  ``desig --help`` lists the commands.

Exit status: 0 done, 1 refused (nothing changed), 2 usage error, 3 the user must
decide (nothing changed; the message is the question to put to them).

Design, interpretation rules and maintenance rules: docs/tool-spec-for-desig.md.  Read it
before changing this file, and change it in the same commit.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from . import DecisionNeededError, RefusedError, inputs
from .gitutil import cite, is_ignored, toplevel
from .record import ITEM_KINDS, Record, follow, load, open_record, relocate
from .report import render, tier
from .session import Session, discover

EXIT_REFUSED = 1
EXIT_USAGE = 2
EXIT_DECISION = 3
# Every failed call is saved here, so that nothing it carried is lost.
FAILURE_DIR = Path.home() / '.claude' / 'desig-failures'

DESCRIPTION = """\
Mechanical designator bookkeeping for an agent session.  Writes the session
record docs/designators/<session-id>.tsv (docs/designators/discard/ for a
DISCARD session) and prints the end-of-response report from it.  The session
comes from $CLAUDE_CODE_SESSION_ID.  The turn comes from the session's
user-inputs log, which desig alone keeps from Claude Code's transcript: run
"desig turn" once at the start of each response and pass the id it prints as
--turn to every desig call in that response.

Design, interpretation rules and maintenance: docs/tool-spec-for-desig.md in TurnStyle.
"""

INPUT_HELP = """\
desig is the only writer of the session's user-inputs log: every desig call
first copies from Claude Code's transcript into docs/user_inputs/ the inputs
the log lacks, numbering them, and follows the session into the project it now
runs in.  "desig input" does only this and prints the newest turn id; "desig
turn" prints it without writing.  If the transcript cannot be read, write calls
refuse; record the prompt with "desig input --text -" and pass the turn it
prints as --turn.
"""

APPLY_HELP = """\
One operation per line; blank lines and lines starting with # are skipped:
  note <text>           ask <text>            decide <text>
  note|ask --as <label> <text>   (an item already aired; only when the user asks)
  coin <label> <text>
  sub <id> <text>       extend <id> <text>    answer <id> <text>
  ack|retire|close|dismiss <id or range> ...
  redesignate <id> [--as <label>]   list <heading>   reserve <series> <heading>
All lines are checked and applied together; if any fails, nothing is written.
"""


def _session(args: argparse.Namespace, write_log: bool = True) -> Session:
    """The session, with its log and record where the session now is.

    The log follows the session into the project it now runs in, and the record
    is copied beside it; a rename that flipped DISCARD moves the record.  With
    ``write_log`` false nothing is written, so nothing is copied or moved either.
    """
    session = discover(args.session, args.turn, args.root, write_log)
    args.found_session = session  # tells a failure where the record lives
    if write_log:
        if session.moved_from is not None:
            print(
                f'desig: the session now runs in {session.root}; copied its log '
                f'from {session.moved_from}, which is left as it was',
                file=sys.stderr,
            )
        for moved in (follow(session), relocate(session)):
            if moved:
                print(f'desig: {moved}', file=sys.stderr)
    return session


def _change(args: argparse.Namespace, body: Callable[[Record, str], list[str]]) -> int:
    """Runs one change against the session record and prints what it did."""
    session = _session(args)
    turn = session.require_given_turn()
    with open_record(session, write=True) as record:
        lines = body(record, turn)
    print('\n'.join(lines))
    return 0


def _closed(outcomes: list) -> list[str]:
    return [f'{row.label} {outcome}' for row, outcome in outcomes]


def cmd_item(args: argparse.Namespace) -> int:
    past = getattr(args, 'past_label', None)
    if past is not None:
        return _change(
            args, lambda r, t: [r.add_past(args.kind, past, args.text).label]
        )
    return _change(args, lambda r, t: [r.add_item(args.kind, args.text, t).label])


def cmd_coin(args: argparse.Namespace) -> int:
    return _change(
        args,
        lambda r, t: [
            r.coin(args.label, args.text, t, args.fka, args.outside_block).label
        ],
    )


def cmd_sub(args: argparse.Namespace) -> int:
    return _change(args, lambda r, t: [r.add_sub(args.id, args.text, t).label])


def cmd_extend(args: argparse.Namespace) -> int:
    return _change(args, lambda r, t: [r.extend(args.id, args.text, t).label + '-ext'])


def cmd_revise(args: argparse.Namespace) -> int:
    return _change(
        args,
        lambda r, t: [
            r.revise(args.id, args.text, t, args.dropped, args.authority).label
        ],
    )


def cmd_close(args: argparse.Namespace) -> int:
    return _change(
        args, lambda r, t: _closed(r.close(args.refs, args.verb, t, args.why))
    )


def cmd_answer(args: argparse.Namespace) -> int:
    return _change(
        args, lambda r, t: _closed(r.close([args.id], 'answer', t, args.text))
    )


def cmd_redesignate(args: argparse.Namespace) -> int:
    return _change(
        args,
        lambda r, t: [r.redesignate(args.id, t, args.as_label, args.fka).label],
    )


def cmd_list_new(args: argparse.Namespace) -> int:
    return _change(args, lambda r, t: [r.add_list(args.heading, t).label])


def cmd_list_reserve(args: argparse.Namespace) -> int:
    def body(record: Record, turn: str) -> list[str]:
        row = record.reserve(args.series, args.heading, turn)
        return (
            [f'{args.series.upper()} already used; unchanged']
            if row is None
            else [row.label]
        )

    return _change(args, body)


def _pairs(values: list[str] | None, flag: str) -> list[tuple[str, str]]:
    pairs = []
    for value in values or []:
        ref, sep, text = value.partition('=')
        if not sep or not text.strip():
            raise RefusedError(f'{flag} takes ID=TEXT, not {value!r}.')
        pairs.append((ref.strip(), text.strip()))
    return pairs


def cmd_report(args: argparse.Namespace) -> int:
    session = _session(args)
    with open_record(session, write=False) as record:
        for problem in record.problems:
            print(f'desig: warning: {problem}', file=sys.stderr)
        text = render(
            record,
            session,
            _pairs(args.likely, '--likely'),
            _pairs(args.warn, '--warn'),
        )
    print(text)
    return 0


def cmd_input(args: argparse.Namespace) -> int:
    """Records the user inputs in the session log and prints the current turn."""
    if args.text is None:
        session = _session(args)
        turn = session.require_turn()
        if session.appended:
            print(
                f'desig: recorded {session.appended} new input(s) in '
                f'{session.relative(session.log_path)}',
                file=sys.stderr,
            )
        print(turn)
        return 0
    prompt = sys.stdin.read() if args.text == '-' else args.text
    args.stdin_text = prompt
    if not prompt.strip():
        raise RefusedError('desig input --text: the prompt is empty.')
    session = _session(args, write_log=False)
    result = inputs.record_text(
        session.session_id, session.root, session.log_path, prompt
    )
    print(result.turn)
    return 0


def cmd_turn(args: argparse.Namespace) -> int:
    """Prints the current turn id and writes nothing."""
    session = _session(args, write_log=False)
    print(session.require_turn())
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    session = _session(args)
    path = session.record_path
    print(f'session  {session.session_id}  ({session.title or "unnamed"})')
    print(f'turn     {session.turn or "unknown -- run desig input, or pass --turn"}')
    print(f'inputs   {session.sync_error or "log is in step with the transcript"}')
    print(f'root     {session.root}  (branch {session.branch})')
    print(
        f'log      {session.relative(session.log_path) if session.log_path else "none"}'
    )
    if not path.exists():
        print(f'record   {session.relative(path)}  (not created yet)')
        return 0
    record = load(path)
    live = [r for r in record.rows if r.kind in ITEM_KINDS and r.live]
    notices = sum(r.kind == 'N' for r in live)
    tiers = {
        'full': 'every item in full',
        'line': 'one line each',
        'bulk': 'one line each, bulk-retirement marker, likely-resolved section',
    }
    print(f'record   {session.relative(path)}')
    print(
        f'live     {notices} notices, {len(live) - notices} questions: '
        f'{tiers[tier(len(live))]}'
    )
    print(f'next     {record.next_series()}  (the next fresh series)')
    if session.is_discard:
        print('discard  yes: never commit the log or the record')
    return 0


def cmd_paths(args: argparse.Namespace) -> int:
    """The session files to name in ``git commit --only``, one per line."""
    session = _session(args)
    if session.is_discard:
        print(
            'desig: DISCARD session: commit neither the log nor the record.',
            file=sys.stderr,
        )
        return 0
    for path in (session.log_path, session.record_path):
        if path is None or not path.exists():
            continue
        shown = session.relative(path)
        if shown == str(path):
            print(
                f'desig: {path} lies outside {session.root}; not listed.',
                file=sys.stderr,
            )
        elif is_ignored(path, session.root):
            print(f'desig: {shown} is git-ignored; not listed.', file=sys.stderr)
        else:
            print(shown)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    path = Path(args.file) if args.file else _session(args).record_path
    problems = load(path).check()
    for problem in problems:
        print(f'{path}: {problem}')
    if not problems:
        print(f'OK: {path}')
    return EXIT_REFUSED if problems else 0


def cmd_cite(args: argparse.Namespace) -> int:
    for rev in args.revs:
        print(cite(rev, Path.cwd()))
    return 0


def _apply_line(record: Record, turn: str, verb: str, rest: str) -> str:
    """One line of ``desig apply``: returns what it did."""
    first, _, tail = rest.partition(' ')
    if verb in ('note', 'ask', 'decide'):
        kind = {'note': 'N', 'ask': 'Q', 'decide': 'D'}[verb]
        if first == '--as' and verb != 'decide':
            label, _, text = tail.partition(' ')
            return record.add_past(kind, label, text).label
        return record.add_item(kind, rest, turn).label
    if verb == 'coin':
        return record.coin(first, tail, turn).label
    if verb == 'sub':
        return record.add_sub(first, tail, turn).label
    if verb == 'extend':
        return record.extend(first, tail, turn).label + '-ext'
    if verb == 'answer':
        return '; '.join(_closed(record.close([first], 'answer', turn, tail)))
    if verb in ('ack', 'retire', 'close', 'dismiss'):
        return '; '.join(_closed(record.close(rest.split(), verb, turn)))
    if verb == 'redesignate':
        words = rest.split()
        as_label = words[words.index('--as') + 1] if '--as' in words[:-1] else None
        return record.redesignate(words[0], turn, as_label, '--fka' in words).label
    if verb == 'list':
        return record.add_list(rest, turn).label
    row = record.reserve(first, tail, turn)  # verb == 'reserve'
    return f'{first.upper()} already used; unchanged' if row is None else row.label


APPLY_VERBS = {
    'note': 1,
    'ask': 1,
    'decide': 1,
    'coin': 2,
    'sub': 2,
    'extend': 2,
    'answer': 2,
    'ack': 1,
    'retire': 1,
    'close': 1,
    'dismiss': 1,
    'redesignate': 1,
    'list': 1,
    'reserve': 2,
}


def cmd_apply(args: argparse.Namespace) -> int:
    ops = []
    args.stdin_text = sys.stdin.read()
    for number, line in enumerate(args.stdin_text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        verb, _, rest = line.partition(' ')
        rest = rest.strip()
        needed = APPLY_VERBS.get(verb, 0)
        if verb in ('note', 'ask') and rest.startswith('--as '):
            needed = 3  # --as <label> <text>
        if verb not in APPLY_VERBS or len(rest.split(' ', needed - 1)) < needed:
            print(f'desig apply: line {number}: cannot parse {line!r}', file=sys.stderr)
            print(APPLY_HELP, file=sys.stderr)
            return EXIT_USAGE
        ops.append((verb, rest))
    if not ops:
        print('desig apply: no operations given on standard input', file=sys.stderr)
        return EXIT_USAGE
    return _change(
        args, lambda r, t: [f'{v} -> {_apply_line(r, t, v, rest)}' for v, rest in ops]
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='desig',
        description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        '--session',
        help='session id or unique prefix (default: $CLAUDE_CODE_SESSION_ID)',
    )
    parser.add_argument(
        '--turn',
        help='turn id <turn>.<stamp> from "desig turn"; required by every call that '
        'writes the record',
    )
    parser.add_argument(
        '--root', type=Path, help='project root holding docs/designators/'
    )
    sub = parser.add_subparsers(dest='command', required=True, metavar='COMMAND')

    for name, kind, what in (
        ('note', 'N', 'a notice'),
        ('ask', 'Q', 'a question'),
        ('decide', 'D', 'a decision taken'),
    ):
        p = sub.add_parser(name, help=f'record {what}; prints its designator (M1)')
        p.add_argument('text')
        if kind != 'D':
            p.add_argument(
                '--as',
                dest='past_label',
                metavar='LABEL',
                help=(
                    'record an item already aired under LABEL, with no turn '
                    '(born --); only when the user asks for it'
                ),
            )
        p.set_defaults(handler=cmd_item, kind=kind)

    p = sub.add_parser(
        'coin', help='record a designator the user coined, as a live notice'
    )
    p.add_argument('label', help='the label as the user wrote it, e.g. ZA8')
    p.add_argument('text')
    p.add_argument('--fka', metavar='OLD', help='an old label the user gave it')
    p.add_argument(
        '--outside-block',
        action='store_true',
        help='the user wrote a label outside ZA-ZZ; record it anyway',
    )
    p.set_defaults(handler=cmd_coin)

    p = sub.add_parser('sub', help='add a sub-item to a live item: H2 -> H2.a')
    p.add_argument('id')
    p.add_argument('text')
    p.set_defaults(handler=cmd_sub)

    p = sub.add_parser(
        'extend', help='grow a live item with a new instance (ORIGINAL/EXT)'
    )
    p.add_argument('id')
    p.add_argument('text')
    p.set_defaults(handler=cmd_extend)

    p = sub.add_parser(
        'revise', help='rewrite a summary behind the revision guard (M11)'
    )
    p.add_argument('id')
    p.add_argument('text')
    p.add_argument('--dropped', help='what the new text drops')
    p.add_argument('--authority', help='where the user sanctioned dropping it')
    p.set_defaults(handler=cmd_revise)

    for verb, what in (
        ('ack', 'acknowledge notices (a read-receipt only, on questions)'),
        ('retire', 'retire notices or questions'),
        ('close', 'close notices or questions'),
        ('dismiss', 'dismiss questions'),
    ):
        p = sub.add_parser(verb, help=what)
        p.add_argument(
            'refs', nargs='+', metavar='ID', help='designator or range KK1-KK7'
        )
        p.add_argument('--why', help='note appended to each row')
        p.set_defaults(handler=cmd_close, verb=verb)

    p = sub.add_parser('answer', help='record the answer to a question')
    p.add_argument('id')
    p.add_argument('text', help='the answer, as given')
    p.set_defaults(handler=cmd_answer)

    p = sub.add_parser('redesignate', help='give a live item a new designator: S8 (H4)')
    p.add_argument('id')
    p.add_argument(
        '--as', dest='as_label', metavar='LABEL', help='the new label the user named'
    )
    p.add_argument(
        '--fka', action='store_true', help='write the old label as (FKA <old>)'
    )
    p.set_defaults(handler=cmd_redesignate)

    p = sub.add_parser('list', help='chat-list letters (M2)')
    list_sub = p.add_subparsers(dest='list_command', required=True, metavar='ACTION')
    q = list_sub.add_parser(
        'new', help='allocate the next series for a list; prints it'
    )
    q.add_argument('heading')
    q.set_defaults(handler=cmd_list_new)
    q = list_sub.add_parser('reserve', help='record a series as spoken for')
    q.add_argument('series')
    q.add_argument('heading', help='the list heading, or why the series is spoken for')
    q.set_defaults(handler=cmd_list_reserve)

    p = sub.add_parser(
        'report', help='print the end-of-response report, to paste verbatim'
    )
    p.add_argument(
        '--likely',
        action='append',
        metavar='ID=WHY',
        help='likely-resolved item (11+ live)',
    )
    p.add_argument(
        '--warn', action='append', metavar='ID=TEXT', help='warning re-flagging an item'
    )
    p.set_defaults(handler=cmd_report)

    p = sub.add_parser(
        'input',
        help='record user inputs in the session log; print the current turn',
        description=INPUT_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        '--text',
        help='record this prompt yourself (- reads standard input) when the '
        'transcript cannot be read; then pass the printed turn as --turn',
    )
    p.set_defaults(handler=cmd_input)

    p = sub.add_parser('turn', help='print the current turn id; writes nothing')
    p.set_defaults(handler=cmd_turn)

    p = sub.add_parser('status', help='session, turn, live counts and tier')
    p.set_defaults(handler=cmd_status)

    p = sub.add_parser('paths', help='session files to name in git commit --only')
    p.set_defaults(handler=cmd_paths)

    p = sub.add_parser('check', help='check a record against the format')
    p.add_argument('--file', help="record to check (default: this session's)")
    p.set_defaults(handler=cmd_check)

    p = sub.add_parser('cite', help='print <sha7> @<author date> for commits')
    p.add_argument('revs', nargs='+', metavar='REV')
    p.set_defaults(handler=cmd_cite)

    p = sub.add_parser(
        'apply',
        help='apply a batch of operations from standard input, all or nothing',
        description=APPLY_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.set_defaults(handler=cmd_apply)
    return parser


def failure_paths(args: argparse.Namespace | None, argv: list[str]) -> list[Path]:
    """Where a failed call is logged: beside the record first, then FAILURE_DIR.

    Beside the record is ``.<session-id>.failures.log``, which the global
    excludes file ignores; it is the copy a sandboxed session can always write.  When the call
    failed before the session was found, the directory is docs/designators/ under
    --root or the git root of the working directory, and with neither there is
    only the FAILURE_DIR copy.
    """
    session = getattr(args, 'found_session', None)
    if session is not None:
        sid, directory = session.session_id, session.record_path.parent
    else:
        sid = getattr(args, 'session', None)
        if args is None and '--session' in argv[:-1]:
            sid = argv[argv.index('--session') + 1]
        sid = sid or os.environ.get('CLAUDE_CODE_SESSION_ID') or 'unknown-session'
        root = getattr(args, 'root', None) or toplevel(Path.cwd())
        directory = root / 'docs' / 'designators' if root is not None else None
    paths = [directory / f'.{sid}.failures.log'] if directory is not None else []
    return [*paths, FAILURE_DIR / f'{sid}.log']


def failure_entry(
    argv: list[str], code: int, error: str, stdin_text: str | None
) -> str:
    """One failed call as the failure log records it."""
    lines = [
        f'== {datetime.now().isoformat(timespec="seconds")}  exit {code}  '
        f'cwd {Path.cwd()}',
        f'argv: {argv!r}',
    ]
    if stdin_text:
        lines += ['stdin:', stdin_text.rstrip('\n')]
    lines += ['error:', error.rstrip('\n') or '(none printed)', '']
    return '\n'.join(lines) + '\n'


def _append(path: Path, text: str) -> OSError | None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a', encoding='utf-8') as fh:
            fh.write(text)
    except OSError as err:
        return err
    return None


def _report_failure(
    argv: list[str], code: int, error: str, args: argparse.Namespace | None
) -> None:
    """Logs a failed call to every failure log it can write, and says so.

    The message names the first copy written; a later copy that cannot be
    written is mentioned only when no earlier one was.
    """
    entry = failure_entry(argv, code, error, getattr(args, 'stdin_text', None))
    saved, problems = None, []
    for path in failure_paths(args, argv):
        err = _append(path, entry)
        if err is None:
            saved = saved or path
        elif saved is None:
            problems.append(f'{path}: {err}')
    if saved is not None:
        where = f'The call is saved in {saved}.'
        if problems:
            where += f'  It could not be saved in {"; ".join(problems)}.'
    else:
        where = f'The call could not be saved ({"; ".join(problems)}).'
    print(
        f'desig: NOTHING WAS RECORDED by this call.  {where}  Fix it and run it '
        'again.  Any command chained after it with && did not run either.',
        file=sys.stderr,
    )


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    captured = io.StringIO()
    try:
        with contextlib.redirect_stderr(captured):
            args = build_parser().parse_args(argv)
    except SystemExit as exit_:
        sys.stderr.write(captured.getvalue())
        code = exit_.code if isinstance(exit_.code, int) else EXIT_USAGE
        if code:
            _report_failure(argv, code, captured.getvalue(), None)
        return code
    sys.stderr.write(captured.getvalue())
    error = io.StringIO()
    try:
        with contextlib.redirect_stderr(error):
            code = args.handler(args)
    except RefusedError as err:
        print(f'desig: refused: {err}', file=error)
        code = EXIT_REFUSED
    except DecisionNeededError as err:
        print(f"desig: needs the user's decision: {err}", file=error)
        code = EXIT_DECISION
    sys.stderr.write(error.getvalue())
    if code:
        _report_failure(argv, code, error.getvalue(), args)
    return code
