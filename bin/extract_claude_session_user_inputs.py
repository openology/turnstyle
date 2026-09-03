#!/usr/bin/env python3
import argparse
import json
import os
import re
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path


def get_git_root() -> Path:
    """Return the root directory of the current Git repository."""
    result = subprocess.run(
        ['git', 'rev-parse', '--show-toplevel'],
        capture_output=True,
        text=True,
        check=True,
    )
    return Path(result.stdout.strip())


def sanitize_filename(text: str) -> str:
    """Replace illegal filename characters with @: < > : " / \\ | ? *"""
    return re.sub(r'[<>:"/\\|?*]', '@', text)


def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description='Extract user inputs from Claude session JSONL files.'
    )
    parser.add_argument(
        '--session-dir',
        default=None,
        help='Path to Claude project sessions directory. '
        'Default: /home/user0/.claude/projects/<git-root-as-slug>',
    )
    parser.add_argument(
        '--output-dir',
        default=None,
        help='Directory to write output .md files. '
        'Default: <git-root>/docs/user_inputs/',
    )
    parser.add_argument(
        '--force',
        action='store_true',
        help='Overwrite existing files without prompting.',
    )
    return parser.parse_args()


def main():
    args = parse_args()

    git_root = get_git_root()
    if args.session_dir:
        session_dir = Path(args.session_dir)
    else:
        slug = str(git_root).replace('/', '-')
        session_dir = Path.home() / '.claude' / 'projects' / slug

    if args.output_dir:
        output_dir = Path(args.output_dir)
    else:
        output_dir = git_root / 'docs' / 'user_inputs'

    output_dir.mkdir(parents=True, exist_ok=True)

    # Process each JSONL file
    for jsonl_file in sorted(session_dir.glob('*.jsonl')):
        # Get file creation date
        stat_info = os.stat(jsonl_file)
        file_ctime = datetime.fromtimestamp(stat_info.st_ctime).strftime('%Y-%m-%d')

        session_data = defaultdict(
            lambda: {'messages': [], 'slug': '', 'custom_title': ''}
        )

        with open(jsonl_file) as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue

                session_id = entry.get('sessionId', '')

                if entry.get('type') == 'custom-title' and session_id:
                    custom_title = entry.get('customTitle', '')
                    if custom_title:
                        session_data[session_id]['custom_title'] = custom_title

                elif entry.get('type') == 'user' and entry.get('message', {}).get(
                    'content'
                ):
                    content = entry['message']['content']
                    slug = entry.get('slug', '')

                    if session_id and content:
                        session_data[session_id]['messages'].append(content)
                        if not session_data[session_id]['slug']:
                            session_data[session_id]['slug'] = slug

        # Create output files
        for session_id, data in session_data.items():
            if data['messages']:
                # Use custom_title if available, otherwise fall back to slug, then session_id
                title = data['custom_title'] or data['slug'] or session_id[:8]

                # Convert title to name_slug format and sanitize illegal filename characters
                name_slug = re.sub(r'\s+', '-', title.strip())
                name_slug = sanitize_filename(name_slug)

                # Create filename
                filename = f'{file_ctime}__{name_slug}__{session_id}.md'
                filepath = output_dir / filename
                lines = [f'# {title}\n']

                for i, message in enumerate(data['messages'], 1):
                    lines.append(f'\n## Input {i} ({title})\n')
                    lines.append(str(message))
                    lines.append('\n')

                # Write file (with overwrite prompt if needed)
                if filepath.exists():
                    if args.force:
                        pass  # overwrite silently
                    else:
                        answer = (
                            input(f'File exists: {filename}. Overwrite? [y/N] ')
                            .strip()
                            .lower()
                        )
                        if answer.lower() != 'y':
                            print(f'Skipped: {filename}')
                            continue
                filepath.write_text(''.join(lines))
                print(f'Created: {filename}')

    print('\nDone!')


if __name__ == '__main__':
    main()
