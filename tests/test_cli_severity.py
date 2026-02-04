import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src import main as mainmod


def run_main_with_args(args):
    old_argv = sys.argv[:]
    try:
        sys.argv = ['main.py'] + args
        return mainmod.main()
    finally:
        sys.argv = old_argv


def test_no_fail_on_warning(tmp_path):
    src = tmp_path / "warn.4gl"
    src.write_text("FUNCTION a()\nLET x = 1\nEND FUNCTION\n", encoding='utf-8')
    rc = run_main_with_args([str(src), '--compile', '--standalone'])
    assert rc == 0


def test_fail_on_warning(tmp_path):
    src = tmp_path / "warn.4gl"
    src.write_text("FUNCTION a()\nLET x = 1\nEND FUNCTION\n", encoding='utf-8')
    rc = run_main_with_args([str(src), '--compile', '--standalone', '--fail-on-warning'])
    assert rc == 3


def test_fail_on_error(tmp_path):
    src = tmp_path / "err.4gl"
    # unterminated block comment triggers lexer ERROR diagnostic
    src.write_text("{\n", encoding='utf-8')
    rc = run_main_with_args([str(src), '--compile', '--standalone', '--fail-on-error'])
    assert rc == 2
