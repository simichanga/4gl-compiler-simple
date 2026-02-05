# src/main.py
"""
Informix 4GL Compiler - Main Entry Point

A scalable and maintainable compiler implementation for Informix 4GL language.
Provides command-line interface, file processing, and compilation pipeline.
"""

import argparse
import sys
import os
import json
import logging
from src.logging_config import configure_logging, get_logger
from pathlib import Path
from typing import Optional, List, Dict, Any, Union
from dataclasses import is_dataclass, asdict


# Add project root to Python path so absolute `src.*` imports work
# When running `python src/main.py`, Python sets sys.path[0] to the
# `src` directory which prevents `import src.*` from resolving. Add
# the parent directory (project root) instead.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
# Ensure the `src` package modules (e.g. `lexer`) and absolute `src.*` imports both work
# when the script is run directly. Insert `src` dir and project root into sys.path.
sys.path.insert(0, _SRC_DIR)
sys.path.insert(0, _PROJECT_ROOT)

from src.lexer.lexer import Lexer
from src.lexer.tokens import Token, TokenType
from src.parser.parser import Parser
from src.parser.ast_nodes import Program, ASTNode
from codegen.codegen import CodeGenerator, CompilationEngine
from src.semantic.analyzer import SemanticAnalyzer

class JSONEncoder(json.JSONEncoder):
    """Custom JSON encoder for AST nodes and tokens."""
    
    def default(self, obj: Any) -> Any:
        # Handle Token objects
        if isinstance(obj, Token):
            return {
                'type': obj.type.name,
                'value': obj.value,
                'line': obj.line,
                'column': obj.column
            }
        # Handle TokenType enum
        elif isinstance(obj, TokenType):
            return obj.name
        # Handle dataclasses (AST nodes)
        elif is_dataclass(obj):
            result = asdict(obj)
            # Remove line/column if they're 0 to reduce noise
            if 'line' in result and result['line'] == 0:
                del result['line']
            if 'column' in result and result['column'] == 0:
                del result['column']
            return result
        # Handle other objects
        return super().default(obj)


