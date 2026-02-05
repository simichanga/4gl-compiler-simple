# src/backend/llvm/runtime.py
"""
LLVM Runtime Function Declarations.

Declares external runtime functions needed by generated code:
- Standard C library: printf, malloc, free, strcpy, etc.
- 4GL runtime: display_integer, display_float, display_string, newline

The actual implementations are provided by the C runtime library
(src/runtime/runtime.c) which is linked with the generated code.
"""

from __future__ import annotations
from typing import Dict, TYPE_CHECKING
from dataclasses import dataclass

import llvmlite.ir as ir

if TYPE_CHECKING:
    from src.backend.llvm.type_mapper import LLVMTypeMapper


@dataclass
class RuntimeFunction:
    """Descriptor for a runtime function."""
    name: str
    return_type: ir.Type
    param_types: list
    is_variadic: bool = False
    function: ir.Function = None  # Set after declaration


class LLVMRuntimeDecls:
    """
    Manages runtime function declarations for an LLVM module.
    
    Provides access to standard library and 4GL-specific runtime
    functions. Functions are declared lazily on first access.
    
    Usage:
        runtime = LLVMRuntimeDecls(module, type_mapper)
        runtime.declare_all()
        # Access functions
        runtime.printf, runtime.malloc, runtime.display_int, etc.
    """
    
    def __init__(self, module: ir.Module, types: LLVMTypeMapper):
        """
        Initialize runtime declarations.
        
        Args:
            module: The LLVM module to declare functions in
            types: Type mapper for LLVM types
        """
        self._module = module
        self._types = types
        self._functions: Dict[str, ir.Function] = {}
        
        # Standard library functions
        self.printf: ir.Function = None
        self.malloc: ir.Function = None
        self.free: ir.Function = None
        self.strcpy: ir.Function = None
        self.memset: ir.Function = None
        self.memcpy: ir.Function = None
        
        # 4GL runtime functions
        self.display_int: ir.Function = None
        self.display_float: ir.Function = None
        self.display_str: ir.Function = None
        self.newline: ir.Function = None
        
        # Input functions
        self.read_int: ir.Function = None
        self.read_float: ir.Function = None
        self.read_str: ir.Function = None
    
    def declare_all(self) -> None:
        """Declare all runtime functions in the module."""
        self._declare_stdlib()
        self._declare_4gl_runtime()
    
    def _declare_stdlib(self) -> None:
        """Declare standard C library functions."""
        t = self._types
        
        # printf(const char*, ...) -> int
        printf_type = ir.FunctionType(
            t.i32,
            [t.i8_ptr],
            var_arg=True
        )
        self.printf = ir.Function(self._module, printf_type, 'printf')
        self._functions['printf'] = self.printf
        
        # malloc(size_t) -> void*
        malloc_type = ir.FunctionType(t.i8_ptr, [t.i64])
        self.malloc = ir.Function(self._module, malloc_type, 'malloc')
        self._functions['malloc'] = self.malloc
        
        # free(void*) -> void
        free_type = ir.FunctionType(t.void, [t.i8_ptr])
        self.free = ir.Function(self._module, free_type, 'free')
        self._functions['free'] = self.free
        
        # strcpy(char*, const char*) -> char*
        strcpy_type = ir.FunctionType(t.i8_ptr, [t.i8_ptr, t.i8_ptr])
        self.strcpy = ir.Function(self._module, strcpy_type, 'strcpy')
        self._functions['strcpy'] = self.strcpy
        
        # memset(void*, int, size_t) -> void*
        memset_type = ir.FunctionType(t.i8_ptr, [t.i8_ptr, t.i32, t.i64])
        self.memset = ir.Function(self._module, memset_type, 'memset')
        self._functions['memset'] = self.memset
        
        # memcpy(void*, const void*, size_t) -> void*
        memcpy_type = ir.FunctionType(t.i8_ptr, [t.i8_ptr, t.i8_ptr, t.i64])
        self.memcpy = ir.Function(self._module, memcpy_type, 'memcpy')
        self._functions['memcpy'] = self.memcpy
        
        # strcmp(const char*, const char*) -> int
        strcmp_type = ir.FunctionType(t.i32, [t.i8_ptr, t.i8_ptr])
        self.strcmp = ir.Function(self._module, strcmp_type, 'strcmp')
        self._functions['strcmp'] = self.strcmp
    
    def _declare_4gl_runtime(self) -> None:
        """Declare 4GL-specific runtime functions."""
        t = self._types
        
        # display_integer(int) -> void
        display_int_type = ir.FunctionType(t.void, [t.i32])
        self.display_int = ir.Function(
            self._module, display_int_type, 'display_integer'
        )
        self._functions['display_integer'] = self.display_int
        
        # display_float(double) -> void
        display_float_type = ir.FunctionType(t.void, [t.double])
        self.display_float = ir.Function(
            self._module, display_float_type, 'display_float'
        )
        self._functions['display_float'] = self.display_float
        
        # display_string(const char*) -> void
        display_str_type = ir.FunctionType(t.void, [t.i8_ptr])
        self.display_str = ir.Function(
            self._module, display_str_type, 'display_string'
        )
        self._functions['display_string'] = self.display_str

        # Positioned display variants: display_string_at(row,col,str)
        display_str_at_type = ir.FunctionType(t.void, [t.i32, t.i32, t.i8_ptr])
        self.display_str_at = ir.Function(self._module, display_str_at_type, 'display_string_at')
        self._functions['display_string_at'] = self.display_str_at

        # display_integer_at(row,col,int) -> void
        display_int_at_type = ir.FunctionType(t.void, [t.i32, t.i32, t.i32])
        self.display_int_at = ir.Function(self._module, display_int_at_type, 'display_integer_at')
        self._functions['display_integer_at'] = self.display_int_at

        # display_float_at(row,col,double) -> void
        display_float_at_type = ir.FunctionType(t.void, [t.i32, t.i32, t.double])
        self.display_float_at = ir.Function(self._module, display_float_at_type, 'display_float_at')
        self._functions['display_float_at'] = self.display_float_at
        
        # newline() -> void
        newline_type = ir.FunctionType(t.void, [])
        self.newline = ir.Function(self._module, newline_type, 'newline')
        self._functions['newline'] = self.newline
        
        # read_integer() -> int
        read_int_type = ir.FunctionType(t.i32, [])
        self.read_int = ir.Function(self._module, read_int_type, 'read_integer')
        self._functions['read_integer'] = self.read_int
        
        # read_float() -> double
        read_float_type = ir.FunctionType(t.double, [])
        self.read_float = ir.Function(
            self._module, read_float_type, 'read_float'
        )
        self._functions['read_float'] = self.read_float
        
        # read_string(char*, int max_len) -> void
        read_str_type = ir.FunctionType(t.void, [t.i8_ptr, t.i32])
        self.read_str = ir.Function(self._module, read_str_type, 'read_string')
        self._functions['read_string'] = self.read_str

        # string_length(const char*) -> int
        string_length_type = ir.FunctionType(t.i32, [t.i8_ptr])
        self.string_length = ir.Function(self._module, string_length_type, 'string_length')
        self._functions['string_length'] = self.string_length
    
    def get(self, name: str) -> ir.Function:
        """
        Get a runtime function by name.
        
        Args:
            name: Function name
            
        Returns:
            The LLVM function
            
        Raises:
            KeyError: If function not declared
        """
        if name not in self._functions:
            raise KeyError(f"Runtime function '{name}' not declared")
        return self._functions[name]
    
    def has(self, name: str) -> bool:
        """Check if a runtime function is declared."""
        return name in self._functions
