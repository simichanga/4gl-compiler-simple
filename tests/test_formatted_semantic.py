import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.main import Compiler


def test_display_at_coordinate_validation():
    src = (
        'MAIN\n'
        'DISPLAY "X" AT 0,5\n'
        'END MAIN\n'
    )
    compiler = Compiler()
    res = compiler.compile(src)
    # Expect a semantic error about row >= 1
    assert any('must be >= 1' in e for e in res['errors'])


def test_prompt_undefined_variable_error():
    src = (
        'MAIN\n'
        'PROMPT "Enter:" FOR missing\n'
        'END MAIN\n'
    )
    compiler = Compiler()
    res = compiler.compile(src)
    assert any('Undefined variable' in e for e in res['errors'])
