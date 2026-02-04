# src/runner/__init__.py
"""
Runner module for 4GL compiled programs.

Provides a clean, cross-platform way to compile and execute 4GL programs:

- NativeCompiler: Compiles LLVM IR to native executables
- ProgramExecutor: Runs compiled programs with proper I/O handling  
- CompilationResult: Typed result from compilation
- ExecutionResult: Typed result from execution

Usage:
    from src.runner import NativeCompiler, ProgramExecutor
    
    # Compile IR to executable
    compiler = NativeCompiler()
    result = compiler.compile(ir_code, output_path="output/myprogram")
    
    # Run the executable
    executor = ProgramExecutor()
    exec_result = executor.run(result.executable_path)
    print(exec_result.stdout)
"""

from .compiler import NativeCompiler, CompilationResult, CompilerError
from .executor import ProgramExecutor, ExecutionResult, ExecutionError

__all__ = [
    'NativeCompiler',
    'CompilationResult', 
    'CompilerError',
    'ProgramExecutor',
    'ExecutionResult',
    'ExecutionError',
]
