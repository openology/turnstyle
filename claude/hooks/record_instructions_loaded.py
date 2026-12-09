#!/usr/bin/env python3
"""InstructionsLoaded hook: records each instruction file Claude Code loads.

check_rule_files.py compares the record with the files that should load at every
session start (rule_links.always_loaded) and refuses a prompt when one is
missing.  This hook only records; Claude Code ignores its exit code and output.
"""

import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rule_links  # noqa: E402

try:
    data = json.load(sys.stdin)
    session_id = data.get('session_id', '')
    file_path = data.get('file_path', '')
    if session_id and file_path:
        rule_links.record_loaded(session_id, data.get('load_reason', ''), file_path)
except Exception:
    error_log = Path.home() / '.claude' / 'debug' / 'hook-error.log'
    error_log.parent.mkdir(parents=True, exist_ok=True)
    with error_log.open('a') as fh:
        fh.write(f'record_instructions_loaded: {traceback.format_exc()}\n')
sys.exit(0)
