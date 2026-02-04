# tests/test_semantic.py
"""
Unit tests for the semantic analysis module.

Tests symbol table management, scoping, and type checking.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from src.types import (
    IntegerType,
    FloatType,
    CharType,
    VoidType,
    ArrayType,
)
from src.semantic import (
    Symbol,
    VariableSymbol,
    FunctionSymbol,
    ParameterSymbol,
    Scope,
    ScopeKind,
    SymbolTable,
)


class TestSymbolCreation:
    """Tests for symbol creation and properties."""

    def test_variable_symbol(self):
        sym = VariableSymbol(
            name="counter",
            declared_type=IntegerType(),
            is_global=False,
        )
        assert sym.name == "counter"
        assert sym.declared_type == IntegerType()
        assert sym.symbol_kind == "local variable"
        assert not sym.is_global
        assert not sym.is_array

    def test_global_variable_symbol(self):
        sym = VariableSymbol(
            name="g_total",
            declared_type=FloatType(),
            is_global=True,
        )
        assert sym.symbol_kind == "global variable"
        assert sym.is_global

    def test_array_variable_symbol(self):
        sym = VariableSymbol(
            name="arr",
            declared_type=ArrayType(IntegerType(), 10),
            is_global=False,
            is_array=True,
            array_bounds=(1, 10),
        )
        assert sym.symbol_kind == "array variable"
        assert sym.is_array
        assert sym.array_bounds == (1, 10)
        assert sym.array_length == 10

    def test_parameter_symbol(self):
        sym = ParameterSymbol(
            name="x",
            declared_type=IntegerType(),
            index=0,
        )
        assert sym.symbol_kind == "parameter"
        assert sym.index == 0
        assert not sym.is_byref

    def test_function_symbol(self):
        params = (
            ParameterSymbol("a", IntegerType(), 0),
            ParameterSymbol("b", FloatType(), 1),
        )
        sym = FunctionSymbol(
            name="calculate",
            declared_type=FloatType(),
            parameters=params,
        )
        assert sym.symbol_kind == "function"
        assert sym.return_type == FloatType()
        assert sym.param_count == 2
        assert sym.get_parameter("a") is not None
        assert sym.get_parameter("A") is not None  # Case-insensitive
        assert sym.get_parameter("x") is None

    def test_main_function_symbol(self):
        sym = FunctionSymbol(
            name="MAIN",
            declared_type=VoidType(),
            is_main=True,
        )
        assert sym.symbol_kind == "main function"
        assert sym.is_main

    def test_symbol_name_matching(self):
        sym = VariableSymbol("MyVar", IntegerType())
        assert sym.name_matches("myvar")
        assert sym.name_matches("MYVAR")
        assert sym.name_matches("MyVar")
        assert not sym.name_matches("other")


class TestScope:
    """Tests for Scope class."""

    def test_scope_creation(self):
        scope = Scope(ScopeKind.GLOBAL)
        assert scope.kind == ScopeKind.GLOBAL
        assert scope.parent is None
        assert scope.is_global
        assert scope.depth == 0

    def test_nested_scope(self):
        global_scope = Scope(ScopeKind.GLOBAL)
        func_scope = Scope(ScopeKind.FUNCTION, global_scope, "my_func")
        
        assert func_scope.parent is global_scope
        assert func_scope.name == "my_func"
        assert func_scope.depth == 1
        assert not func_scope.is_global

    def test_define_and_lookup(self):
        scope = Scope(ScopeKind.GLOBAL)
        sym = VariableSymbol("x", IntegerType())
        
        scope.define(sym)
        
        assert scope.lookup("x") is sym
        assert scope.lookup("X") is sym  # Case-insensitive
        assert scope.lookup("y") is None

    def test_define_duplicate_raises(self):
        scope = Scope(ScopeKind.GLOBAL)
        sym1 = VariableSymbol("x", IntegerType())
        sym2 = VariableSymbol("X", FloatType())  # Same name, different case
        
        scope.define(sym1)
        
        with pytest.raises(ValueError, match="already defined"):
            scope.define(sym2)

    def test_lookup_traverses_parents(self):
        parent = Scope(ScopeKind.GLOBAL)
        child = Scope(ScopeKind.FUNCTION, parent)
        
        global_var = VariableSymbol("g", IntegerType(), is_global=True)
        local_var = VariableSymbol("x", IntegerType())
        
        parent.define(global_var)
        child.define(local_var)
        
        # Child can see both
        assert child.lookup("x") is local_var
        assert child.lookup("g") is global_var
        
        # Parent can only see global
        assert parent.lookup("g") is global_var
        assert parent.lookup("x") is None

    def test_lookup_local(self):
        parent = Scope(ScopeKind.GLOBAL)
        child = Scope(ScopeKind.FUNCTION, parent)
        
        parent.define(VariableSymbol("x", IntegerType()))
        
        # lookup_local doesn't search parents
        assert child.lookup_local("x") is None
        assert parent.lookup_local("x") is not None

    def test_scope_iteration(self):
        scope = Scope(ScopeKind.GLOBAL)
        scope.define(VariableSymbol("a", IntegerType()))
        scope.define(VariableSymbol("b", FloatType()))
        
        names = {sym.name for sym in scope.symbols()}
        assert names == {"a", "b"}


class TestSymbolTable:
    """Tests for SymbolTable class."""

    def test_initial_state(self):
        table = SymbolTable()
        assert table.in_global_scope
        assert table.scope_depth == 0

    def test_define_and_lookup(self):
        table = SymbolTable()
        sym = VariableSymbol("x", IntegerType())
        
        table.define(sym)
        
        assert table.lookup("x") is sym
        assert table.is_defined("x")
        assert table.is_defined_locally("x")

    def test_enter_exit_scope(self):
        table = SymbolTable()
        
        assert table.scope_depth == 0
        
        table.enter_scope(ScopeKind.FUNCTION, "test")
        assert table.scope_depth == 1
        assert not table.in_global_scope
        
        table.exit_scope()
        assert table.scope_depth == 0
        assert table.in_global_scope

    def test_exit_global_scope_raises(self):
        table = SymbolTable()
        
        with pytest.raises(RuntimeError, match="Cannot exit global scope"):
            table.exit_scope()

    def test_scope_context_manager(self):
        table = SymbolTable()
        
        with table.scope(ScopeKind.FUNCTION, "test"):
            assert table.scope_depth == 1
            table.define(VariableSymbol("local", IntegerType()))
            assert table.is_defined("local")
        
        assert table.scope_depth == 0
        assert not table.is_defined("local")

    def test_nested_scopes(self):
        table = SymbolTable()
        
        table.define_global(VariableSymbol("g", IntegerType(), is_global=True))
        
        with table.scope(ScopeKind.FUNCTION, "func"):
            table.define(VariableSymbol("a", IntegerType()))
            
            with table.scope(ScopeKind.BLOCK):
                table.define(VariableSymbol("b", IntegerType()))
                
                # Can see all outer scopes
                assert table.is_defined("g")
                assert table.is_defined("a")
                assert table.is_defined("b")
            
            # b is out of scope
            assert table.is_defined("a")
            assert not table.is_defined_locally("b")
        
        # a is out of scope
        assert table.is_defined("g")
        assert not table.is_defined_locally("a")

    def test_shadowing(self):
        table = SymbolTable()
        
        global_x = VariableSymbol("x", IntegerType(), is_global=True)
        table.define_global(global_x)
        
        with table.scope(ScopeKind.FUNCTION, "test"):
            local_x = VariableSymbol("x", FloatType())
            table.define(local_x)
            
            # Local shadows global
            found = table.lookup("x")
            assert found is local_x
            
            # Can still access global explicitly
            assert table.lookup_global("x") is global_x

    def test_all_global_variables(self):
        table = SymbolTable()
        
        table.define_global(VariableSymbol("a", IntegerType(), is_global=True))
        table.define_global(VariableSymbol("b", FloatType(), is_global=True))
        table.define_global(FunctionSymbol("func", VoidType()))
        
        vars = list(table.all_global_variables())
        assert len(vars) == 2
        names = {v.name for v in vars}
        assert names == {"a", "b"}

    def test_all_functions(self):
        table = SymbolTable()
        
        table.define_global(VariableSymbol("x", IntegerType(), is_global=True))
        table.define_global(FunctionSymbol("foo", VoidType()))
        table.define_global(FunctionSymbol("bar", IntegerType()))
        
        funcs = list(table.all_functions())
        assert len(funcs) == 2
        names = {f.name for f in funcs}
        assert names == {"foo", "bar"}

    def test_get_enclosing_function(self):
        table = SymbolTable()
        
        func_sym = FunctionSymbol("my_func", IntegerType())
        table.define_global(func_sym)
        
        # Not in function
        assert table.get_enclosing_function() is None
        
        with table.scope(ScopeKind.FUNCTION, "my_func"):
            found = table.get_enclosing_function()
            assert found is func_sym
            
            with table.scope(ScopeKind.BLOCK):
                # Still finds function from nested block
                assert table.get_enclosing_function() is func_sym


class TestSymbolImmutability:
    """Tests ensuring symbols are immutable."""

    def test_variable_symbol_frozen(self):
        sym = VariableSymbol("x", IntegerType())
        
        with pytest.raises(AttributeError):
            sym.name = "y"

    def test_function_symbol_frozen(self):
        sym = FunctionSymbol("func", VoidType())
        
        with pytest.raises(AttributeError):
            sym.is_main = True

    def test_parameter_symbol_frozen(self):
        sym = ParameterSymbol("p", IntegerType(), 0)
        
        with pytest.raises(AttributeError):
            sym.index = 1