class Compiler:
    """Main compiler class that orchestrates the compilation process."""
    
    def __init__(self):
        self.lexer: Optional[Lexer] = None
        self.parser: Optional[Parser] = None
        self.ast: Optional[Program] = None
        # Diagnostics from codegen (populated by compile_to_ir)
        self.last_diagnostics: List[str] = []
        # Structured diagnostics (list of dicts)
        self.last_diagnostics_structured: List[dict] = []
        
    def compile(self, source_code: str) -> Dict[str, Any]:
        """
        Compile 4GL source code through the full pipeline.
        
        Args:
            source_code: The 4GL source code to compile
            
        Returns:
            Dictionary containing compilation results (tokens, AST, errors)
        """
        result = {
            'tokens': [],
            'ast': None,
            'errors': [],
            'diagnostics': [],
            'success': False
        }
        
        try:
            # Phase 1: Lexical Analysis
            result['tokens'] = self.lexical_analysis(source_code)
            
            # Phase 2: Syntax Analysis
            result['ast'] = self.syntax_analysis(result['tokens'])

            # Phase 3: Semantic Analysis
            try:
                analyzer = SemanticAnalyzer()
                analysis = analyzer.analyze(result['ast'])
                # Convert semantic errors to result errors
                for err in analysis.errors or []:
                    result['errors'].append(str(err))

                # If there are semantic errors, compilation fails
                if analysis.has_errors:
                    result['success'] = False
                    return result

                # Treat unknown-type warnings as fatal for top-level defines
                for w in analysis.warnings or []:
                    if isinstance(w, str) and w.startswith("Unknown type"):
                        result['errors'].append(f"Compilation error: {w}")
                        result['success'] = False
                        return result

            except Exception as e:
                result['errors'].append(f"Compilation error: {e}")
                result['success'] = False
                return result

            # Attach any diagnostics from previous runs (likely empty unless compile_to_ir was used)
            result['diagnostics'] = getattr(self, 'last_diagnostics_structured', [])
            
            result['success'] = True
            
        except Exception as e:
            result['errors'].append(f"Compilation error: {str(e)}")
            
        return result
    
    def compile_to_ir(self, source_code: str, standalone: bool = False) -> str:
        """Compile source code to LLVM IR.
        
        Args:
            source_code: The 4GL source code
            standalone: If True, include runtime implementations in IR for standalone testing.
                       If False (default), only declare runtime functions (for linking with C runtime).
        """
        from lexer.lexer import Lexer
        from parser.parser import Parser
        
        # Lexical analysis
        lexer = Lexer(source_code)
        tokens = lexer.tokenize()
        # Capture lexer diagnostics
        try:
            if not hasattr(self, 'last_diagnostics_structured') or self.last_diagnostics_structured is None:
                self.last_diagnostics_structured = []
            self.last_diagnostics_structured.extend(getattr(lexer, 'diagnostics', []))
        except Exception:
            pass
        
        # Syntax analysis  
        parser = Parser(tokens)
        ast = parser.parse()
        # Capture parser diagnostics
        try:
            self.last_diagnostics_structured.extend(getattr(parser, 'diagnostics', []))
        except Exception:
            pass
        
        # Code generation
        codegen = CodeGenerator()
        codegen.include_runtime_impl = standalone  # Only include runtime impl for standalone testing
        module = codegen.generate_code(ast)
        # Collect diagnostics from codegen (non-fatal warnings/errors)
        try:
            codegen_diags = codegen.get_diagnostics() or []
        except Exception:
            codegen_diags = []

        # Merge existing lexer/parser diagnostics (collected earlier) with codegen diagnostics
        if not hasattr(self, 'last_diagnostics_structured') or self.last_diagnostics_structured is None:
            self.last_diagnostics_structured = []
        self.last_diagnostics_structured.extend(codegen_diags)
        # Maintain backwards-compatible simple messages list too
        self.last_diagnostics = [d.get('message') if isinstance(d, dict) else str(d) for d in self.last_diagnostics_structured]
        
        return str(module)
    
    def lexical_analysis(self, source_code: str) -> List[Token]:
        """Perform lexical analysis on source code."""
        self.lexer = Lexer(source_code)
        tokens = self.lexer.tokenize()
        # Collect lexer diagnostics into compiler structured diagnostics
        try:
            self.last_diagnostics_structured.extend(getattr(self.lexer, 'diagnostics', []))
        except Exception:
            pass
        return tokens
    
    def syntax_analysis(self, tokens: List[Token]) -> Program:
        """Perform syntax analysis on tokens to generate AST."""
        self.parser = Parser(tokens)
        self.ast = self.parser.parse()
        # Collect parser diagnostics into compiler structured diagnostics
        try:
            self.last_diagnostics_structured.extend(getattr(self.parser, 'diagnostics', []))
        except Exception:
            pass
        return self.ast
    
    def export_tokens_json(self, tokens: List[Token]) -> str:
        """Export tokens as JSON string."""
        return json.dumps(tokens, cls=JSONEncoder, indent=2)
    
    def export_ast_json(self, ast: Program) -> str:
        """Export AST as JSON string."""
        return json.dumps(ast, cls=JSONEncoder, indent=2)


