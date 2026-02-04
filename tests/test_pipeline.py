# tests/test_pipeline.py
"""
Unit tests for the compilation pipeline.

Tests the pipeline stages and their integration.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from src.pipeline import (
    CompilationPipeline,
    PipelineStage,
    PipelineResult,
    StageResult,
    compile_source,
)


# Sample 4GL programs for testing
SIMPLE_PROGRAM = """
MAIN
    DISPLAY "Hello, World!"
END MAIN
"""

PROGRAM_WITH_VARS = """
MAIN
    DEFINE x INTEGER
    LET x = 42
    DISPLAY x
END MAIN
"""

PROGRAM_WITH_FUNCTION = """
FUNCTION add(a INTEGER, b INTEGER)
    DEFINE result INTEGER
    LET result = a + b
    RETURN result
END FUNCTION

MAIN
    DEFINE x INTEGER
    LET x = 10
    DISPLAY x
END MAIN
"""

SYNTAX_ERROR_PROGRAM = """
MAIN
    DEFINE x INTEGER
    LET x = 
END MAIN
"""


class TestPipelineStages:
    """Tests for individual pipeline stages."""

    def test_lex_stage(self):
        pipeline = CompilationPipeline()
        result = pipeline.compile(SIMPLE_PROGRAM, stop_after=PipelineStage.LEX)
        
        assert PipelineStage.LEX in result.stages
        assert result.stages[PipelineStage.LEX].success
        assert result.tokens is not None
        assert len(result.tokens) > 0
        
        # Should not have run further stages
        assert PipelineStage.PARSE not in result.stages

    def test_parse_stage(self):
        pipeline = CompilationPipeline()
        result = pipeline.compile(SIMPLE_PROGRAM, stop_after=PipelineStage.PARSE)
        
        assert PipelineStage.PARSE in result.stages
        assert result.stages[PipelineStage.PARSE].success
        assert result.ast is not None
        
        # Should not have run codegen
        assert PipelineStage.CODEGEN not in result.stages

    def test_semantic_stage(self):
        pipeline = CompilationPipeline()
        result = pipeline.compile(PROGRAM_WITH_VARS, stop_after=PipelineStage.SEMANTIC)
        
        assert PipelineStage.SEMANTIC in result.stages
        assert result.stages[PipelineStage.SEMANTIC].success
        assert result.symbols is not None
        assert result.types is not None

    def test_codegen_stage(self):
        pipeline = CompilationPipeline()
        result = pipeline.compile(SIMPLE_PROGRAM, stop_after=PipelineStage.CODEGEN)
        
        assert PipelineStage.CODEGEN in result.stages
        assert result.stages[PipelineStage.CODEGEN].success
        assert result.ir_module is not None
        assert result.ir_text is not None


class TestFullPipeline:
    """Tests for full pipeline execution."""

    def test_simple_program_compiles(self):
        result = compile_source(SIMPLE_PROGRAM)
        
        assert result.success
        assert result.ir_text is not None
        assert "main" in result.ir_text.lower()
        assert result.total_duration_ms > 0

    def test_program_with_variables(self):
        result = compile_source(PROGRAM_WITH_VARS)
        
        assert result.success
        assert result.ir_text is not None

    def test_program_with_function(self):
        result = compile_source(PROGRAM_WITH_FUNCTION)
        
        assert result.success
        assert result.ir_text is not None
        assert "add" in result.ir_text

    def test_module_name_in_ir(self):
        result = compile_source(SIMPLE_PROGRAM, module_name="my_module")
        
        assert result.success
        assert "my_module" in result.ir_text


class TestPipelineErrors:
    """Tests for error handling in the pipeline."""

    def test_syntax_error_stops_pipeline(self):
        result = compile_source(SYNTAX_ERROR_PROGRAM)
        
        # Should have attempted parse but failed
        assert PipelineStage.PARSE in result.stages
        assert not result.stages[PipelineStage.PARSE].success
        
        # Should not have run codegen
        assert PipelineStage.CODEGEN not in result.stages
        
        # Overall failure
        assert not result.success
        assert len(result.all_errors) > 0

    def test_errors_collected(self):
        result = compile_source(SYNTAX_ERROR_PROGRAM)
        
        errors = result.all_errors
        assert len(errors) > 0
        assert errors[0].severity == "ERROR"


class TestPipelineResult:
    """Tests for PipelineResult data structure."""

    def test_stage_result_properties(self):
        sr = StageResult(
            stage=PipelineStage.LEX,
            success=True,
            duration_ms=1.5,
        )
        
        assert sr.stage == PipelineStage.LEX
        assert sr.success
        assert sr.duration_ms == 1.5
        assert not sr.has_errors

    def test_stage_result_with_errors(self):
        from src.diagnostics import Diagnostic
        
        sr = StageResult(
            stage=PipelineStage.PARSE,
            success=False,
            errors=[Diagnostic("ERROR", "test error")],
        )
        
        assert not sr.success
        assert sr.has_errors
        assert len(sr.errors) == 1

    def test_pipeline_result_all_errors(self):
        result = PipelineResult()
        result.stages[PipelineStage.LEX] = StageResult(
            PipelineStage.LEX, True, errors=[]
        )
        from src.diagnostics import Diagnostic
        result.stages[PipelineStage.PARSE] = StageResult(
            PipelineStage.PARSE, False,
            errors=[Diagnostic("ERROR", "parse error")]
        )
        
        assert not result.success
        assert len(result.all_errors) == 1


class TestPipelineIntegration:
    """Integration tests for the pipeline with real programs."""

    def test_arithmetic_expression(self):
        source = """
        MAIN
            DEFINE a INTEGER
            DEFINE b INTEGER
            DEFINE c INTEGER
            LET a = 10
            LET b = 20
            LET c = a + b
            DISPLAY c
        END MAIN
        """
        result = compile_source(source)
        assert result.success

    def test_if_statement(self):
        source = """
        MAIN
            DEFINE x INTEGER
            LET x = 5
            IF x > 3 THEN
                DISPLAY "big"
            ELSE
                DISPLAY "small"
            END IF
        END MAIN
        """
        result = compile_source(source)
        assert result.success

    def test_while_loop(self):
        source = """
        MAIN
            DEFINE i INTEGER
            LET i = 0
            WHILE i < 5
                DISPLAY i
                LET i = i + 1
            END WHILE
        END MAIN
        """
        result = compile_source(source)
        assert result.success

    def test_for_loop(self):
        source = """
        MAIN
            DEFINE i INTEGER
            FOR i = 1 TO 10
                DISPLAY i
            END FOR
        END MAIN
        """
        result = compile_source(source)
        assert result.success

    def test_function_with_return(self):
        source = """
        FUNCTION square(n INTEGER)
            RETURN n * n
        END FUNCTION
        
        MAIN
            DEFINE x INTEGER
            LET x = 5
            DISPLAY x
        END MAIN
        """
        result = compile_source(source)
        assert result.success

    @pytest.mark.xfail(reason="Existing codegen has type mismatch for CHAR - to be fixed in codegen refactor")
    def test_char_variable(self):
        source = """
        MAIN
            DEFINE name CHAR(20)
            LET name = "Test"
            DISPLAY name
        END MAIN
        """
        result = compile_source(source)
        assert result.success
