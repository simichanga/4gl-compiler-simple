import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.main import Compiler
from src.parser.ast_nodes import DisplayStatement, PromptStatement


def test_display_at_parsed():
    src = (
        'MAIN\n'
        'DISPLAY "Hello" AT 3,1\n'
        'END MAIN\n'
    )
    compiler = Compiler()
    ast = compiler.syntax_analysis(compiler.lexical_analysis(src))
    # find DisplayStatement
    found = False
    for d in ast.main.body:
        if isinstance(d, DisplayStatement):
            found = True
            assert d.row is not None
            assert d.col is not None
    assert found


def test_prompt_parsed():
    src = (
        'MAIN\n'
        'DEFINE x INTEGER\n'
        'PROMPT "Enter:" FOR x\n'
        'END MAIN\n'
    )
    compiler = Compiler()
    ast = compiler.syntax_analysis(compiler.lexical_analysis(src))
    found = False
    for s in ast.main.body:
        if isinstance(s, PromptStatement):
            found = True
            assert len(s.prompts) == 1
            assert len(s.variables) == 1
    assert found
