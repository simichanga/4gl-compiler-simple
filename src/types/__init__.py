# src/types/__init__.py
"""
Type System Module for 4GL Compiler

This module provides a unified type representation for the compiler,
independent of any backend (LLVM, etc.). It defines:

- Base Type class and type hierarchy (primitives, arrays, records)
- Type equality, compatibility, and coercion rules
- Memory layout computation (size, alignment, field offsets)
- Type registry for named types (records, aliases)

Design principles:
1. Backend-agnostic: types are abstract; backends map them to target representations
2. Immutable: type objects are immutable after construction
3. Hashable: types can be used as dict keys and set members
4. Serializable: types can be converted to/from JSON for debugging/tooling
"""

from src.types.base import Type, TypeKind
from src.types.primitives import (
    VoidType,
    IntegerType,
    SmallIntType,
    FloatType,
    CharType,
    DateType,
    StringType,
)
from src.types.compound import ArrayType, RecordType, RecordField
from src.types.registry import TypeRegistry
from src.types.layout import LayoutInfo, compute_layout

__all__ = [
    # Base
    "Type",
    "TypeKind",
    # Primitives
    "VoidType",
    "IntegerType",
    "SmallIntType",
    "FloatType",
    "CharType",
    "DateType",
    "StringType",
    # Compound
    "ArrayType",
    "RecordType",
    "RecordField",
    # Registry
    "TypeRegistry",
    # Layout
    "LayoutInfo",
    "compute_layout",
]
