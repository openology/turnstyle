#!/usr/bin/env python3
"""Analyze Claude Code token usage from session JSONL files.

Usage:
    python3 analyze_claude_token_usage.py [--days N]

Default: analyze sessions from the last 30 days.
"""

import argparse
import glob
import json
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--days',
        type=int,
        default=30,
        help='Number of days to look back (default: 30)',
    )
    parser.add_argument(
        '--projects-dir',
        default=os.path.expanduser('~/.claude/projects'),
        help='Claude projects directory',
    )
    return parser.parse_args()


def analyze_session(jsonl_path: str) -> dict | None:
    """Parse a single session JSONL file and return token usage data."""
    stat = os.stat(jsonl_path)
    projects_dir = os.path.expanduser('~/.claude/projects')
    project = jsonl_path.replace(projects_dir + '/', '').split('/')[0]
    session_id = os.path.basename(jsonl_path).replace('.jsonl', '')
    is_subagent = '/subagents/' in jsonl_path

    tokens: dict[str, int] = {
        'input': 0,
        'output': 0,
        'cache_read': 0,
        'cache_write_1h': 0,
        'cache_write_5m': 0,
    }
    models: dict[str, dict[str, int]] = defaultdict(
        lambda: {'input': 0, 'output': 0, 'cache_read': 0, 'cache_write': 0}
    )
    msg_count = 0
    tool_calls = 0
    session_title = ''

    try:
        with open(jsonl_path) as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue

                etype = entry.get('type')

                if etype in ('custom-title', 'agent-name') and not session_title:
                    session_title = entry.get('customTitle') or entry.get(
                        'agentName', ''
                    )

                if etype != 'assistant':
                    continue

                message = entry.get('message', {})
                if not isinstance(message, dict):
                    continue

                usage = message.get('usage', {})
                model = message.get('model', 'unknown')

                if usage:
                    inp = usage.get('input_tokens', 0) or 0
                    out = usage.get('output_tokens', 0) or 0
                    cr = usage.get('cache_read_input_tokens', 0) or 0

                    cache_creation = usage.get('cache_creation', {})
                    cw_1h = cache_creation.get('ephemeral_1h_input_tokens', 0) or 0
                    cw_5m = cache_creation.get('ephemeral_5m_input_tokens', 0) or 0
                    # Fallback: top-level cache_creation_input_tokens
                    cw_total = usage.get('cache_creation_input_tokens', 0) or 0
                    if cw_1h == 0 and cw_5m == 0 and cw_total > 0:
                        cw_1h = cw_total

                    tokens['input'] += inp
                    tokens['output'] += out
                    tokens['cache_read'] += cr
                    tokens['cache_write_1h'] += cw_1h
                    tokens['cache_write_5m'] += cw_5m

                    models[model]['input'] += inp
                    models[model]['output'] += out
                    models[model]['cache_read'] += cr
                    models[model]['cache_write'] += cw_1h + cw_5m
                    msg_count += 1

                content = message.get('content', [])
                if isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict) and block.get('type') == 'tool_use':
                            tool_calls += 1
    except OSError:
        return None

    total = tokens['input'] + tokens['output'] + tokens['cache_read']
    if total == 0:
        return None

    return {
        'project': project,
        'session_id': session_id,
        'session_title': session_title,
        'is_subagent': is_subagent,
        'file': jsonl_path,
        'size_kb': stat.st_size // 1024,
        'mtime': datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).strftime(
            '%Y-%m-%d'
        ),
        'tokens': tokens,
        'models': {k: dict(v) for k, v in models.items()},
        'msg_count': msg_count,
        'tool_calls': tool_calls,
        'total_tokens': total,
    }


def cache_hit_rate(t: dict[str, int]) -> float:
    cw = t.get('cache_write', 0) or t.get('cache_write_1h', 0) + t.get(
        'cache_write_5m', 0
    )
    denom = t.get('cache_read', 0) + cw + t.get('input', 0)
    return t.get('cache_read', 0) / denom * 100 if denom > 0 else 0.0


