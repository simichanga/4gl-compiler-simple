# src/semantic/symbols.py
"""
Symbol Table Implementation.

Provides scoped symbol management for the semantic analyzer:
- Symbol: Base class for all named entities
- VariableSymbol: Local/global variables with type and storage info
- FunctionSymbol: Functions with parameter and return types
- ParameterSymbol: Function parameters
- Scope: A single lexical scope with its symbols
- SymbolTable: Stack-based scope management

Design principles:
- Scopes form a tree structure (nesting)
- Name resolution walks up the scope chain
- Symbols are immutable after creation
- Case-insensitive name matching (4GL convention)
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING, Optional, Dict, List, Iterator

if TYPE_CHECKING:
    from src.types import Type


class ScopeKind(Enum):
    """Classification of scope types."""
    GLOBAL = auto()      # Module/program level
    FUNCTION = auto()    # Inside a function
    BLOCK = auto()       # Control flow block (IF, WHILE, FOR)
    RECORD = auto()      # Record member scope (for future use)


@dataclass(frozen=True)
class Symbol(ABC):
    """
    Base class for all symbols.
    
    A symbol represents a named entity in the program:
    variables, functions, parameters, types, etc.
    
    Attributes:
        name: The identifier name (stored as-declared, matched case-insensitively)
        declared_type: The semantic type of this symbol
    """
    name: str
    declared_type: Type
    
    @property
    @abstractmethod
    def symbol_kind(self) -> str:
        """Return a string describing the symbol kind for diagnostics."""
        pass

    def name_matches(self, other_name: str) -> bool:
        """Check if a name matches this symbol (case-insensitive)."""
        return self.name.upper() == other_name.upper()


@dataclass(frozen=True)
class VariableSymbol(Symbol):
    """
    Symbol representing a variable.
    
    Additional attributes:
        is_global: True if declared in global scope
        is_array: True if this is an array variable
        array_bounds: (lower, upper) bounds if is_array
        llvm_value: Optional LLVM value reference (set during codegen)
    """
    is_global: bool = False
    is_array: bool = False
    array_bounds: Optional[tuple[int, int]] = None
    
    @property
    def symbol_kind(self) -> str:
        if self.is_array:
            return "array variable"
        return "global variable" if self.is_global else "local variable"
    
    @property
    def array_length(self) -> Optional[int]:
        """Return array length if this is an array, else None."""
        if self.array_bounds:
            lower, upper = self.array_bounds
            return upper - lower + 1
        return None


@dataclass(frozen=True)
class ParameterSymbol(Symbol):
    """
    Symbol representing a function parameter.
    
    Additional attributes:
        index: Parameter position (0-based)
        is_byref: True if passed by reference
    """
    index: int = 0
    is_byref: bool = False
    
    @property
    def symbol_kind(self) -> str:
        return "parameter"


@dataclass(frozen=True)
class FunctionSymbol(Symbol):
    """
    Symbol representing a function.
    
    Additional attributes:
        parameters: List of parameter symbols
        is_main: True if this is the MAIN function
        is_external: True if externally defined
    """
    parameters: tuple[ParameterSymbol, ...] = ()
    is_main: bool = False
    is_external: bool = False
    
    @property
    def symbol_kind(self) -> str:
        return "main function" if self.is_main else "function"
    
    @property
    def return_type(self) -> Type:
        """Alias for declared_type for clarity."""
        return self.declared_type
    
    @property
    def param_count(self) -> int:
        return len(self.parameters)
    
    def get_parameter(self, name: str) -> Optional[ParameterSymbol]:
        """Find a parameter by name (case-insensitive)."""
        for param in self.parameters:
            if param.name_matches(name):
                return param
        return None


class Scope:
    """
    A single lexical scope containing symbols.
    
    Scopes form a tree structure where child scopes can see
    symbols in parent scopes (lexical scoping).
    """
    
    def __init__(
        self,
        kind: ScopeKind,
        parent: Optional[Scope] = None,
        name: Optional[str] = None
    ):
        """
        Initialize a new scope.
        
        Args:
            kind: The type of scope
            parent: Enclosing scope, if any
            name: Optional name for named scopes (functions)
        """
        self._kind = kind
        self._parent = parent
        self._name = name
        self._symbols: Dict[str, Symbol] = {}
        self._children: List[Scope] = []
        
        if parent:
            parent._children.append(self)
    
    @property
    def kind(self) -> ScopeKind:
        return self._kind
    
    @property
    def parent(self) -> Optional[Scope]:
        return self._parent
    
    @property
    def name(self) -> Optional[str]:
        return self._name
    
    @property
    def is_global(self) -> bool:
        return self._kind == ScopeKind.GLOBAL
    
    @property
    def depth(self) -> int:
        """Return nesting depth (0 for global)."""
        d = 0
        scope = self._parent
        while scope:
            d += 1
            scope = scope._parent
        return d
    
    def define(self, symbol: Symbol) -> None:
        """
        Define a new symbol in this scope.
        
        Raises:
            ValueError: If symbol already exists in this scope
        """
        key = symbol.name.upper()
        if key in self._symbols:
            existing = self._symbols[key]
            raise ValueError(
                f"Symbol '{symbol.name}' already defined as {existing.symbol_kind}"
            )
        self._symbols[key] = symbol
    
    def lookup_local(self, name: str) -> Optional[Symbol]:
        """Look up a symbol in this scope only (no parent search)."""
        return self._symbols.get(name.upper())
    
    def lookup(self, name: str) -> Optional[Symbol]:
        """
        Look up a symbol, searching up the scope chain.
        
        Returns the symbol if found, None otherwise.
        """
        key = name.upper()
        if key in self._symbols:
            return self._symbols[key]
        if self._parent:
            return self._parent.lookup(name)
        return None
    
    def contains_local(self, name: str) -> bool:
        """Check if symbol exists in this scope (not parents)."""
        return name.upper() in self._symbols
    
    def symbols(self) -> Iterator[Symbol]:
        """Iterate over all symbols in this scope."""
        return iter(self._symbols.values())
    
    def all_symbols(self) -> Iterator[tuple[Scope, Symbol]]:
        """Iterate over all symbols in this scope and children."""
        for sym in self._symbols.values():
            yield (self, sym)
        for child in self._children:
            yield from child.all_symbols()
    
    def __repr__(self) -> str:
        name_part = f" '{self._name}'" if self._name else ""
        return f"Scope({self._kind.name}{name_part}, {len(self._symbols)} symbols)"


class SymbolTable:
    """
    Stack-based symbol table for lexical scoping.
    
    Manages a stack of scopes with automatic scope entry/exit.
    Provides convenient methods for symbol lookup and definition.
    
    Usage:
        table = SymbolTable()
        with table.scope(ScopeKind.FUNCTION, "my_func"):
            table.define(VariableSymbol("x", IntegerType()))
            sym = table.lookup("x")  # finds x
        # x is out of scope here
    """
    
    def __init__(self):
        """Initialize with a global scope."""
        self._global_scope = Scope(ScopeKind.GLOBAL)
        self._current_scope = self._global_scope
        self._scope_stack: List[Scope] = [self._global_scope]
    
    @property
    def global_scope(self) -> Scope:
        """Return the global (outermost) scope."""
        return self._global_scope
    
    @property
    def current_scope(self) -> Scope:
        """Return the current (innermost) scope."""
        return self._current_scope
    
    @property
    def in_global_scope(self) -> bool:
        """Check if currently in global scope."""
        return self._current_scope is self._global_scope
    
    @property
    def scope_depth(self) -> int:
        """Return current scope nesting depth."""
        return len(self._scope_stack) - 1
    
    def enter_scope(
        self,
        kind: ScopeKind,
        name: Optional[str] = None
    ) -> Scope:
        """
        Enter a new nested scope.
        
        Args:
            kind: The type of scope to create
            name: Optional name for the scope
            
        Returns:
            The newly created scope
        """
        new_scope = Scope(kind, self._current_scope, name)
        self._scope_stack.append(new_scope)
        self._current_scope = new_scope
        return new_scope
    
    def exit_scope(self) -> Scope:
        """
        Exit the current scope, returning to parent.
        
        Returns:
            The scope that was exited
            
        Raises:
            RuntimeError: If trying to exit global scope
        """
        if self._current_scope is self._global_scope:
            raise RuntimeError("Cannot exit global scope")
        
        exited = self._scope_stack.pop()
        self._current_scope = self._scope_stack[-1]
        return exited
    
    def scope(self, kind: ScopeKind, name: Optional[str] = None):
        """
        Context manager for automatic scope entry/exit.
        
        Usage:
            with table.scope(ScopeKind.FUNCTION, "my_func"):
                # inside function scope
            # automatically exited
        """
        return _ScopeContext(self, kind, name)
    
    def define(self, symbol: Symbol) -> None:
        """Define a symbol in the current scope."""
        self._current_scope.define(symbol)
    
    def define_global(self, symbol: Symbol) -> None:
        """Define a symbol in the global scope."""
        self._global_scope.define(symbol)
    
    def lookup(self, name: str) -> Optional[Symbol]:
        """Look up a symbol starting from current scope."""
        return self._current_scope.lookup(name)
    
    def lookup_local(self, name: str) -> Optional[Symbol]:
        """Look up a symbol in current scope only."""
        return self._current_scope.lookup_local(name)
    
    def lookup_global(self, name: str) -> Optional[Symbol]:
        """Look up a symbol in global scope only."""
        return self._global_scope.lookup_local(name)
    
    def is_defined(self, name: str) -> bool:
        """Check if a symbol is defined in any visible scope."""
        return self.lookup(name) is not None
    
    def is_defined_locally(self, name: str) -> bool:
        """Check if a symbol is defined in current scope."""
        return self._current_scope.contains_local(name)
    
    def get_enclosing_function(self) -> Optional[FunctionSymbol]:
        """
        Find the enclosing function scope and return its symbol.
        
        Returns None if not inside a function.
        """
        scope = self._current_scope
        while scope:
            if scope.kind == ScopeKind.FUNCTION and scope.name:
                sym = self._global_scope.lookup_local(scope.name)
                if isinstance(sym, FunctionSymbol):
                    return sym
            scope = scope.parent
        return None
    
    def all_global_variables(self) -> Iterator[VariableSymbol]:
        """Iterate over all global variables."""
        for sym in self._global_scope.symbols():
            if isinstance(sym, VariableSymbol):
                yield sym
    
    def all_functions(self) -> Iterator[FunctionSymbol]:
        """Iterate over all defined functions."""
        for sym in self._global_scope.symbols():
            if isinstance(sym, FunctionSymbol):
                yield sym


class _ScopeContext:
    """Context manager for SymbolTable.scope()."""
    
    def __init__(
        self,
        table: SymbolTable,
        kind: ScopeKind,
        name: Optional[str]
    ):
        self._table = table
        self._kind = kind
        self._name = name
        self._scope: Optional[Scope] = None
    
    def __enter__(self) -> Scope:
        self._scope = self._table.enter_scope(self._kind, self._name)
        return self._scope
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self._table.exit_scope()
