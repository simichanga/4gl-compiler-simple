# src/semantic/__init__.py
"""
Semantic Analysis Module.

This module provides semantic analysis passes including:
- Symbol table for scope-based name resolution
- Type checking and inference
- Semantic validation (undefined variables, type mismatches, etc.)

The semantic analyzer runs after parsing and before code generation,
building a typed AST with resolved symbols and type information.
"""

from src.semantic.symbols import (
    Symbol,
    VariableSymbol,
    FunctionSymbol,
    ParameterSymbol,
    Scope,
    ScopeKind,
    SymbolTable,
)
from src.semantic.analyzer import SemanticAnalyzer, SemanticError

__all__ = [
    # Symbol classes
    "Symbol",
    "VariableSymbol",
    "FunctionSymbol",
    "ParameterSymbol",
    # Scope management
    "Scope",
    "ScopeKind",
    "SymbolTable",
    # Analyzer
    "SemanticAnalyzer",
    "SemanticError",
]
