import sys
import os
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.pipeline import CompilationPipeline, PipelineStage


def compile_semantic(src: str):
    pipeline = CompilationPipeline()
    return pipeline.compile(src, stop_after=PipelineStage.SEMANTIC)


def test_return_local_record_emits_warning():
    src = (
        "RECORD R\n"
        "  a INTEGER\n"
        "END RECORD\n"
        "FUNCTION f()\n"
        "DEFINE r R\n"
        "LET r.a = 1\n"
        "RETURN r\n"
        "END FUNCTION\n"
    )
    res = compile_semantic(src)
    assert res.success
    warns = res.all_warnings
    assert any("Returning local RECORD" in w.message for w in warns)


def test_return_field_of_local_record_emits_warning():
    src = (
        "RECORD R\n"
        "  a INTEGER\n"
        "END RECORD\n"
        "FUNCTION f()\n"
        "DEFINE r R\n"
        "LET r.a = 2\n"
        "RETURN r.a\n"
        "END FUNCTION\n"
    )
    res = compile_semantic(src)
    assert res.success
    warns = res.all_warnings
    assert any("Returning field" in w.message for w in warns)


def test_return_local_array_of_records_emits_warning():
    src = (
        "RECORD R\n"
        "  a INTEGER\n"
        "END RECORD\n"
        "FUNCTION f()\n"
        "DEFINE arr ARRAY[2] OF R\n"
        "LET arr[1].a = 3\n"
        "RETURN arr[1]\n"
        "END FUNCTION\n"
    )
    res = compile_semantic(src)
    assert res.success
    warns = res.all_warnings
    assert any("Returning local RECORD" in w.message or "Returning element of local" in w.message for w in warns)
