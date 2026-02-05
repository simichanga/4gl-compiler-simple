# src/backend/__init__.py
"""
Backend Module.

This module contains target-specific code generation backends.
Currently supports:
- LLVM: Full LLVM IR generation via llvmlite

The backend layer receives typed AST from the semantic analyzer
and produces target-specific code (LLVM IR, assembly, etc.).
"""

from src.backend.llvm import LLVMBackend, LLVMTypeMapper, LLVMRuntimeDecls

__all__ = [
    "LLVMBackend",
    "LLVMTypeMapper", 
    "LLVMRuntimeDecls",
]
