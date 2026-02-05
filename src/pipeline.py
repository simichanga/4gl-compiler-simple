# src/pipeline.py
"""
Compilation Pipeline.

Orchestrates the compilation process from source to output:
1. Lexing: Source → Tokens
2. Parsing: Tokens → AST
3. Semantic Analysis: AST → Typed AST + Symbol Table
4. Code Generation: Typed AST → LLVM IR
5. Output: IR → Object file / Executable

Each stage can be run independently or as part of the full pipeline.
Errors are collected and reported at each stage.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional, List, Dict, Any
from enum import Enum, auto
from pathlib import Path
import time
import sys

# Ensure src directory is in path for imports
_src_dir = Path(__file__).parent
if str(_src_dir) not in sys.path:
    sys.path.insert(0, str(_src_dir))
if str(_src_dir.parent) not in sys.path:
    sys.path.insert(0, str(_src_dir.parent))

from src.lexer.lexer import Lexer
from src.lexer.tokens import Token
from src.parser.parser import Parser
from src.semantic import SemanticAnalyzer, SymbolTable
from src.semantic.analyzer import AnalysisResult
from src.types import TypeRegistry
from codegen.codegen import CodeGenerator
from src.diagnostics import Diagnostic
from src.logging_config import get_logger

if TYPE_CHECKING:
    from src.parser.ast_nodes import Program
    import llvmlite.ir as ir

logger = get_logger(__name__)


class PipelineStage(Enum):
    """Enumeration of pipeline stages."""
    LEX = auto()
    PARSE = auto()
    SEMANTIC = auto()
    CODEGEN = auto()
    EMIT = auto()


@dataclass
class StageResult:
    """Result of a single pipeline stage."""
    stage: PipelineStage
    success: bool
    duration_ms: float = 0.0
    errors: List[Diagnostic] = field(default_factory=list)
    warnings: List[Diagnostic] = field(default_factory=list)
    
    @property
    def has_errors(self) -> bool:
        return len(self.errors) > 0


@dataclass
class PipelineResult:
    """Complete result of the compilation pipeline."""
    # Stage results
    stages: Dict[PipelineStage, StageResult] = field(default_factory=dict)
    
    # Artifacts from each stage
    tokens: Optional[List[Token]] = None
    ast: Optional[Program] = None
    symbols: Optional[SymbolTable] = None
    types: Optional[TypeRegistry] = None
    ir_module: Optional[ir.Module] = None
    ir_text: Optional[str] = None
    
    # Output files
    output_ir_path: Optional[Path] = None
    output_obj_path: Optional[Path] = None
    output_exe_path: Optional[Path] = None
    
    # Overall status
    total_duration_ms: float = 0.0
    
    @property
    def success(self) -> bool:
        """True if all executed stages succeeded."""
        return all(sr.success for sr in self.stages.values())
    
    @property
    def all_errors(self) -> List[Diagnostic]:
        """Collect all errors from all stages."""
        errors = []
        for sr in self.stages.values():
            errors.extend(sr.errors)
        return errors
    
    @property
    def all_warnings(self) -> List[Diagnostic]:
        """Collect all warnings from all stages."""
        warnings = []
        for sr in self.stages.values():
            warnings.extend(sr.warnings)
        return warnings


class CompilationPipeline:
    """
    Main compilation pipeline.
    
    Orchestrates the compilation process, managing state between
    stages and collecting diagnostics.
    
    Usage:
        pipeline = CompilationPipeline()
        result = pipeline.compile(source_code)
        
        if result.success:
            print(result.ir_text)
        else:
            for err in result.all_errors:
                print(err)
    """
    
    def __init__(self, module_name: str = "main"):
        """
        Initialize the pipeline.
        
        Args:
            module_name: Name for the generated module
        """
        self._module_name = module_name
        self._result = PipelineResult()
        
        # Intermediate state
        self._source: Optional[str] = None
        self._tokens: Optional[List[Token]] = None
        self._ast: Optional[Program] = None
        self._analysis: Optional[AnalysisResult] = None
        self._codegen: Optional[CodeGenerator] = None
    
    def compile(
        self,
        source: str,
        stop_after: Optional[PipelineStage] = None,
        emit_ir: bool = True,
        output_path: Optional[Path] = None,
    ) -> PipelineResult:
        """
        Run the full compilation pipeline.
        
        Args:
            source: The 4GL source code
            stop_after: Optional stage to stop at
            emit_ir: Whether to emit IR text
            output_path: Optional path for output files
            
        Returns:
            PipelineResult with all artifacts and diagnostics
        """
        start_time = time.perf_counter()
        self._result = PipelineResult()
        self._source = source
        
        # Stage 1: Lexing
        if not self._run_lex():
            return self._finalize(start_time)
        if stop_after == PipelineStage.LEX:
            return self._finalize(start_time)
        
        # Stage 2: Parsing
        if not self._run_parse():
            return self._finalize(start_time)
        if stop_after == PipelineStage.PARSE:
            return self._finalize(start_time)
        
        # Stage 3: Semantic Analysis
        if not self._run_semantic():
            return self._finalize(start_time)
        if stop_after == PipelineStage.SEMANTIC:
            return self._finalize(start_time)
        
        # Stage 4: Code Generation
        if not self._run_codegen():
            return self._finalize(start_time)
        if stop_after == PipelineStage.CODEGEN:
            return self._finalize(start_time)
        
        # Stage 5: Emit output
        if emit_ir or output_path:
            self._run_emit(output_path)
        
        return self._finalize(start_time)
    
    def _finalize(self, start_time: float) -> PipelineResult:
        """Finalize the result with timing."""
        end_time = time.perf_counter()
        self._result.total_duration_ms = (end_time - start_time) * 1000
        return self._result
    
    def _run_lex(self) -> bool:
        """Run the lexing stage."""
        start = time.perf_counter()
        errors: List[Diagnostic] = []
        warnings: List[Diagnostic] = []
        
        try:
            lexer = Lexer(self._source)
            self._tokens = lexer.tokenize()
            self._result.tokens = self._tokens
            
            success = True
            
        except Exception as e:
            errors.append(Diagnostic(
                severity="ERROR",
                message=f"Lexer error: {e}",
                metadata={"stage": "lex", "exception": str(type(e).__name__)}
            ))
            success = False
        
        duration = (time.perf_counter() - start) * 1000
        self._result.stages[PipelineStage.LEX] = StageResult(
            stage=PipelineStage.LEX,
            success=success,
            duration_ms=duration,
            errors=errors,
            warnings=warnings,
        )
        
        return success
    
    def _run_parse(self) -> bool:
        """Run the parsing stage."""
        start = time.perf_counter()
        errors: List[Diagnostic] = []
        warnings: List[Diagnostic] = []
        
        try:
            parser = Parser(self._tokens)
            self._ast = parser.parse()
            self._result.ast = self._ast
            
            success = True
            
        except SyntaxError as e:
            errors.append(Diagnostic(
                severity="ERROR",
                message=str(e),
                metadata={"stage": "parse", "type": "syntax_error"}
            ))
            success = False
            
        except Exception as e:
            errors.append(Diagnostic(
                severity="ERROR",
                message=f"Parser error: {e}",
                metadata={"stage": "parse", "exception": str(type(e).__name__)}
            ))
            success = False
        
        duration = (time.perf_counter() - start) * 1000
        self._result.stages[PipelineStage.PARSE] = StageResult(
            stage=PipelineStage.PARSE,
            success=success,
            duration_ms=duration,
            errors=errors,
            warnings=warnings,
        )
        
        return success
    
    def _run_semantic(self) -> bool:
        """Run the semantic analysis stage."""
        start = time.perf_counter()
        errors: List[Diagnostic] = []
        warnings: List[Diagnostic] = []
        
        try:
            analyzer = SemanticAnalyzer()
            self._analysis = analyzer.analyze(self._ast)
            
            self._result.symbols = self._analysis.symbols
            self._result.types = self._analysis.types
            
            # Convert semantic errors to diagnostics
            for sem_err in self._analysis.errors:
                errors.append(Diagnostic(
                    severity="ERROR",
                    message=sem_err.message,
                    metadata={
                        "stage": "semantic",
                        "kind": sem_err.kind.name,
                        "symbol": sem_err.symbol_name,
                        "line": sem_err.line,
                        "column": sem_err.column,
                    }
                ))
            
            # Convert warnings
            for warn_msg in self._analysis.warnings:
                warnings.append(Diagnostic(
                    severity="WARNING",
                    message=warn_msg,
                    metadata={"stage": "semantic"}
                ))
            
            # Consider semantic warnings as non-fatal
            success = not self._analysis.has_errors
            
        except Exception as e:
            errors.append(Diagnostic(
                severity="ERROR",
                message=f"Semantic analysis error: {e}",
                metadata={"stage": "semantic", "exception": str(type(e).__name__)}
            ))
            success = False
        
        duration = (time.perf_counter() - start) * 1000
        self._result.stages[PipelineStage.SEMANTIC] = StageResult(
            stage=PipelineStage.SEMANTIC,
            success=success,
            duration_ms=duration,
            errors=errors,
            warnings=warnings,
        )
        
        return success
    
    def _run_codegen(self) -> bool:
        """Run the code generation stage."""
        start = time.perf_counter()
        errors: List[Diagnostic] = []
        warnings: List[Diagnostic] = []
        
        try:
            # Use existing CodeGenerator for now
            # TODO: Refactor to use new LLVMBackend
            self._codegen = CodeGenerator(self._module_name)
            ir_module = self._codegen.generate_code(self._ast)
            
            self._result.ir_module = ir_module
            self._result.ir_text = str(ir_module)
            
            # Collect codegen diagnostics
            for diag in self._codegen.diagnostics:
                if diag.severity == "ERROR":
                    errors.append(diag)
                else:
                    warnings.append(diag)
            
            success = True
            
        except Exception as e:
            errors.append(Diagnostic(
                severity="ERROR",
                message=f"Code generation error: {e}",
                metadata={"stage": "codegen", "exception": str(type(e).__name__)}
            ))
            success = False
        
        duration = (time.perf_counter() - start) * 1000
        self._result.stages[PipelineStage.CODEGEN] = StageResult(
            stage=PipelineStage.CODEGEN,
            success=success,
            duration_ms=duration,
            errors=errors,
            warnings=warnings,
        )
        
        return success
    
    def _run_emit(self, output_path: Optional[Path]) -> bool:
        """Run the emit stage to write output files."""
        start = time.perf_counter()
        errors: List[Diagnostic] = []
        warnings: List[Diagnostic] = []
        
        try:
            if output_path:
                output_path = Path(output_path)
                
                # Write IR file
                ir_path = output_path.with_suffix('.ll')
                ir_path.write_text(self._result.ir_text)
                self._result.output_ir_path = ir_path
                
                logger.info(f"Wrote IR to {ir_path}")
            
            success = True
            
        except Exception as e:
            errors.append(Diagnostic(
                severity="ERROR",
                message=f"Emit error: {e}",
                metadata={"stage": "emit", "exception": str(type(e).__name__)}
            ))
            success = False
        
        duration = (time.perf_counter() - start) * 1000
        self._result.stages[PipelineStage.EMIT] = StageResult(
            stage=PipelineStage.EMIT,
            success=success,
            duration_ms=duration,
            errors=errors,
            warnings=warnings,
        )
        
        return success


def compile_source(
    source: str,
    module_name: str = "main",
    stop_after: Optional[PipelineStage] = None,
) -> PipelineResult:
    """
    Convenience function to compile source code.
    
    Args:
        source: The 4GL source code
        module_name: Name for the module
        stop_after: Optional stage to stop at
        
    Returns:
        PipelineResult with all artifacts
    """
    pipeline = CompilationPipeline(module_name)
    return pipeline.compile(source, stop_after=stop_after)


def compile_file(
    file_path: Path,
    output_path: Optional[Path] = None,
    stop_after: Optional[PipelineStage] = None,
) -> PipelineResult:
    """
    Compile a 4GL source file.
    
    Args:
        file_path: Path to the source file
        output_path: Optional output path
        stop_after: Optional stage to stop at
        
    Returns:
        PipelineResult with all artifacts
    """
    file_path = Path(file_path)
    source = file_path.read_text()
    
    module_name = file_path.stem
    
    if output_path is None:
        output_path = file_path.with_suffix('.ll')
    
    pipeline = CompilationPipeline(module_name)
    return pipeline.compile(
        source,
        stop_after=stop_after,
        output_path=output_path,
    )