class FileProcessor:
    """Handles file operations for the compiler."""
    
    @staticmethod
    def read_file(file_path: str) -> str:
        """
        Read source code from file.
        
        Args:
            file_path: Path to the source file
            
        Returns:
            Source code as string
            
        Raises:
            FileNotFoundError: If file doesn't exist
            IOError: If file cannot be read
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Source file not found: {file_path}")
        
        with open(path, 'r', encoding='utf-8') as file:
            return file.read()
    
    @staticmethod
    def write_json(data: str, output_path: str) -> None:
        """
        Write JSON data to file.
        
        Args:
            data: JSON string to write
            output_path: Path to output file
        """
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(path, 'w', encoding='utf-8') as file:
            file.write(data)

    @staticmethod
    def write_output(data: str, output_path: str) -> None:
        """
        Write any data to file.
        
        Args:
            data: Data to write
            output_path: Path to output file
        """
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(path, 'w', encoding='utf-8') as file:
            file.write(data)
    
    @staticmethod
    def ensure_output_directory(source_file: str, output_dir: str = "output") -> Path:
        """
        Ensure output directory exists and return base path.
        
        Args:
            source_file: Source file path
            output_dir: Output directory name
            
        Returns:
            Path to output directory
        """
        source_path = Path(source_file)
        output_path = Path(output_dir) / source_path.stem
        output_path.mkdir(parents=True, exist_ok=True)
        return output_path


class CommandLineInterface:
    """Handles command-line argument parsing and user interaction."""
    
    def __init__(self):
        self.parser = argparse.ArgumentParser(
            description='Informix 4GL Compiler',
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="""
Examples:
  python main.py program.4gl                    # Basic compilation
  python main.py program.4gl --dump-tokens      # Dump tokens to JSON
  python main.py program.4gl --dump-ast         # Dump AST to JSON
  python main.py program.4gl --dump-all         # Dump both tokens and AST
  python main.py program.4gl --compile          # Compile to LLVM IR
  python main.py program.4gl --run              # Compile and run immediately
  python main.py program.4gl --run --timeout 60 # Run with 60s timeout
  python main.py program.4gl --output-dir build # Specify output directory
  python main.py program.4gl --verbose          # Detailed output
            """
        )
        self.setup_arguments()
    
    def setup_arguments(self) -> None:
        """Setup command line arguments."""
        self.parser.add_argument(
            'source_file',
            help='Path to the 4GL source file'
        )
        
        self.parser.add_argument(
            '--dump-tokens',
            action='store_true',
            help='Dump tokens to JSON file'
        )
        
        self.parser.add_argument(
            '--dump-ast',
            action='store_true',
            help='Dump AST to JSON file for visualization'
        )
        
        self.parser.add_argument(
            '--dump-all',
            action='store_true',
            help='Dump both tokens and AST to JSON files'
        )
        
        self.parser.add_argument(
            '--compile', '-c',
            action='store_true',
            help='Compile to LLVM IR or object code'
        )

        self.parser.add_argument(
            '--target',
            choices=['ir', 'object', 'executable'],
            default='ir',
            help='Compilation target (default: ir)'
        )

        self.parser.add_argument(
            '--output-file', '-o',
            type=str,
            help='Output file for compiled code'
        )
        
        self.parser.add_argument(
            '--output-dir', '-d',
            type=str,
            default='output',
            help='Output directory for dump files (default: output)'
        )
        
        self.parser.add_argument(
            '--standalone',
            action='store_true',
            help='Generate standalone IR with runtime implementations (for testing without C runtime)'
        )
        
        self.parser.add_argument(
            '--semantic-only',
            action='store_true',
            help='Stop after semantic analysis and report type information'
        )
        
        self.parser.add_argument(
            '--use-pipeline',
            action='store_true',
            help='Use the new compilation pipeline (experimental)'
        )
        
        self.parser.add_argument(
            '--verbose', '-v',
            action='store_true',
            help='Enable verbose output'
        )
        self.parser.add_argument(
            '--fail-on-warning',
            action='store_true',
            help='Treat warnings as fatal and exit non-zero'
        )

        self.parser.add_argument(
            '--fail-on-error',
            action='store_true',
            help='Treat errors as fatal and exit non-zero'
        )
        self.parser.add_argument(
            '--min-severity',
            choices=['INFO', 'WARNING', 'ERROR'],
            default='WARNING',
            help='Minimum diagnostic severity to report/consider for failure (default: WARNING)'
        )
        
        self.parser.add_argument(
            '--version',
            action='store_true',
            help='Show compiler version'
        )
        
        self.parser.add_argument(
            '--run', '-r',
            action='store_true',
            help='Compile and run the program immediately'
        )
        
        self.parser.add_argument(
            '--timeout',
            type=float,
            default=30.0,
            help='Timeout in seconds for program execution (default: 30)'
        )
    
    def parse_args(self) -> argparse.Namespace:
        """Parse command line arguments."""
        return self.parser.parse_args()
    
    def print_version(self) -> None:
        """Print compiler version information."""
        print("Informix 4GL Compiler v1.0.0")
        print("A scalable and maintainable compiler implementation")
    
    def print_help(self) -> None:
        """Print help information."""
        self.parser.print_help()


def _run_new_pipeline(
    source_code: str,
    args,
    output_base,
    file_processor,
    logger,
    semantic_only: bool = False,
    compile_code: bool = False,
    dump_tokens: bool = False,
    dump_ast: bool = False
) -> int:
    """
    Run compilation using the new pipeline architecture.
    
    This function uses src/pipeline.py which orchestrates:
    lex -> parse -> semantic -> codegen -> emit stages.
    """
    from src.pipeline import CompilationPipeline, PipelineStage, compile_source
    
    if args.verbose:
        print("Using new compilation pipeline...")
    
    # Determine which stage to stop at
    if semantic_only:
        stop_after = PipelineStage.SEMANTIC
    elif compile_code:
        stop_after = PipelineStage.CODEGEN
    else:
        # Just running for tokens/AST
        stop_after = PipelineStage.PARSE
    
    # Run the pipeline
    result = compile_source(source_code, stop_after=stop_after)
    
    # Report stage timings in verbose mode
    if args.verbose:
        print("\nPipeline Stage Timings:")
        for stage, stage_result in result.stages.items():
            # Use ASCII-safe status indicators for Windows compatibility
            status = "[OK]" if stage_result.success else "[FAIL]"
            print(f"  {status} {stage.name}: {stage_result.duration_ms:.2f}ms")
        print(f"  Total: {result.total_duration_ms:.2f}ms\n")
    
    # Collect and report errors/warnings
    all_errors = result.all_errors
    if all_errors:
        sev_map = {'INFO': 1, 'WARNING': 2, 'ERROR': 3}
        min_sev = getattr(args, 'min_severity', 'WARNING') or 'WARNING'
        min_val = sev_map.get(min_sev.upper(), 2)
        
        for diag in all_errors:
            sev = diag.severity.upper()
            if sev_map.get(sev, 2) >= min_val:
                if sev == 'ERROR':
                    logger.error(diag.message)
                else:
                    logger.warning(diag.message)
        
        # Fail-fast based on CLI flags
        has_error = any(d.severity.upper() == 'ERROR' for d in all_errors)
        has_warning = any(d.severity.upper() == 'WARNING' for d in all_errors)
        
        if getattr(args, 'fail_on_error', False) and has_error:
            logger.error('Failing due to errors (--fail-on-error set)')
            return 2
        if getattr(args, 'fail_on_warning', False) and has_warning:
            logger.error('Failing due to warnings (--fail-on-warning set)')
            return 3
    
    # Handle dump-tokens
    if dump_tokens and result.tokens:
        tokens_json = json.dumps(
            [{'type': t.type.name, 'value': t.value, 'line': t.line, 'column': t.column} 
             for t in result.tokens],
            indent=2
        )
        tokens_file = output_base / "tokens.json"
        file_processor.write_json(tokens_json, str(tokens_file))
        if args.verbose:
            print(f"Tokens dumped to: {tokens_file}")
    
    # Handle dump-ast
    if dump_ast and result.ast:
        from dataclasses import asdict
        ast_json = json.dumps(asdict(result.ast), indent=2, default=str)
        ast_file = output_base / "ast.json"
        file_processor.write_json(ast_json, str(ast_file))
        if args.verbose:
            print(f"AST dumped to: {ast_file}")
    
    # Handle semantic-only output
    if semantic_only:
        print("\n" + "="*50)
        print("SEMANTIC ANALYSIS RESULTS")
        print("="*50)
        
        if result.symbols:
            print("\nSymbol Table (Global Scope):")
            # Access global scope through the proper API
            try:
                from src.semantic.symbols import Scope
                global_scope = result.symbols.global_scope
                if hasattr(global_scope, '_symbols'):
                    for name, symbol in global_scope._symbols.items():
                        type_str = str(getattr(symbol, 'declared_type', None) or 'unknown')
                        kind_str = symbol.symbol_kind if hasattr(symbol, 'symbol_kind') else 'unknown'
                        print(f"  {name}: {type_str} ({kind_str})")
                else:
                    print("  (No symbols)")
            except Exception as e:
                # Fallback for different symbol table structure
                print(f"  (Unable to display symbols: {e})")
        
        if result.types:
            print("\nType Registry:")
            try:
                # Show built-in types
                print("  Built-in: INTEGER, SMALLINT, FLOAT, DATE, STRING, VOID")
                # Show user-defined types if any
                if hasattr(result.types, '_named_types') and result.types._named_types:
                    print("  User-defined:")
                    for type_name in result.types._named_types:
                        print(f"    {type_name}")
            except (AttributeError, TypeError):
                print("  (Unable to display types)")
        
        if result.success:
            print("\n[PASS] Semantic analysis passed")
        else:
            print("\n[FAIL] Semantic analysis failed")
            return 1
        
        return 0
    
    # Handle compile output
    if compile_code and result.ir_text:
        output_file = args.output_file or str(output_base / "output.ll")
        file_processor.write_output(result.ir_text, output_file)
        # Remember IR file path for potential fallbacks
        ir_file_path = output_file
        if args.verbose:
            print(f"LLVM IR written to: {output_file}")

        # If target is executable, try to compile to native and optionally run
        if getattr(args, 'target', 'ir') == 'executable':
            output_file = args.output_file or str(output_base / "output")

            # Import runner utilities lazily to avoid top-level dependency
            from src.runner import NativeCompiler, ProgramExecutor, CompilerError, ExecutionError
            from src.runner.compiler import OptimizationLevel
            from src.runner.executor import OutputMode

            native_compiler = NativeCompiler()

            if not NativeCompiler.is_available():
                print("Error: No C compiler (clang/gcc) found on your system.")
                print("  Windows: Install LLVM/Clang or MinGW-w64")
                print("  Linux: sudo apt install clang")
                print("  macOS: xcode-select --install")
                return 1

            try:
                if args.verbose:
                    print("Compiling to native executable...")

                comp_result = native_compiler.compile(
                    ir_code=result.ir_text,
                    output_path=output_file,
                    optimization=OptimizationLevel.DEBUG,
                    keep_intermediates=args.verbose,
                )

                if args.verbose:
                    print(f"Executable: {comp_result.executable_path}")
                    if getattr(comp_result, 'warnings', None):
                        print("Compiler warnings:")
                        for warn in comp_result.warnings:
                            print(f"  {warn}")

                # If --run was specified, execute the program
                if getattr(args, 'run', False):
                    print("")
                    print("=" * 50)
                    print("PROGRAM OUTPUT")
                    print("=" * 50)

                    executor = ProgramExecutor(
                        default_timeout=getattr(args, 'timeout', None),
                        default_output_mode=OutputMode.STREAM,
                    )

                    exec_result = executor.run(comp_result.executable_path)

                    print("")
                    print("=" * 50)
                    print(f"Exit code: {exec_result.returncode}")
                    if exec_result.timed_out:
                        print(f"(Timed out after {getattr(args, 'timeout', None)}s)")
                    print(f"Duration: {exec_result.duration_seconds:.3f}s")
                    print("=" * 50)

                    return exec_result.returncode
                else:
                    print(f"Executable built: {comp_result.executable_path}")

            except CompilerError as e:
                print(f"Compilation failed: {e}")
                if e.stderr:
                    print(f"Details: {e.stderr}")
                    # Try to fallback to `lli` (LLVM interpreter) if available
                    import shutil, subprocess
                    lli = shutil.which('lli')
                    if lli:
                        print("Falling back to `lli` to run the generated IR (no native executable built)")
                        try:
                            # Stream output directly
                            rc = subprocess.call([lli, ir_file_path])
                            return rc
                        except Exception as ex:
                            print(f"Failed to run with lli: {ex}")
                            return 1

                    return 1
            except ExecutionError as e:
                print(f"Execution failed: {e}")
                return e.returncode
    
    # Print summary
    if args.verbose:
        print("\n" + "="*50)
        print("COMPILATION SUMMARY")
        print("="*50)
        print(f"Success: {result.success}")
        if result.tokens:
            print(f"Tokens: {len(result.tokens)}")
        print(f"AST: {'generated' if result.ast else 'not generated'}")
        print(f"Symbols: {'populated' if result.symbols else 'not populated'}")
        print(f"IR: {'generated' if result.ir_text else 'not generated'}")
    
    return 0 if result.success else 1


def main():
    """Main entry point for the compiler."""
    cli = CommandLineInterface()
    args = cli.parse_args()

    # Configure structured logging
    configure_logging(getattr(args, 'verbose', False))
    logger = get_logger(__name__)
    # Respect --min-severity by adjusting root logger level so module-level logger calls obey it
    try:
        import logging as _logging
        min_sev = getattr(args, 'min_severity', None)
        if min_sev:
            level_map = {'INFO': _logging.INFO, 'WARNING': _logging.WARNING, 'ERROR': _logging.ERROR}
            _level = level_map.get(min_sev.upper(), _logging.WARNING)
            _logging.getLogger().setLevel(_level)
    except Exception:
        pass
    
    # Handle version flag
    if args.version:
        cli.print_version()
        return 0
    
    # Determine what to do
    dump_tokens = args.dump_tokens or args.dump_all
    dump_ast = args.dump_ast or args.dump_all
    compile_code = args.compile
    semantic_only = getattr(args, 'semantic_only', False)
    use_pipeline = getattr(args, 'use_pipeline', False)
    run_program = getattr(args, 'run', False)
    
    # --run implies --compile with target=executable
    if run_program:
        compile_code = True
        args.target = 'executable'
    
    if not (dump_tokens or dump_ast or compile_code or semantic_only or run_program):
        print("No action specified. Use --dump-tokens, --dump-ast, --dump-all, --compile, or --semantic-only")
        cli.print_help()
        return 1
    
    try:
        # Initialize compiler and file processor
        compiler = Compiler()
        file_processor = FileProcessor()
        
        # Read source file
        if args.verbose:
            print(f"Reading source file: {args.source_file}")
        
        source_code = file_processor.read_file(args.source_file)
        
        if args.verbose:
            print(f"Source code length: {len(source_code)} characters")
            print(f"Source code lines: {source_code.count(chr(10)) + 1}")
        
        # Ensure output directory exists
        output_base = file_processor.ensure_output_directory(
            args.source_file, 
            args.output_dir
        )
        
        if args.verbose:
            print(f"Output directory: {output_base}")
        
        # Use new pipeline if requested
        if use_pipeline or semantic_only:
            return _run_new_pipeline(
                source_code, args, output_base, file_processor, logger,
                semantic_only=semantic_only, compile_code=compile_code,
                dump_tokens=dump_tokens, dump_ast=dump_ast
            )
        
        # Run compilation pipeline if we need tokens, AST, or both
        result = None
        if dump_tokens or dump_ast:
            if args.verbose:
                print("Starting compilation pipeline...")
            
            result = compiler.compile(source_code)
            
            # Dump tokens to JSON if requested
            if dump_tokens and result['tokens']:
                tokens_json = compiler.export_tokens_json(result['tokens'])
                tokens_file = output_base / "tokens.json"
                file_processor.write_json(tokens_json, str(tokens_file))
                
                if args.verbose:
                    print(f"Tokens dumped to: {tokens_file}")
                    print(f"Number of tokens: {len(result['tokens'])}")
            
            # Dump AST to JSON if requested
            if dump_ast and result['ast']:
                ast_json = compiler.export_ast_json(result['ast'])
                ast_file = output_base / "ast.json"
                file_processor.write_json(ast_json, str(ast_file))
                
                if args.verbose:
                    print(f"AST dumped to: {ast_file}")
                    print("AST is ready for visualization with JSONCrack or similar tools")
        
        # Handle code generation if requested
        if compile_code:
            if args.verbose:
                print("Generating LLVM IR...")
            
            # Use standalone mode if explicitly requested, otherwise generate linkable IR
            standalone = getattr(args, 'standalone', False)
            ir_code = compiler.compile_to_ir(source_code, standalone=standalone)
            # Surface structured diagnostics if any
            diagnostics_struct = getattr(compiler, 'last_diagnostics_structured', []) or []
            if diagnostics_struct:
                # Apply minimum severity filter
                sev_map = {'INFO': 1, 'WARNING': 2, 'ERROR': 3}
                min_sev = getattr(args, 'min_severity', 'WARNING') or 'WARNING'
                min_val = sev_map.get(min_sev.upper(), 2)
                filtered = [d for d in diagnostics_struct if sev_map.get(d.get('severity', 'WARNING').upper(), 2) >= min_val]

                if filtered:
                    logger.warning("Code generation produced diagnostics", extra={"count": len(filtered)})
                    for d in filtered:
                        sev = d.get('severity', 'WARNING')
                        msg = d.get('message', '')
                        logger_method = logger.error if sev.upper() == 'ERROR' else logger.warning
                        logger_method(msg, extra={"diagnostic": d})

                    # Fail-fast behavior based on CLI flags applied to filtered diagnostics
                    has_error = any(d.get('severity', '').upper() == 'ERROR' for d in filtered)
                    has_warning = any(d.get('severity', '').upper() == 'WARNING' for d in filtered)
                    if getattr(args, 'fail_on_error', False) and has_error:
                        logger.error('Failing due to diagnostics (errors present and --fail-on-error set)')
                        return 2
                    if getattr(args, 'fail_on_warning', False) and has_warning:
                        logger.error('Failing due to diagnostics (warnings present and --fail-on-warning set)')
                        return 3
            
            # Create compiler engine
            engine = CompilationEngine()
            
            if args.target == 'ir':
                output_file = args.output_file or str(output_base / "output.ll")
                file_processor.write_output(ir_code, output_file)
                if args.verbose:
                    print(f"LLVM IR written to: {output_file}")
            
            elif args.target == 'object':
                # For object files, we might need a different approach
                print("Object file generation not yet implemented with GCC fallback")
                # Fallback to IR
                output_file = args.output_file or str(output_base / "output.ll")
                file_processor.write_output(ir_code, output_file)
                print(f"LLVM IR written to: {output_file}")
            
            elif args.target == 'executable':
                output_file = args.output_file or str(output_base / "output")
                
                # Use the new runner module for clean compilation and execution
                from src.runner import NativeCompiler, ProgramExecutor, CompilerError, ExecutionError
                from src.runner.compiler import OptimizationLevel
                from src.runner.executor import OutputMode
                
                native_compiler = NativeCompiler()
                
                if not NativeCompiler.is_available():
                    print("Error: No C compiler (clang/gcc) found on your system.")
                    print("  Windows: Install LLVM/Clang or MinGW-w64")
                    print("  Linux: sudo apt install clang")
                    print("  macOS: xcode-select --install")
                    return 1
                
                try:
                    if args.verbose:
                        print("Compiling to native executable...")
                    
                    comp_result = native_compiler.compile(
                        ir_code=ir_code,
                        output_path=output_file,
                        optimization=OptimizationLevel.DEBUG,
                        keep_intermediates=args.verbose,
                    )
                    
                    if args.verbose:
                        print(f"Executable: {comp_result.executable_path}")
                        if comp_result.warnings:
                            print("Compiler warnings:")
                            for warn in comp_result.warnings:
                                print(f"  {warn}")
                    
                    # Run the program if --run was specified
                    if run_program:
                        print("")
                        print("=" * 50)
                        print("PROGRAM OUTPUT")
                        print("=" * 50)
                        
                        executor = ProgramExecutor(
                            default_timeout=args.timeout,
                            default_output_mode=OutputMode.STREAM,
                        )
                        
                        exec_result = executor.run(comp_result.executable_path)
                        
                        print("")
                        print("=" * 50)
                        print(f"Exit code: {exec_result.returncode}")
                        if exec_result.timed_out:
                            print(f"(Timed out after {args.timeout}s)")
                        print(f"Duration: {exec_result.duration_seconds:.3f}s")
                        print("=" * 50)
                        
                        return exec_result.returncode
                    else:
                        print(f"Executable built: {comp_result.executable_path}")
                        
                except CompilerError as e:
                    print(f"Compilation failed: {e}")
                    if e.stderr:
                        print(f"Details: {e.stderr}")
                    return 1
                except ExecutionError as e:
                    print(f"Execution failed: {e}")
                    return e.returncode
        
        # Print compilation summary
        if args.verbose and result:
            print("\n" + "="*50)
            print("COMPILATION SUMMARY")
            print("="*50)
            print(f"Source file: {args.source_file}")
            if result['tokens']:
                print(f"Tokens generated: {len(result['tokens'])}")
            print(f"AST generated: {result['ast'] is not None if result else 'N/A'}")
            print(f"Success: {result['success'] if result else 'N/A'}")
            
            if dump_tokens:
                print(f"Tokens JSON: {output_base / 'tokens.json'}")
            if dump_ast:
                print(f"AST JSON: {output_base / 'ast.json'}")
        
        # Print errors if any
        if result and result['errors']:
            print("\n" + "!"*50)
            print("COMPILATION ERRORS")
            print("!"*50)
            for error in result['errors']:
                print(f"ERROR: {error}")
            return 1
        
        return 0
        
    except FileNotFoundError as e:
        print(f"Error: {e}")
        return 1
    except Exception as e:
        print(f"Unexpected error: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)