def main() -> None:
    args = parse_args()
    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=args.days)

    sessions = []
    for jsonl in glob.glob(f'{args.projects_dir}/**/*.jsonl', recursive=True):
        mtime = datetime.fromtimestamp(os.stat(jsonl).st_mtime, tz=timezone.utc)
        if mtime < cutoff:
            continue
        result = analyze_session(jsonl)
        if result:
            sessions.append(result)

    sessions.sort(key=lambda s: s['total_tokens'], reverse=True)

    print(f'=== Claude Code Token Analysis (last {args.days} days) ===')
    print(f'Sessions analyzed: {len(sessions)}')
    print()

    all_t: dict[str, int] = {
        'input': sum(s['tokens']['input'] for s in sessions),
        'output': sum(s['tokens']['output'] for s in sessions),
        'cache_read': sum(s['tokens']['cache_read'] for s in sessions),
        'cache_write_1h': sum(s['tokens']['cache_write_1h'] for s in sessions),
        'cache_write_5m': sum(s['tokens']['cache_write_5m'] for s in sessions),
    }
    all_total = sum(s['total_tokens'] for s in sessions)
    all_cw = all_t['cache_write_1h'] + all_t['cache_write_5m']

    print('=== Aggregate Token Usage ===')
    print(f'  Input tokens:            {all_t["input"]:>12,}')
    print(f'  Output tokens:           {all_t["output"]:>12,}')
    print(f'  Cache reads:             {all_t["cache_read"]:>12,}')
    print(f'  Cache writes (1h):       {all_t["cache_write_1h"]:>12,}')
    print(f'  Cache writes (5m):       {all_t["cache_write_5m"]:>12,}')
    print(
        f'  Total (excl cache hits): {all_t["input"] + all_t["output"] + all_cw:>12,}'
    )
    print(f'  Total (incl cache hits): {all_total:>12,}')
    denom = all_t['cache_read'] + all_cw + all_t['input']
    hit_rate = all_t['cache_read'] / denom * 100 if denom > 0 else 0.0
    print(f'  Cache hit rate:          {hit_rate:>11.1f}%')
    print()

    print('=== Token Usage by Project ===')
    by_project: dict[str, dict] = defaultdict(
        lambda: {
            'input': 0,
            'output': 0,
            'cache_read': 0,
            'cache_write_1h': 0,
            'cache_write_5m': 0,
            'sessions': 0,
        }
    )
    for s in sessions:
        p = by_project[s['project']]
        for k in ('input', 'output', 'cache_read', 'cache_write_1h', 'cache_write_5m'):
            p[k] += s['tokens'][k]
        p['sessions'] += 1

    for proj, t in sorted(
        by_project.items(),
        key=lambda x: x[1]['input'] + x[1]['output'] + x[1]['cache_read'],
        reverse=True,
    )[:12]:
        cw = t['cache_write_1h'] + t['cache_write_5m']
        denom2 = t['cache_read'] + cw + t['input']
        hr = t['cache_read'] / denom2 * 100 if denom2 > 0 else 0
        print(
            f'  {proj[-42:]:<42}  n={t["sessions"]:>3}  '
            f'in={t["input"]:>9,}  out={t["output"]:>8,}  '
            f'cache_r={t["cache_read"]:>11,}  hit={hr:.0f}%'
        )
    print()

    print('=== Top 20 Sessions by Token Usage ===')
    for s in sessions[:20]:
        cw = s['tokens']['cache_write_1h'] + s['tokens']['cache_write_5m']
        denom3 = s['tokens']['cache_read'] + cw + s['tokens']['input']
        hr = s['tokens']['cache_read'] / denom3 * 100 if denom3 > 0 else 0
        subag = '[sub]' if s['is_subagent'] else '     '
        title_short = (s['session_title'] or s['session_id'])[:30]
        print(
            f'  {s["mtime"]}  {subag}  {title_short:<30}  '
            f'total={s["total_tokens"]:>9,}  in={s["tokens"]["input"]:>6,}  '
            f'out={s["tokens"]["output"]:>6,}  cache_r={s["tokens"]["cache_read"]:>10,}  '
            f'hit={hr:.0f}%  msgs={s["msg_count"]:>4}  tools={s["tool_calls"]:>4}'
        )
    print()

    main_total = sum(s['total_tokens'] for s in sessions if not s['is_subagent'])
    sub_total = sum(s['total_tokens'] for s in sessions if s['is_subagent'])
    print('=== Subagent vs Main Agent ===')
    print(f'  Main agent tokens:  {main_total:>12,}')
    print(f'  Subagent tokens:    {sub_total:>12,}')
    if all_total > 0:
        print(f'  Subagent fraction:  {sub_total / all_total * 100:>11.1f}%')
    print()

    print('=== Model Distribution ===')
    model_totals: dict[str, dict[str, int]] = defaultdict(
        lambda: {'input': 0, 'output': 0, 'cache_read': 0, 'cache_write': 0}
    )
    for s in sessions:
        for model, mt in s['models'].items():
            for k in ('input', 'output', 'cache_read', 'cache_write'):
                model_totals[model][k] += mt[k]
    for model, t in sorted(
        model_totals.items(),
        key=lambda x: x[1]['input'] + x[1]['output'] + x[1]['cache_read'],
        reverse=True,
    ):
        total = t['input'] + t['output'] + t['cache_read']
        denom4 = t['cache_read'] + t['cache_write'] + t['input']
        hr2 = t['cache_read'] / denom4 * 100 if denom4 > 0 else 0
        print(
            f'  {model:<42}  total={total:>10,}  '
            f'in={t["input"]:>8,}  out={t["output"]:>8,}  '
            f'cache_r={t["cache_read"]:>11,}  hit={hr2:.0f}%'
        )


if __name__ == '__main__':
    main()
