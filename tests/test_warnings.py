import sys
import os
import pytest

# Ensure the repository root is on sys.path so `src` imports resolve during tests
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.pipeline import CompilationPipeline, PipelineStage


def compile_stop_semantic(src: str):
    pipeline = CompilationPipeline()
    return pipeline.compile(src, stop_after=PipelineStage.SEMANTIC)


def test_undefined_assignment_emits_warning():
    src = "FUNCTION a()\nLET x = 1\nEND FUNCTION\n"
    res = compile_stop_semantic(src)
    assert res.success
    warns = res.all_warnings
    assert any("Undefined variable 'x'" in w.message for w in warns)


def test_return_local_char_emits_warning():
    src = (
        "FUNCTION f()\n"
        "DEFINE s CHAR(10)\n"
        "LET s = \"hi\"\n"
        "RETURN s\n"
        "END FUNCTION\n"
    )
    res = compile_stop_semantic(src)
    assert res.success
    warns = res.all_warnings
    assert any("Returning local CHAR" in w.message for w in warns)
