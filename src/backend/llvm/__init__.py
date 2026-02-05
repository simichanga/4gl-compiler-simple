# src/backend/llvm/__init__.py
"""
LLVM Backend Module.

Provides LLVM IR generation using llvmlite:
- LLVMTypeMapper: Maps semantic types to LLVM IR types
- LLVMRuntimeDecls: Declares runtime functions (printf, malloc, etc.)
- LLVMBackend: Coordinates LLVM code generation

This module depends on llvmlite and provides the bridge between
the backend-agnostic semantic types and LLVM-specific IR types.
"""

from src.backend.llvm.type_mapper import LLVMTypeMapper
from src.backend.llvm.runtime import LLVMRuntimeDecls
from src.backend.llvm.backend import LLVMBackend

__all__ = [
    "LLVMTypeMapper",
    "LLVMRuntimeDecls",
    "LLVMBackend",
]
