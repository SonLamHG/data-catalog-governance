#!/usr/bin/env python3
"""Wrapper that sets AI_TOOL_NAME=claude and calls log_hook.py"""
import os
import sys
import io
from pathlib import Path

# Force UTF-8 for stdin/stdout on Windows
sys.stdin = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8")
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

os.environ["AI_TOOL_NAME"] = "claude"

# Import and run main from log_hook
sys.path.insert(0, str(Path(__file__).parent))
from log_hook import main

main()
