# tests/test_backend_llvm.py
"""
Unit tests for the LLVM backend module.

Tests type mapping, runtime declarations, and backend initialization.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
import llvmlite.ir as ir

from src.types import (
    VoidType,
    IntegerType,
    SmallIntType,
    FloatType,
    CharType,
    DateType,
    StringType,
    ArrayType,
    RecordType,
    RecordField,
)
from src.backend.llvm import LLVMTypeMapper, LLVMRuntimeDecls, LLVMBackend


class TestLLVMTypeMapper:
    """Tests for LLVM type mapper."""

    def test_primitive_types(self):
        mapper = LLVMTypeMapper()
        
        assert mapper.to_llvm(VoidType()) == ir.VoidType()
        assert mapper.to_llvm(IntegerType()) == ir.IntType(32)
        assert mapper.to_llvm(SmallIntType()) == ir.IntType(16)
        assert mapper.to_llvm(FloatType()) == ir.DoubleType()
        assert mapper.to_llvm(DateType()) == ir.IntType(64)
        assert mapper.to_llvm(StringType()) == ir.PointerType(ir.IntType(8))

    def test_char_type(self):
        mapper = LLVMTypeMapper()
        
        char10 = mapper.to_llvm(CharType(10))
        assert isinstance(char10, ir.ArrayType)
        assert char10.element == ir.IntType(8)
        assert char10.count == 10
        
        char1 = mapper.to_llvm(CharType(1))
        assert char1.count == 1

    def test_array_type(self):
        mapper = LLVMTypeMapper()
        
        int_arr = mapper.to_llvm(ArrayType(IntegerType(), 5))
        assert isinstance(int_arr, ir.ArrayType)
        assert int_arr.element == ir.IntType(32)
        assert int_arr.count == 5
        
        # Nested array
        arr_arr = mapper.to_llvm(ArrayType(ArrayType(IntegerType(), 3), 2))
        assert isinstance(arr_arr, ir.ArrayType)
        assert arr_arr.count == 2
        inner = arr_arr.element
        assert isinstance(inner, ir.ArrayType)
        assert inner.count == 3

    def test_record_type(self):
        mapper = LLVMTypeMapper()
        
        fields = [
            RecordField("x", IntegerType()),
            RecordField("y", FloatType()),
        ]
        rec = RecordType("Point", fields)
        
        llvm_type = mapper.to_llvm(rec)
        assert isinstance(llvm_type, ir.LiteralStructType)
        assert len(llvm_type.elements) == 2
        assert llvm_type.elements[0] == ir.IntType(32)
        assert llvm_type.elements[1] == ir.DoubleType()

    def test_type_caching(self):
        mapper = LLVMTypeMapper()
        
        t1 = mapper.to_llvm(IntegerType())
        t2 = mapper.to_llvm(IntegerType())
        assert t1 is t2

    def test_param_types(self):
        mapper = LLVMTypeMapper()
        
        # CHAR array passed as i8*
        char_param = mapper.to_llvm_param(CharType(20))
        assert char_param == ir.PointerType(ir.IntType(8))
        
        # Integer passed by value
        int_param = mapper.to_llvm_param(IntegerType())
        assert int_param == ir.IntType(32)

    def test_return_types(self):
        mapper = LLVMTypeMapper()
        
        # CHAR returned as i8* (heap copy)
        char_ret = mapper.to_llvm_return(CharType(10))
        assert char_ret == ir.PointerType(ir.IntType(8))
        
        # Integer returned by value
        int_ret = mapper.to_llvm_return(IntegerType())
        assert int_ret == ir.IntType(32)

    def test_from_type_name(self):
        mapper = LLVMTypeMapper()
        
        assert mapper.from_type_name("INTEGER") == ir.IntType(32)
        assert mapper.from_type_name("int") == ir.IntType(32)
        assert mapper.from_type_name("SMALLINT") == ir.IntType(16)
        assert mapper.from_type_name("FLOAT") == ir.DoubleType()
        assert mapper.from_type_name("CHAR", 10) == ir.ArrayType(ir.IntType(8), 10)
        assert mapper.from_type_name("STRING") == ir.PointerType(ir.IntType(8))

    def test_zero_initializer(self):
        mapper = LLVMTypeMapper()
        
        # Integer
        int_init = mapper.get_zero_initializer(ir.IntType(32))
        assert int_init.constant == 0
        
        # Double
        float_init = mapper.get_zero_initializer(ir.DoubleType())
        assert float_init.constant == 0.0
        
        # Pointer
        ptr_init = mapper.get_zero_initializer(ir.PointerType(ir.IntType(8)))
        assert ptr_init.constant is None
        
        # Array
        arr_init = mapper.get_zero_initializer(ir.ArrayType(ir.IntType(8), 3))
        assert len(arr_init.constant) == 3


class TestLLVMRuntimeDecls:
    """Tests for runtime function declarations."""

    @pytest.fixture
    def module_with_runtime(self):
        module = ir.Module("test")
        types = LLVMTypeMapper()
        runtime = LLVMRuntimeDecls(module, types)
        runtime.declare_all()
        return module, runtime

    def test_stdlib_declarations(self, module_with_runtime):
        module, runtime = module_with_runtime
        
        assert runtime.printf is not None
        assert runtime.malloc is not None
        assert runtime.free is not None
        assert runtime.strcpy is not None
        
        # Verify printf is variadic
        assert runtime.printf.ftype.var_arg
        
        # Verify malloc signature: i64 -> i8*
        assert len(runtime.malloc.ftype.args) == 1
        assert runtime.malloc.ftype.return_type == ir.PointerType(ir.IntType(8))

    def test_4gl_runtime_declarations(self, module_with_runtime):
        module, runtime = module_with_runtime
        
        assert runtime.display_int is not None
        assert runtime.display_float is not None
        assert runtime.display_str is not None
        assert runtime.newline is not None
        
        # display_integer takes i32, returns void
        assert len(runtime.display_int.ftype.args) == 1
        assert runtime.display_int.ftype.args[0] == ir.IntType(32)
        assert runtime.display_int.ftype.return_type == ir.VoidType()

    def test_get_function(self, module_with_runtime):
        module, runtime = module_with_runtime
        
        assert runtime.get('printf') is runtime.printf
        assert runtime.get('display_integer') is runtime.display_int
        assert runtime.has('malloc')
        assert not runtime.has('nonexistent')
        
        with pytest.raises(KeyError):
            runtime.get('nonexistent')


class TestLLVMBackend:
    """Tests for LLVM backend coordinator."""

    def test_initialization(self):
        backend = LLVMBackend("test_module")
        backend.initialize()
        
        assert backend.module is not None
        assert backend.types is not None
        assert backend.runtime is not None
        assert "test_module" in str(backend.module)

    def test_uninitialized_access_raises(self):
        backend = LLVMBackend()
        
        with pytest.raises(RuntimeError, match="not initialized"):
            _ = backend.module

    def test_create_function(self):
        backend = LLVMBackend()
        backend.initialize()
        
        func = backend.create_function(
            "add",
            backend.types.i32,
            [backend.types.i32, backend.types.i32]
        )
        
        assert func.name == "add"
        assert len(func.args) == 2
        assert backend.builder is not None
        assert backend.get_function("add") is func

    def test_string_constants(self):
        backend = LLVMBackend()
        backend.initialize()
        
        # Create a function to have a builder
        backend.create_function("test", backend.types.void, [])
        
        ptr1 = backend.get_string_ptr("hello")
        ptr2 = backend.get_string_ptr("hello")  # Should reuse
        ptr3 = backend.get_string_ptr("world")  # Different
        
        # Same string should yield same global
        assert ptr1.operands[0] is ptr2.operands[0]

    def test_get_ir(self):
        backend = LLVMBackend("ir_test")
        backend.initialize()
        
        backend.create_function("main", backend.types.i32, [])
        backend.builder.ret(ir.Constant(backend.types.i32, 0))
        
        ir_str = backend.get_ir()
        assert "ir_test" in ir_str
        assert '@"main"' in ir_str or "@main" in ir_str
        assert "ret i32 0" in ir_str

    def test_safe_terminators(self):
        backend = LLVMBackend()
        backend.initialize()
        
        func = backend.create_function("test", backend.types.void, [])
        
        # First ret should work
        backend.safe_ret(None)
        assert backend.builder.block.is_terminated
        
        # Second ret should be ignored (no exception)
        backend.safe_ret(None)  # Should not raise

    def test_verify_valid_ir(self):
        backend = LLVMBackend()
        backend.initialize()
        
        backend.create_function("main", backend.types.i32, [])
        backend.builder.ret(ir.Constant(backend.types.i32, 0))
        
        assert backend.verify() is True

    def test_target_triple_set(self):
        backend = LLVMBackend()
        backend.initialize()
        
        # Should have some target triple
        assert backend.module.triple != ""
