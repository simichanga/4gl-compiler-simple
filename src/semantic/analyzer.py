# src/semantic/analyzer.py
"""
Semantic Analyzer.

Performs semantic analysis on the AST:
- Builds and populates symbol table
- Resolves variable and function references
- Type checking and inference
- Semantic validation (undefined vars, type mismatches)

The analyzer walks the AST twice:
1. First pass: Collect all definitions (functions, globals)
2. Second pass: Validate and type-check all usage
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional, List, Dict, Any, Callable
from enum import Enum, auto

from src.semantic.symbols import (
    SymbolTable,
    Symbol,
    VariableSymbol,
    FunctionSymbol,
    ParameterSymbol,
    Scope,
    ScopeKind,
)
from src.types import (
    Type,
    TypeKind,
    TypeRegistry,
    VoidType,
    IntegerType,
    SmallIntType,
    FloatType,
    CharType,
    DateType,
    StringType,
    ArrayType,
)

if TYPE_CHECKING:
    from src.parser.ast_nodes import (
        Program,
        MainBlock,
        FunctionDef,
        Statement,
        Expression,
        VariableDecl,
        Assignment,
        DisplayStatement,
        PromptStatement,
        IfStatement,
        WhileStatement,
        ForStatement,
        ReturnStatement,
        CallStatement,
        ExitStatement,
        Variable,
        ArrayAccess,
        BinaryOp,
        UnaryOp,
        FunctionCall,
        Number,
        StringLiteral,
        Identifier,
    )


class SemanticErrorKind(Enum):
    """Classification of semantic errors."""
    UNDEFINED_VARIABLE = auto()
    UNDEFINED_FUNCTION = auto()
    REDEFINITION = auto()
    TYPE_MISMATCH = auto()
    ARGUMENT_COUNT = auto()
    INVALID_OPERATION = auto()
    INVALID_ARRAY_ACCESS = auto()
    NOT_AN_ARRAY = auto()
    NOT_A_FUNCTION = auto()
    RETURN_OUTSIDE_FUNCTION = auto()
    VOID_RETURN_VALUE = auto()
    MISSING_RETURN_VALUE = auto()


@dataclass
class SemanticError:
    """
    Represents a semantic error.
    
    Attributes:
        kind: Classification of the error
        message: Human-readable error message
        line: Source line number (if available)
        column: Source column (if available)
        symbol_name: Related symbol name (if applicable)
    """
    kind: SemanticErrorKind
    message: str
    line: Optional[int] = None
    column: Optional[int] = None
    symbol_name: Optional[str] = None
    
    def __str__(self) -> str:
        loc = ""
        if self.line is not None:
            loc = f" at line {self.line}"
            if self.column is not None:
                loc += f", column {self.column}"
        return f"SemanticError{loc}: {self.message}"


@dataclass
class AnalysisResult:
    """
    Result of semantic analysis.
    
    Attributes:
        symbols: The populated symbol table
        types: The type registry used
        errors: List of semantic errors found
        warnings: List of warnings (non-fatal issues)
    """
    symbols: SymbolTable
    types: TypeRegistry
    errors: List[SemanticError] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    
    @property
    def has_errors(self) -> bool:
        return len(self.errors) > 0
    
    @property
    def is_valid(self) -> bool:
        return not self.has_errors


class SemanticAnalyzer:
    """
    Semantic analyzer for 4GL programs.
    
    Walks the AST to:
    1. Build a symbol table with all definitions
    2. Resolve all identifier references
    3. Type-check expressions and statements
    4. Report semantic errors
    
    Usage:
        analyzer = SemanticAnalyzer()
        result = analyzer.analyze(ast)
        if result.has_errors:
            for error in result.errors:
                print(error)
    """
    
    def __init__(self, type_registry: Optional[TypeRegistry] = None):
        """
        Initialize the analyzer.
        
        Args:
            type_registry: Optional type registry (creates new if None)
        """
        self._types = type_registry or TypeRegistry()
        self._symbols = SymbolTable()
        self._errors: List[SemanticError] = []
        self._warnings: List[str] = []
        self._current_function: Optional[FunctionSymbol] = None
    
    def analyze(self, program) -> AnalysisResult:
        """
        Perform semantic analysis on a program AST.
        
        Args:
            program: The Program AST node
            
        Returns:
            AnalysisResult with symbols, types, and any errors
        """
        self._errors = []
        self._warnings = []
        self._symbols = SymbolTable()
        
        # First pass: collect definitions
        self._collect_definitions(program)
        
        # Second pass: validate and type-check
        self._validate_program(program)
        
        return AnalysisResult(
            symbols=self._symbols,
            types=self._types,
            errors=self._errors,
            warnings=self._warnings,
        )
    
    def _error(
        self,
        kind: SemanticErrorKind,
        message: str,
        node: Any = None,
        symbol_name: Optional[str] = None
    ) -> None:
        """Record a semantic error."""
        line = getattr(node, 'line', None)
        column = getattr(node, 'column', None)
        self._errors.append(SemanticError(
            kind=kind,
            message=message,
            line=line,
            column=column,
            symbol_name=symbol_name,
        ))
    
    def _warn(self, message: str) -> None:
        """Record a warning."""
        self._warnings.append(message)
    
    # -------------------------------------------------------------------------
    # Pass 1: Collect definitions
    # -------------------------------------------------------------------------
    
    def _collect_definitions(self, program) -> None:
        """First pass: collect all top-level definitions."""
        # Handle definitions (contains both VariableDecl and FunctionDef)
        for defn in getattr(program, 'definitions', []) or []:
            defn_type = type(defn).__name__
            if defn_type == 'VariableDecl':
                self._declare_variable(defn, is_global=True)
            elif defn_type == 'FunctionDef':
                self._declare_function(defn)
            elif defn_type == 'RecordDef':
                # Register record type in the type registry
                try:
                    from src.types.compound import RecordField, RecordType

                    fields = []
                    for f in getattr(defn, 'fields', []) or []:
                        # Resolve field types
                        field_type = self._resolve_type(getattr(f, 'type_name', 'INTEGER'), getattr(f, 'size', None))
                        fields.append(RecordField(name=f.name, field_type=field_type))

                    record_type = RecordType(name=defn.name, fields=fields)
                    self._types.register(defn.name, record_type)
                except Exception as e:
                    self._warn(f"Failed to register record {getattr(defn, 'name', '')}: {e}")
        
        # Legacy support for separate globals/functions attributes
        for var_decl in getattr(program, 'globals', []) or []:
            self._declare_variable(var_decl, is_global=True)
        
        for func_def in getattr(program, 'functions', []) or []:
            self._declare_function(func_def)
        
        # Declare MAIN as a function if present
        if program.main:
            self._declare_main(program.main)
    
    def _declare_variable(self, var_decl, is_global: bool = False) -> None:
        """Declare a variable from its AST node."""
        name = var_decl.name
        # AST uses type_name, not type
        type_name = getattr(var_decl, 'type_name', None) or getattr(var_decl, 'type', 'INTEGER')
        size = getattr(var_decl, 'size', None)
        var_type = self._resolve_type(type_name, size)
        
        array_bounds = None
        is_array = False
        
        if hasattr(var_decl, 'is_array') and var_decl.is_array:
            is_array = True
            lower = getattr(var_decl, 'lower_bound', 1) or 1
            upper = getattr(var_decl, 'upper_bound', 1) or 1
            array_bounds = (lower, upper)
            length = upper - lower + 1
            var_type = ArrayType(var_type, length)
        
        symbol = VariableSymbol(
            name=name,
            declared_type=var_type,
            is_global=is_global,
            is_array=is_array,
            array_bounds=array_bounds,
        )
        
        try:
            if is_global:
                self._symbols.define_global(symbol)
            else:
                self._symbols.define(symbol)
        except ValueError as e:
            self._error(
                SemanticErrorKind.REDEFINITION,
                str(e),
                var_decl,
                name
            )
    
    def _declare_function(self, func_def) -> None:
        """Declare a function from its AST node."""
        name = func_def.name
        return_type = VoidType()
        
        if func_def.return_type:
            return_type = self._resolve_type(
                func_def.return_type,
                getattr(func_def, 'return_size', None)
            )
        
        # Build parameter list - AST uses 'params', but we check both
        func_params = getattr(func_def, 'params', None) or getattr(func_def, 'parameters', []) or []
        params: List[ParameterSymbol] = []
        for i, param in enumerate(func_params):
            # Params are VariableDecl, use type_name not type
            param_type_name = getattr(param, 'type_name', None) or getattr(param, 'type', 'INTEGER')
            param_type = self._resolve_type(
                param_type_name,
                getattr(param, 'size', None)
            )
            params.append(ParameterSymbol(
                name=param.name,
                declared_type=param_type,
                index=i,
                is_byref=False,  # TODO: support INOUT parameters
            ))
        
        symbol = FunctionSymbol(
            name=name,
            declared_type=return_type,
            parameters=tuple(params),
            is_main=False,
            is_external=False,
        )
        
        try:
            self._symbols.define_global(symbol)
        except ValueError as e:
            self._error(
                SemanticErrorKind.REDEFINITION,
                str(e),
                func_def,
                name
            )
    
    def _declare_main(self, main_block) -> None:
        """Declare MAIN as a special function."""
        symbol = FunctionSymbol(
            name="MAIN",
            declared_type=VoidType(),
            parameters=(),
            is_main=True,
            is_external=False,
        )
        try:
            self._symbols.define_global(symbol)
        except ValueError:
            pass  # MAIN might already be declared
    
    # -------------------------------------------------------------------------
    # Type resolution
    # -------------------------------------------------------------------------
    
    def _resolve_type(
        self,
        type_name: str,
        size: Optional[int] = None
    ) -> Type:
        """Resolve a type name to a Type object."""
        upper_name = type_name.upper()

        # Allow size to be an int or a (precision,scale) tuple; leave tuples as-is
        if size is not None and not isinstance(size, (int, tuple)):
            try:
                size = int(size)
            except (ValueError, TypeError):
                size = None

        # Prefer registry resolution which handles built-in and user-defined types
        try:
            return self._types.from_name(upper_name, size)
        except Exception:
            # Unknown type -> warn and default to INTEGER
            self._warn(f"Unknown type '{type_name}', defaulting to INTEGER")
            return self._types.integer
    
    # -------------------------------------------------------------------------
    # Pass 2: Validation and type checking
    # -------------------------------------------------------------------------
    
    def _validate_program(self, program) -> None:
        """Second pass: validate all code."""
        # Validate MAIN
        if program.main:
            self._validate_main(program.main)
        
        # Validate functions from definitions
        for defn in getattr(program, 'definitions', []) or []:
            if type(defn).__name__ == 'FunctionDef':
                self._validate_function(defn)
        
        # Legacy support for program.functions
        for func_def in getattr(program, 'functions', []) or []:
            self._validate_function(func_def)
    
    def _validate_main(self, main_block) -> None:
        """Validate the MAIN block."""
        func_sym = self._symbols.lookup_global("MAIN")
        if not isinstance(func_sym, FunctionSymbol):
            return
        
        self._current_function = func_sym
        with self._symbols.scope(ScopeKind.FUNCTION, "MAIN"):
            # Declare local variables (MainBlock uses 'locals' attribute)
            for var_decl in getattr(main_block, 'locals', []) or []:
                self._declare_variable(var_decl, is_global=False)
            
            # Validate statements (MainBlock uses 'body' attribute)
            for stmt in getattr(main_block, 'body', []) or []:
                self._validate_statement(stmt)
        
        self._current_function = None
    
    def _validate_function(self, func_def) -> None:
        """Validate a function definition."""
        func_sym = self._symbols.lookup_global(func_def.name)
        if not isinstance(func_sym, FunctionSymbol):
            return
        
        self._current_function = func_sym
        with self._symbols.scope(ScopeKind.FUNCTION, func_def.name):
            # Declare parameters
            for param in func_sym.parameters:
                self._symbols.define(param)
            
            # Declare local variables - AST uses 'locals', legacy uses 'definitions'
            func_locals = getattr(func_def, 'locals', None) or getattr(func_def, 'definitions', []) or []
            for var_decl in func_locals:
                self._declare_variable(var_decl, is_global=False)

            # Heuristic pass: detect RETURN of a local CHAR variable and
            # emit a warning now. This ensures the diagnostic is present
            # even if later inference paths change.
            try:
                from src.parser.ast_nodes import ReturnStatement, Variable
                from src.types.primitives import CharType
            except Exception:
                ReturnStatement = None
                Variable = None
                CharType = None

            # Build map of local variable names -> declared type
            local_char_names = set()
            for v in func_locals:
                ty = self._resolve_type(getattr(v, 'type_name', 'INTEGER'), getattr(v, 'size', None))
                try:
                    if CharType and isinstance(ty, CharType):
                        local_char_names.add(v.name)
                except Exception:
                    pass

            # Scan immediate function body for RETURNs returning those locals
            func_body = getattr(func_def, 'body', None) or getattr(func_def, 'statements', []) or []
            for s in func_body:
                if ReturnStatement and isinstance(s, ReturnStatement):
                    expr = getattr(s, 'expression', None) or getattr(s, 'value', None)
                    if Variable and isinstance(expr, Variable) and expr.name in local_char_names:
                        self._warn(
                            f"Returning local CHAR '{expr.name}' may be unsafe; a heap copy will be used at runtime"
                        )

            # Heuristic: detect returning local RECORDs or fields of local RECORDs.
            try:
                from src.types.compound import RecordType, ArrayType as SemanticArrayType
                from src.parser.ast_nodes import FieldAccess, ArrayAccess, Variable, ReturnStatement
            except Exception:
                RecordType = None
                SemanticArrayType = None
                FieldAccess = None
                ArrayAccess = None
                Variable = None
                ReturnStatement = None

            # Collect local record variable names
            local_record_names = set()
            for v in func_locals:
                ty = self._resolve_type(getattr(v, 'type_name', 'INTEGER'), getattr(v, 'size', None))
                try:
                    if RecordType and isinstance(ty, RecordType):
                        local_record_names.add(v.name)
                    # Array of records
                    if SemanticArrayType and isinstance(ty, SemanticArrayType):
                        elem = getattr(ty, 'element_type', None)
                        if RecordType and isinstance(elem, RecordType):
                            local_record_names.add(v.name)
                except Exception:
                    pass

            for s in func_body:
                if ReturnStatement and isinstance(s, ReturnStatement):
                    expr = getattr(s, 'expression', None) or getattr(s, 'value', None)
                    # Returning a local record variable
                    if Variable and isinstance(expr, Variable) and expr.name in local_record_names:
                        self._warn(
                            f"Returning local RECORD '{expr.name}' may be unsafe; a heap copy or deep copy will be used at runtime"
                        )
                    # Returning an array element whose base is a local record array
                    if isinstance(expr, ArrayAccess):
                        base = getattr(expr, 'base', None)
                        # resolve leftmost variable name
                        cur = base
                        base_name = None
                        while cur and type(cur).__name__ in ('FieldAccess', 'ArrayAccess'):
                            cur = getattr(cur, 'base', None)
                        if cur and type(cur).__name__ == 'Variable':
                            base_name = cur.name
                        if base_name and base_name in local_record_names:
                            self._warn(
                                f"Returning element of local RECORD array '{base_name}' may be unsafe; a heap copy or deep copy will be used at runtime"
                            )
                    # Returning a field of a local record (e.g., r.field)
                    if FieldAccess and isinstance(expr, FieldAccess):
                        # base could be a variable referring to a local record
                        base = getattr(expr, 'base', None)
                        if Variable and isinstance(base, Variable) and base.name in local_record_names:
                            self._warn(
                                f"Returning field '{expr.field}' of local RECORD '{base.name}' may be unsafe; a heap copy or deep copy will be used at runtime"
                            )
            
            # Validate statements - AST uses 'body', legacy uses 'statements'
            func_body = getattr(func_def, 'body', None) or getattr(func_def, 'statements', []) or []
            for stmt in func_body:
                self._validate_statement(stmt)
        
        self._current_function = None
    
    def _validate_statement(self, stmt) -> None:
        """Validate a statement."""
        stmt_type = type(stmt).__name__
        
        if stmt_type in ("Assignment", "LetStatement"):
            self._validate_assignment(stmt)
        elif stmt_type == "DisplayStatement":
            self._validate_display(stmt)
        elif stmt_type == "PromptStatement":
            self._validate_prompt(stmt)
        elif stmt_type == "IfStatement":
            self._validate_if(stmt)
        elif stmt_type == "WhileStatement":
            self._validate_while(stmt)
        elif stmt_type == "ForStatement":
            self._validate_for(stmt)
        elif stmt_type == "ReturnStatement":
            self._validate_return(stmt)
        elif stmt_type == "CallStatement":
            self._validate_call(stmt)
        elif stmt_type == "ExitStatement":
            pass  # EXIT is always valid syntactically
        else:
            pass  # Unknown statement type
    
    def _validate_assignment(self, stmt) -> None:
        """Validate an assignment statement."""
        # Support both legacy `Assignment` (target/value) and current
        # `LetStatement` (variable/expression) AST shapes.
        target = getattr(stmt, 'target', None) or getattr(stmt, 'variable', None)
        value = getattr(stmt, 'value', None) or getattr(stmt, 'expression', None)

        # Check target exists
        target_type = self._check_lvalue(target)

        # Check expression type
        if value:
            value_type = self._infer_type(value)

            # Type compatibility check
            if target_type and value_type:
                if not self._types_compatible(value_type, target_type):
                    self._warn(
                        f"Assigning {value_type.kind.name} to {target_type.kind.name}"
                    )
    
    def _validate_display(self, stmt) -> None:
        """Validate a DISPLAY statement."""
        # Validate displayed expressions
        for expr in stmt.expressions or []:
            self._infer_type(expr)

        # If formatted-mode coordinates are provided (DISPLAY ... AT row,col),
        # ensure they are integer expressions and, if constant, are >= 1.
        row = getattr(stmt, 'row', None)
        col = getattr(stmt, 'col', None)
        if row is not None or col is not None:
            if row is None or col is None:
                self._error(
                    SemanticErrorKind.INVALID_OPERATION,
                    "DISPLAY AT requires both row and column",
                    stmt,
                )
                return

            # Infer types for row/col
            rtype = self._infer_type(row)
            ctype = self._infer_type(col)
            # Both should be integers
            try:
                if rtype is not None and not rtype.is_integer():
                    self._error(
                        SemanticErrorKind.TYPE_MISMATCH,
                        "DISPLAY AT row must be INTEGER",
                        stmt,
                    )
                if ctype is not None and not ctype.is_integer():
                    self._error(
                        SemanticErrorKind.TYPE_MISMATCH,
                        "DISPLAY AT column must be INTEGER",
                        stmt,
                    )
            except Exception:
                pass

            # If constant literals, enforce positive 1-based coordinates
            try:
                if hasattr(row, 'value'):
                    if int(row.value) < 1:
                        self._error(
                            SemanticErrorKind.INVALID_OPERATION,
                            f"DISPLAY AT row {int(row.value)} must be >= 1",
                            stmt,
                        )
                if hasattr(col, 'value'):
                    if int(col.value) < 1:
                        self._error(
                            SemanticErrorKind.INVALID_OPERATION,
                            f"DISPLAY AT column {int(col.value)} must be >= 1",
                            stmt,
                        )
            except Exception:
                pass
    
    def _validate_prompt(self, stmt) -> None:
        """Validate a PROMPT statement."""
        for expr in getattr(stmt, 'prompts', []) or []:
            self._infer_type(expr)
        
        for var in getattr(stmt, 'variables', []) or []:
            # Ensure the target variable exists and is assignable (not an array/record)
            sym = self._symbols.lookup(var.name) if hasattr(var, 'name') else None
            if not sym:
                self._error(
                    SemanticErrorKind.UNDEFINED_VARIABLE,
                    f"Undefined variable in PROMPT: '{getattr(var, 'name', None)}'",
                    stmt,
                )
                continue

            declared = getattr(sym, 'declared_type', None)
            try:
                from src.types.base import ArrayType as SemanticArrayType
                from src.types.compound import RecordType
                if isinstance(declared, SemanticArrayType):
                    self._error(
                        SemanticErrorKind.INVALID_OPERATION,
                        f"Cannot PROMPT into array '{var.name}'",
                        stmt,
                    )
                if isinstance(declared, RecordType):
                    self._error(
                        SemanticErrorKind.INVALID_OPERATION,
                        f"Cannot PROMPT into record '{var.name}'",
                        stmt,
                    )
            except Exception:
                pass
    
    def _validate_if(self, stmt) -> None:
        """Validate an IF statement."""
        self._infer_type(stmt.condition)
        
        # Use then_body/else_body (actual AST attribute names)
        then_stmts = getattr(stmt, 'then_body', None) or getattr(stmt, 'then_block', None) or []
        else_stmts = getattr(stmt, 'else_body', None) or getattr(stmt, 'else_block', None)
        
        with self._symbols.scope(ScopeKind.BLOCK):
            for s in then_stmts:
                self._validate_statement(s)
        
        if else_stmts:
            with self._symbols.scope(ScopeKind.BLOCK):
                for s in else_stmts:
                    self._validate_statement(s)
    
    def _validate_while(self, stmt) -> None:
        """Validate a WHILE statement."""
        self._infer_type(stmt.condition)
        
        with self._symbols.scope(ScopeKind.BLOCK):
            for s in stmt.body or []:
                self._validate_statement(s)
    
    def _validate_for(self, stmt) -> None:
        """Validate a FOR statement."""
        # Check loop variable
        var_sym = self._symbols.lookup(stmt.variable)
        if not var_sym:
            self._error(
                SemanticErrorKind.UNDEFINED_VARIABLE,
                f"Undefined loop variable '{stmt.variable}'",
                stmt,
                stmt.variable
            )
        
        self._infer_type(stmt.start)
        self._infer_type(stmt.end)
        
        # step is optional in FOR loops
        step = getattr(stmt, 'step', None)
        if step:
            self._infer_type(step)
        
        with self._symbols.scope(ScopeKind.BLOCK):
            for s in stmt.body or []:
                self._validate_statement(s)
    
    def _validate_return(self, stmt) -> None:
        """Validate a RETURN statement."""
        if not self._current_function:
            self._error(
                SemanticErrorKind.RETURN_OUTSIDE_FUNCTION,
                "RETURN outside of function",
                stmt
            )
            return
        
        return_type = self._current_function.return_type
        
        # AST uses 'expression', legacy uses 'value'
        ret_value = getattr(stmt, 'expression', None) or getattr(stmt, 'value', None)
        
        if ret_value:
            # Infer the returned expression type for compatibility checks
            value_type = self._infer_type(ret_value)

            if return_type.is_void():
                # Function returns value without declared return type
                # This is common in 4GL - just warn, don't error
                self._warn(
                    f"Function '{self._current_function.name}' returns a value "
                    f"but no return type is declared"
                )
            else:
                if value_type and not self._types_compatible(value_type, return_type):
                    self._warn(
                        f"Returning {value_type.kind.name} from function "
                        f"expecting {return_type.kind.name}"
                    )

            # Safety check: returning a pointer/aggregate referring to a
            # local variable can be unsafe. Detect common case: returning
            # a local CHAR (fixed-size array) or CHAR array element. In
            # such cases, emit a warning so codegen can perform a heap
            # copy or the CLI can treat the warning as fatal per flags.
            try:
                from src.parser.ast_nodes import Variable, ArrayAccess
                from src.types.primitives import CharType
                from src.types.base import ArrayType as SemanticArrayType
            except Exception:
                Variable = None
                ArrayAccess = None
                CharType = None
                SemanticArrayType = None

            # Handle returning a variable that is a local CHAR
            if Variable and isinstance(ret_value, Variable):
                sym = self._symbols.lookup(ret_value.name)
                if sym and hasattr(sym, 'is_global') and not sym.is_global:
                    declared = getattr(sym, 'declared_type', None)
                    if declared is not None:
                        is_char_local = False
                        try:
                            if CharType and isinstance(declared, CharType):
                                is_char_local = True
                            # Array of CHAR stored as ArrayType
                            if SemanticArrayType and isinstance(declared, SemanticArrayType):
                                # Element type might be CharType
                                elem = getattr(declared, 'element_type', None)
                                if CharType and isinstance(elem, CharType):
                                    is_char_local = True
                        except Exception:
                            is_char_local = False

                        if is_char_local:
                            self._warn(
                                f"Returning local CHAR '{ret_value.name}' may be unsafe; "
                                f"a heap copy will be used at runtime"
                            )

            # Handle returning an array access whose base is a local CHAR array
            if ArrayAccess and isinstance(ret_value, ArrayAccess):
                base = getattr(ret_value, 'base', None)
                # resolve base variable if possible
                base_name = None
                if base and type(base).__name__ == 'Variable':
                    base_name = base.name
                elif base and type(base).__name__ == 'FieldAccess':
                    cur = base
                    while cur and type(cur).__name__ in ('FieldAccess', 'ArrayAccess'):
                        cur = getattr(cur, 'base', None)
                    if cur and type(cur).__name__ == 'Variable':
                        base_name = cur.name

                if base_name:
                    sym = self._symbols.lookup(base_name)
                    if sym and hasattr(sym, 'is_global') and not sym.is_global:
                        declared = getattr(sym, 'declared_type', None)
                        if declared is not None and SemanticArrayType and isinstance(declared, SemanticArrayType):
                            elem = getattr(declared, 'element_type', None)
                            try:
                                if CharType and isinstance(elem, CharType):
                                    self._warn(
                                        f"Returning element of local CHAR array '{base_name}' may be unsafe; "
                                        f"a heap copy will be used at runtime"
                                    )
                            except Exception:
                                pass
        else:
            if not return_type.is_void():
                self._error(
                    SemanticErrorKind.MISSING_RETURN_VALUE,
                    f"Function '{self._current_function.name}' must return a value",
                    stmt
                )
    
    def _validate_call(self, stmt) -> None:
        """Validate a CALL statement."""
        # AST uses 'function' attribute, but we check for both for compatibility
        func_name = getattr(stmt, 'function', None) or getattr(stmt, 'function_name', '')
        func_sym = self._symbols.lookup(func_name)
        
        if not func_sym:
            self._error(
                SemanticErrorKind.UNDEFINED_FUNCTION,
                f"Undefined function '{func_name}'",
                stmt,
                func_name
            )
            return
        
        if not isinstance(func_sym, FunctionSymbol):
            self._error(
                SemanticErrorKind.NOT_A_FUNCTION,
                f"'{func_name}' is not a function",
                stmt,
                func_name
            )
            return
        
        # Check argument count
        args = stmt.arguments or []
        expected = func_sym.param_count
        actual = len(args)
        
        if actual != expected:
            self._error(
                SemanticErrorKind.ARGUMENT_COUNT,
                f"Function '{func_name}' expects {expected} arguments, got {actual}",
                stmt,
                func_name
            )
        
        # Check argument types
        for arg in args:
            self._infer_type(arg)
    
    # -------------------------------------------------------------------------
    # Type inference
    # -------------------------------------------------------------------------
    
    def _check_lvalue(self, node) -> Optional[Type]:
        """Check that a node is a valid assignment target and return its type."""
        node_type = type(node).__name__
        
        if node_type == "Variable":
            sym = self._symbols.lookup(node.name)
            if not sym:
                # Missing variable on the left-hand side of an assignment
                # should be reported as a warning (non-fatal) so that
                # caller-side tooling/CLI can decide whether to fail.
                self._warn(f"Undefined variable '{node.name}'")
                return None
            return sym.declared_type
        elif node_type == "ArrayAccess":
            # ArrayAccess AST has `base` (an expression) and `index`.
            base = getattr(node, 'base', None)
            # If base is a simple variable, lookup its symbol
            if base and type(base).__name__ == 'Variable':
                sym = self._symbols.lookup(base.name)
                if not sym:
                    self._warn(f"Undefined array '{base.name}'")
                    return None
                if not isinstance(sym, VariableSymbol) or not sym.is_array:
                    self._error(
                        SemanticErrorKind.NOT_AN_ARRAY,
                        f"'{base.name}' is not an array",
                        node,
                        base.name
                    )
                    return None

                # Check index type
                self._infer_type(node.index)

                # Return element type
                if isinstance(sym.declared_type, ArrayType):
                    return sym.declared_type.element_type
                return None

            # If base is a FieldAccess (e.g., arr[1].field), handle later in FieldAccess branch
            # Otherwise, unsupported base
            self._error(
                SemanticErrorKind.INVALID_OPERATION,
                "Invalid array access target",
                node
            )
            return None

        elif node_type == 'FieldAccess':
            # FieldAccess has `base` (expression) and `field` name
            base = getattr(node, 'base', None)
            field_name = getattr(node, 'field', None)
            # If base is a variable, lookup its declared type
            if base and type(base).__name__ == 'Variable':
                sym = self._symbols.lookup(base.name)
                if not sym:
                    self._warn(f"Undefined variable '{base.name}'")
                    return None
                declared = getattr(sym, 'declared_type', None)
                try:
                    from src.types.compound import RecordType
                    if isinstance(declared, RecordType):
                        # Find the field type
                        fld = declared.get_field(field_name)
                        if not fld:
                            self._error(
                                SemanticErrorKind.INVALID_OPERATION,
                                f"Record '{base.name}' has no field '{field_name}'",
                                node,
                                field_name
                            )
                            return None
                        return fld.field_type
                except Exception:
                    pass

            # If base is an ArrayAccess (e.g., arr[idx].field), try to resolve element type
            if base and type(base).__name__ == 'ArrayAccess':
                # Reuse logic: check lvalue of base to get element type
                elem_type = self._check_lvalue(base)
                try:
                    from src.types.compound import RecordType
                    if isinstance(elem_type, RecordType):
                        # Find field type
                        fld = elem_type.get_field(field_name)
                        if not fld:
                            self._error(
                                SemanticErrorKind.INVALID_OPERATION,
                                f"Record element has no field '{field_name}'",
                                node,
                                field_name
                            )
                            return None
                        return fld.field_type
                except Exception:
                    pass

            self._error(
                SemanticErrorKind.INVALID_OPERATION,
                "Invalid field access target",
                node
            )
            return None
        elif node_type == 'SubstringAccess':
            # Validate substring assignment target: base[start,end]
            base = getattr(node, 'base', None)
            start = getattr(node, 'start', None)
            end = getattr(node, 'end', None)

            # Resolve base variable
            base_name = None
            if base and type(base).__name__ == 'Variable':
                base_name = base.name
            elif base and type(base).__name__ == 'FieldAccess':
                cur = base
                while cur and type(cur).__name__ in ('FieldAccess', 'ArrayAccess', 'SubstringAccess'):
                    cur = getattr(cur, 'base', None)
                if cur and type(cur).__name__ == 'Variable':
                    base_name = cur.name

            if not base_name:
                self._warn("Undefined substring base")
                return None

            sym = self._symbols.lookup(base_name)
            if not sym:
                self._warn(f"Undefined base '{base_name}'")
                return None

            declared = getattr(sym, 'declared_type', None)

            # Check index expressions and try to constant-fold
            s_val = None
            e_val = None
            try:
                if hasattr(start, 'value'):
                    s_val = int(start.value)
            except Exception:
                s_val = None
            try:
                if hasattr(end, 'value'):
                    e_val = int(end.value)
            except Exception:
                e_val = None

            # Range validation for CHAR and VARCHAR
            try:
                from src.types.primitives import CharType, VarCharType, TextType
                if isinstance(declared, CharType):
                    maxlen = declared.char_length
                    if s_val is not None and s_val < 1:
                        self._error(SemanticErrorKind.INVALID_OPERATION, f"Substring start {s_val} must be >= 1", node)
                        return None
                    if e_val is not None and e_val > maxlen:
                        self._error(SemanticErrorKind.INVALID_OPERATION, f"Substring end {e_val} exceeds CHAR({maxlen})", node)
                        return None
                    # Return substring char type
                    if s_val is not None and e_val is not None:
                        length = max(0, e_val - s_val + 1)
                        return self._types.char(length if length > 0 else 1)
                    return declared
                if isinstance(declared, VarCharType):
                    maxlen = declared.max_length
                    if s_val is not None and s_val < 1:
                        self._error(SemanticErrorKind.INVALID_OPERATION, f"Substring start {s_val} must be >= 1", node)
                        return None
                    if e_val is not None and e_val > maxlen:
                        self._error(SemanticErrorKind.INVALID_OPERATION, f"Substring end {e_val} exceeds VARCHAR({maxlen})", node)
                        return None
                    if s_val is not None and e_val is not None:
                        length = max(0, e_val - s_val + 1)
                        return self._types.from_name('VARCHAR', length)
                    return declared
                if isinstance(declared, TextType):
                    # TEXT has no strict bounds
                    return declared
            except Exception:
                pass

            # Fallback
            return None
        
        self._error(
            SemanticErrorKind.INVALID_OPERATION,
            "Invalid assignment target",
            node
        )
        return None
    
    def _infer_type(self, expr) -> Optional[Type]:
        """Infer the type of an expression."""
        if expr is None:
            return None
        
        expr_type = type(expr).__name__
        
        if expr_type == "Number":
            # Check if it has a decimal point
            if isinstance(expr.value, float) or '.' in str(expr.value):
                return self._types.float
            return self._types.integer
        
        elif expr_type == "StringLiteral":
            length = len(expr.value) if hasattr(expr, 'value') else 1
            return self._types.char(length)
        
        elif expr_type == "Variable":
            sym = self._symbols.lookup(expr.name)
            if not sym:
                self._error(
                    SemanticErrorKind.UNDEFINED_VARIABLE,
                    f"Undefined variable '{expr.name}'",
                    expr,
                    expr.name
                )
                return None
            return sym.declared_type
        
        elif expr_type == "ArrayAccess":
            # Parser's ArrayAccess has `base` (an expression) and `index`.
            base = getattr(expr, 'base', None)
            # Resolve base variable name if possible
            base_name = None
            if base and type(base).__name__ == 'Variable':
                base_name = base.name
            elif base and type(base).__name__ == 'FieldAccess':
                # For field accesses like r.field, base is handled in FieldAccess logic
                # but for arrays of records we can still attempt to resolve the root variable
                # by walking to the leftmost Variable.
                cur = base
                while cur and type(cur).__name__ in ('FieldAccess', 'ArrayAccess'):
                    cur = getattr(cur, 'base', None)
                if cur and type(cur).__name__ == 'Variable':
                    base_name = cur.name

            if not base_name:
                self._error(
                    SemanticErrorKind.UNDEFINED_VARIABLE,
                    "Undefined array base",
                    expr,
                )
                return None

            sym = self._symbols.lookup(base_name)
            if not sym:
                self._error(
                    SemanticErrorKind.UNDEFINED_VARIABLE,
                    f"Undefined array '{base_name}'",
                    expr,
                    base_name,
                )
                return None

            if not isinstance(sym, VariableSymbol) or not sym.is_array:
                self._error(
                    SemanticErrorKind.NOT_AN_ARRAY,
                    f"'{base_name}' is not an array",
                    expr,
                    base_name,
                )
                return None

            self._infer_type(expr.index)

            if isinstance(sym.declared_type, ArrayType):
                return sym.declared_type.element_type
            return self._types.integer

        elif expr_type == "SubstringAccess":
            # Substring: base[start,end] only valid for CHAR/VARCHAR/TEXT-like types
            base = getattr(expr, 'base', None)
            start = getattr(expr, 'start', None)
            end = getattr(expr, 'end', None)

            # resolve base variable
            base_name = None
            if base and type(base).__name__ == 'Variable':
                base_name = base.name
            elif base and type(base).__name__ == 'FieldAccess':
                cur = base
                while cur and type(cur).__name__ in ('FieldAccess', 'ArrayAccess', 'SubstringAccess'):
                    cur = getattr(cur, 'base', None)
                if cur and type(cur).__name__ == 'Variable':
                    base_name = cur.name

            if not base_name:
                self._error(
                    SemanticErrorKind.UNDEFINED_VARIABLE,
                    "Undefined substring base",
                    expr,
                )
                return None

            sym = self._symbols.lookup(base_name)
            if not sym:
                self._error(
                    SemanticErrorKind.UNDEFINED_VARIABLE,
                    f"Undefined base '{base_name}'",
                    expr,
                    base_name,
                )
                return None

            declared = getattr(sym, 'declared_type', None)
            # Validate index expressions types
            self._infer_type(start)
            self._infer_type(end)

            # If base is CHAR, return CHAR(length) if indices are literal integers
            try:
                from src.types.primitives import CharType, VarCharType
                if isinstance(declared, CharType):
                    if hasattr(start, 'value') and hasattr(end, 'value'):
                        s = int(start.value)
                        e = int(end.value)
                        length = max(0, min(e - s + 1, declared.char_length))
                        return self._types.char(length if length > 0 else 1)
                    return declared
                if isinstance(declared, VarCharType):
                    if hasattr(start, 'value') and hasattr(end, 'value'):
                        s = int(start.value)
                        e = int(end.value)
                        length = max(0, e - s + 1)
                        # result can be VARCHAR(length)
                        return self._types.from_name('VARCHAR', length)
                    # unknown slice -> VARCHAR up to declared max
                    return declared
            except Exception:
                pass

            # TEXT and other types: return TEXT
            try:
                from src.types.primitives import TextType
                if isinstance(declared, TextType):
                    return declared
            except Exception:
                pass

            # Fallback
            return None
        
        elif expr_type == "BinaryOp":
            left_type = self._infer_type(expr.left)
            right_type = self._infer_type(expr.right)
            
            op = expr.op if hasattr(expr, 'op') else expr.operator
            
            # Comparison operators always return boolean (INTEGER)
            if op in ('<', '>', '<=', '>=', '=', '==', '!=', '<>', 'AND', 'OR'):
                return self._types.integer
            
            # Arithmetic: promote to wider type
            if left_type and right_type:
                # If both are numeric, pick the wider/promotable type using coercion rules
                try:
                    if left_type.is_numeric() and right_type.is_numeric():
                        # If left can coerce to right, choose right; if right can coerce to left, choose left
                        if left_type.can_coerce_to(right_type):
                            return right_type
                        if right_type.can_coerce_to(left_type):
                            return left_type
                        # Fallback: prefer float-like or decimal
                        if left_type.kind == TypeKind.FLOAT or right_type.kind == TypeKind.FLOAT:
                            return self._types.float
                        if left_type.kind == TypeKind.DECIMAL or right_type.kind == TypeKind.DECIMAL:
                            # Prefer decimal when present
                            return left_type if left_type.kind == TypeKind.DECIMAL else right_type
                except Exception:
                    pass

            return left_type or right_type or self._types.integer
        
        elif expr_type == "UnaryOp":
            operand_type = self._infer_type(expr.operand)
            
            op = expr.op if hasattr(expr, 'op') else expr.operator
            if op in ('NOT', '!'):
                return self._types.integer
            if op == 'CLIPPED':
                # CLIPPED trims trailing spaces but type remains same kind
                return operand_type

            return operand_type
        
        elif expr_type == "FunctionCall":
            func_name = expr.function_name if hasattr(expr, 'function_name') else expr.name
            # Built-in functions handled without prior declaration
            try:
                nm = func_name.upper()
                if nm == 'LENGTH':
                    # ensure argument types are inferred
                    args = expr.arguments if hasattr(expr, 'arguments') else []
                    for arg in args or []:
                        self._infer_type(arg)
                    return self._types.integer
                if nm == 'ASCII':
                    args = expr.arguments if hasattr(expr, 'arguments') else []
                    for arg in args or []:
                        self._infer_type(arg)
                    return self._types.char(1)
            except Exception:
                pass

            func_sym = self._symbols.lookup(func_name)

            if not func_sym:
                self._error(
                    SemanticErrorKind.UNDEFINED_FUNCTION,
                    f"Undefined function '{func_name}'",
                    expr,
                    func_name
                )
                return None

            if not isinstance(func_sym, FunctionSymbol):
                self._error(
                    SemanticErrorKind.NOT_A_FUNCTION,
                    f"'{func_name}' is not a function",
                    expr,
                    func_name
                )
                return None

            # Check arguments
            args = expr.arguments if hasattr(expr, 'arguments') else []
            for arg in args or []:
                self._infer_type(arg)

            return func_sym.return_type
        
        elif expr_type == "Identifier":
            sym = self._symbols.lookup(expr.name)
            if not sym:
                self._error(
                    SemanticErrorKind.UNDEFINED_VARIABLE,
                    f"Undefined identifier '{expr.name}'",
                    expr,
                    expr.name
                )
                return None
            return sym.declared_type
        
        return None
    
    def _types_compatible(self, source: Type, target: Type) -> bool:
        """Check if source type can be assigned to target type."""
        if source == target:
            return True
        return source.can_coerce_to(target)
