# src/backend/llvm/type_mapper.py
"""
LLVM Type Mapper.

Maps semantic types (from src.types) to LLVM IR types.
Handles primitive types, arrays, records, and function signatures.
"""

from __future__ import annotations
from typing import TYPE_CHECKING, Dict, Optional, Tuple
from functools import lru_cache

import llvmlite.ir as ir

from src.types import (
    Type,
    TypeKind,
    VoidType,
    IntegerType,
    SmallIntType,
    FloatType,
    CharType,
    DateType,
    StringType,
    ArrayType,
    RecordType,
)

if TYPE_CHECKING:
    from src.types import TypeRegistry


class LLVMTypeMapper:
    """
    Maps semantic types to LLVM IR types.
    
    Caches LLVM type objects for efficiency and maintains
    consistency across the module.
    
    Usage:
        mapper = LLVMTypeMapper()
        llvm_type = mapper.to_llvm(IntegerType())
        # Returns ir.IntType(32)
    """
    
    def __init__(self):
        """Initialize the type mapper with primitive type cache."""
        # Primitive LLVM types (singletons)
        self._void = ir.VoidType()
        self._i8 = ir.IntType(8)
        self._i16 = ir.IntType(16)
        self._i32 = ir.IntType(32)
        self._i64 = ir.IntType(64)
        self._double = ir.DoubleType()
        self._i8_ptr = ir.PointerType(self._i8)
        
        # Cache for complex types (arrays, records)
        self._type_cache: Dict[Type, ir.Type] = {}
        
        # Cache for record struct types by name
        self._struct_cache: Dict[str, ir.LiteralStructType] = {}
    
    @property
    def void(self) -> ir.VoidType:
        return self._void
    
    @property
    def i8(self) -> ir.IntType:
        return self._i8
    
    @property
    def i16(self) -> ir.IntType:
        return self._i16
    
    @property
    def i32(self) -> ir.IntType:
        return self._i32
    
    @property
    def i64(self) -> ir.IntType:
        return self._i64
    
    @property
    def double(self) -> ir.DoubleType:
        return self._double
    
    @property
    def i8_ptr(self) -> ir.PointerType:
        return self._i8_ptr
    
    def to_llvm(self, sem_type: Type) -> ir.Type:
        """
        Convert a semantic type to an LLVM IR type.
        
        Args:
            sem_type: A semantic type from src.types
            
        Returns:
            The corresponding LLVM IR type
            
        Raises:
            ValueError: If the type cannot be mapped
        """
        # Check cache first
        if sem_type in self._type_cache:
            return self._type_cache[sem_type]
        
        llvm_type = self._map_type(sem_type)
        self._type_cache[sem_type] = llvm_type
        return llvm_type
    
    def _map_type(self, sem_type: Type) -> ir.Type:
        """Internal type mapping logic."""
        kind = sem_type.kind
        
        if kind == TypeKind.VOID:
            return self._void
        
        elif kind == TypeKind.INTEGER:
            return self._i32
        
        elif kind == TypeKind.SMALLINT:
            return self._i16
        
        elif kind == TypeKind.FLOAT:
            return self._double
        
        elif kind == TypeKind.CHAR:
            # CHAR(n) maps to [n x i8]
            assert isinstance(sem_type, CharType)
            return ir.ArrayType(self._i8, sem_type.char_length)
        
        elif kind == TypeKind.DATE:
            # DATE stored as 64-bit integer (Unix timestamp or Julian day)
            return self._i64
        
        elif kind == TypeKind.STRING:
            # Dynamic string is a pointer to i8
            return self._i8_ptr
        
        elif kind == TypeKind.ARRAY:
            assert isinstance(sem_type, ArrayType)
            elem_type = self.to_llvm(sem_type.element_type)
            return ir.ArrayType(elem_type, sem_type.length)
        
        elif kind == TypeKind.RECORD:
            assert isinstance(sem_type, RecordType)
            return self._map_record_type(sem_type)
        
        else:
            raise ValueError(f"Cannot map type {sem_type} to LLVM")
    
    def _map_record_type(self, rec_type: RecordType) -> ir.LiteralStructType:
        """
        Map a record type to an LLVM struct type.
        
        Uses literal struct types (unnamed, layout by element order).
        """
        # Check struct cache by name if named
        if rec_type.name and rec_type.name in self._struct_cache:
            return self._struct_cache[rec_type.name]
        
        # Map each field type
        field_types = []
        for field in rec_type.fields:
            llvm_field_type = self.to_llvm(field.field_type)
            field_types.append(llvm_field_type)
        
        # Create literal struct type
        struct_type = ir.LiteralStructType(field_types)
        
        # Cache if named
        if rec_type.name:
            self._struct_cache[rec_type.name] = struct_type
        
        return struct_type
    
    def to_llvm_param(self, sem_type: Type) -> ir.Type:
        """
        Convert a semantic type to LLVM parameter type.
        
        Arrays and records are passed by pointer in function parameters.
        """
        kind = sem_type.kind
        
        if kind == TypeKind.CHAR:
            # CHAR arrays passed as i8*
            return self._i8_ptr
        
        elif kind == TypeKind.ARRAY:
            # Arrays passed as pointer to element type
            assert isinstance(sem_type, ArrayType)
            elem_type = self.to_llvm(sem_type.element_type)
            return ir.PointerType(elem_type)
        
        elif kind == TypeKind.RECORD:
            # Records passed by pointer
            struct_type = self.to_llvm(sem_type)
            return ir.PointerType(struct_type)
        
        # Primitives passed by value
        return self.to_llvm(sem_type)
    
    def to_llvm_return(self, sem_type: Type) -> ir.Type:
        """
        Convert a semantic type to LLVM return type.
        
        CHAR arrays are returned as i8* (heap-allocated copy).
        Records are returned by value for small structs.
        """
        kind = sem_type.kind
        
        if kind == TypeKind.CHAR:
            # CHAR arrays returned as i8* (heap copy)
            return self._i8_ptr
        
        # Default: same as regular type mapping
        return self.to_llvm(sem_type)
    
    def from_type_name(self, type_name: str, size: Optional[int] = None) -> ir.Type:
        """
        Convert a type name string to LLVM type.
        
        This is a convenience method for legacy code compatibility.
        
        Args:
            type_name: Type name (e.g., "INTEGER", "CHAR")
            size: Optional size for CHAR types
            
        Returns:
            LLVM IR type
        """
        upper_name = type_name.upper() if type_name else "INTEGER"
        
        if upper_name in ("INT", "INTEGER"):
            return self._i32
        elif upper_name == "SMALLINT":
            return self._i16
        elif upper_name in ("FLOAT", "REAL", "DOUBLE"):
            return self._double
        elif upper_name == "CHAR":
            if size and size > 1:
                return ir.ArrayType(self._i8, size)
            return self._i8
        elif upper_name == "STRING":
            return self._i8_ptr
        elif upper_name == "DATE":
            return self._i64
        elif upper_name == "VOID":
            return self._void
        else:
            # Default to i32 for unknown types
            return self._i32
    
    def get_zero_initializer(self, llvm_type: ir.Type) -> ir.Constant:
        """
        Get a zero initializer for an LLVM type.
        
        Args:
            llvm_type: The LLVM type to initialize
            
        Returns:
            A zero-valued constant of that type
        """
        if isinstance(llvm_type, ir.VoidType):
            raise ValueError("Cannot create initializer for void type")
        
        elif isinstance(llvm_type, ir.IntType):
            return ir.Constant(llvm_type, 0)
        
        elif isinstance(llvm_type, ir.DoubleType):
            return ir.Constant(llvm_type, 0.0)
        
        elif isinstance(llvm_type, ir.PointerType):
            return ir.Constant(llvm_type, None)
        
        elif isinstance(llvm_type, ir.ArrayType):
            elem_init = self.get_zero_initializer(llvm_type.element)
            return ir.Constant(llvm_type, [elem_init] * llvm_type.count)
        
        elif isinstance(llvm_type, ir.LiteralStructType):
            field_inits = [self.get_zero_initializer(f) for f in llvm_type.elements]
            return ir.Constant(llvm_type, field_inits)
        
        else:
            raise ValueError(f"Cannot create initializer for type {llvm_type}")
