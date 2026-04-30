#!/usr/bin/env python3
"""SessionStart hook: creates a UUID-based log file and writes per-session state."""

import json
import sys
from datetime import datetime
from pathlib import Path

data = json.load(sys.stdin)
session_id = data.get('session_id', 'unknown')
cwd = Path(data.get('cwd', '.'))
date = datetime.now().strftime('%Y-%m-%d')

log_dir = cwd / 'docs' / 'user_inputs'
log_dir.mkdir(parents=True, exist_ok=True)

log_path = log_dir / f'{date}_session-{session_id}.md'
if not log_path.exists():
    log_path.write_text(f'# Session {session_id}\n')

sessions_dir = Path.home() / '.claude' / 'sessions'
sessions_dir.mkdir(exist_ok=True)
(sessions_dir / session_id).write_text(str(log_path))
