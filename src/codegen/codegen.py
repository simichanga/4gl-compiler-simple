# src/codegen/codegen.py
"""
LLVM-based Code Generator for Informix 4GL

Uses LLVMlite to generate LLVM IR from AST.
Provides both JIT compilation and static compilation to object files.
"""

import llvmlite.ir as ir
import llvmlite.binding as llvm
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass

# Initialize LLVM targets
try:
    # In newer versions of llvmlite, initialization is automatic
    # But we still try to initialize for compatibility
    if hasattr(llvm, 'initialize'):
        llvm.initialize()
    if hasattr(llvm, 'initialize_native_target'):
        llvm.initialize_native_target()
    if hasattr(llvm, 'initialize_native_asmprinter'):
        llvm.initialize_native_asmprinter()
except Exception:
    pass  # If this fails, we'll fall back to generic settings

from parser.ast_nodes import (
    Program, MainBlock, FunctionDef, VariableDecl, 
    LetStatement, DisplayStatement, IfStatement, WhileStatement,
    ForStatement, ReturnStatement, CallStatement,
    BinaryOp, UnaryOp, Literal, Variable, FunctionCall
)

from src.logging_config import get_logger
from src.diagnostics import Diagnostic

logger = get_logger(__name__)


class SymbolTable:
    """Scoped symbol table for locals and globals.

    - `globals` holds module-level symbols
    - `locals_stack` is a list of dicts for nested local scopes
    - `var_types` maps name -> (type_name, size)
    """
    def __init__(self):
        self.globals: Dict[str, ir.Value] = {}
        self.locals_stack: List[Dict[str, ir.Value]] = []
        self.var_types: Dict[str, tuple] = {}

    @property
    def locals(self) -> Dict[str, ir.Value]:
        if not self.locals_stack:
            return {}
        return self.locals_stack[-1]

    def push_scope(self) -> None:
        self.locals_stack.append({})

    def pop_scope(self) -> None:
        if self.locals_stack:
            self.locals_stack.pop()

    def declare_local(self, name: str, ptr: ir.Value, type_name: str = None, size: Optional[int] = None) -> None:
        if not self.locals_stack:
            self.push_scope()
        self.locals_stack[-1][name] = ptr
        if type_name is not None:
            self.var_types[name] = (type_name, size)

    def declare_global(self, name: str, ptr: ir.Value, type_name: str = None, size: Optional[int] = None) -> None:
        self.globals[name] = ptr
        if type_name is not None:
            self.var_types[name] = (type_name, size)

    def find(self, name: str):
        # Look in current local scopes (top-down)
        for locals in reversed(self.locals_stack):
            if name in locals:
                return locals[name], self.var_types.get(name)
        # Then look in globals
        if name in self.globals:
            return self.globals[name], self.var_types.get(name)
        return None, self.var_types.get(name)


class CodeGenerator:
    """LLVM-based code generator for 4GL AST."""
    
    def __init__(self, module_name: str = "main"):
        # Create module and builder - no initialization needed in newer llvmlite
        self.module = ir.Module(module_name)
        
        # Set target triple and data layout
        try:
            target = llvm.Target.from_default_triple()
            target_machine = target.create_target_machine()
            self.module.triple = target_machine.triple
            self.module.data_layout = str(target_machine.target_data)
        except Exception:
            # Fallback to platform-specific settings
            import platform
            system = platform.system().lower()
            machine = platform.machine().lower()
            
            # Set appropriate target triple based on platform
            if system == 'windows' and machine in ('amd64', 'x86_64'):
                self.module.triple = "x86_64-pc-windows-msvc"
            elif system == 'linux' and machine in ('amd64', 'x86_64'):
                self.module.triple = "x86_64-unknown-linux-gnu"
            elif system == 'darwin' and machine in ('amd64', 'x86_64'):
                self.module.triple = "x86_64-apple-darwin"
            elif system == 'darwin' and 'arm' in machine:
                self.module.triple = "aarch64-apple-darwin"
            else:
                # Generic fallback
                self.module.triple = "unknown-unknown-unknown"
            
            # Standard data layout for x86_64
            self.module.data_layout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-f80:128-n8:16:32:64-S128"
        
        self.builder: Optional[ir.IRBuilder] = None
        
        # Symbol table abstraction (scoped locals + globals)
        self.symbols = SymbolTable()
        self.functions: Dict[str, ir.Function] = {}
        
        # Type mappings
        self.type_map: Dict[str, ir.Type] = {
            'INTEGER': ir.IntType(32),
            'SMALLINT': ir.IntType(16),
            'FLOAT': ir.DoubleType(),
            'CHAR': ir.IntType(8),
            'STRING': ir.PointerType(ir.IntType(8)),
            'DATE': ir.IntType(64),
            'VOID': ir.VoidType()
        }
        
        # Runtime function declarations
        self._declare_runtime_functions()
        
        # Add a flag to control runtime implementation inclusion
        self.include_runtime_impl = False
        # Diagnostics collected during code generation (non-fatal)
        self.diagnostics: List[Diagnostic] = []

    # ===== Helper methods to prevent duplicate terminators =====
    def _safe_ret(self, value: Optional[ir.Value] = None) -> None:
        """Emit a `ret` only if the current block is not already terminated."""
        if not self.builder:
            return
        if self.builder.block.is_terminated:
            return
        if value is None:
            self.builder.ret_void()
        else:
            self.builder.ret(value)

    def _safe_branch(self, target: ir.Block) -> None:
        """Emit a `branch` only if current block is not terminated."""
        if not self.builder:
            return
        if self.builder.block.is_terminated:
            return
        self.builder.branch(target)

    def _safe_cbranch(self, cond: ir.Value, t: ir.Block, f: ir.Block) -> None:
        """Emit a conditional branch only if current block not terminated."""
        if not self.builder:
            return
        if self.builder.block.is_terminated:
            return
        self.builder.cbranch(cond, t, f)
    
    def _declare_runtime_functions(self) -> None:
        """Declare essential runtime functions (printf, malloc, etc.)."""
        
        # printf declaration
        printf_type = ir.FunctionType(
            ir.IntType(32),
            [ir.PointerType(ir.IntType(8))],
            var_arg=True
        )
        self.printf = ir.Function(self.module, printf_type, 'printf')
        
        # malloc declaration
        malloc_type = ir.FunctionType(
            ir.PointerType(ir.IntType(8)),
            [ir.IntType(64)]
        )
        self.malloc = ir.Function(self.module, malloc_type, 'malloc')
        
        # free declaration
        free_type = ir.FunctionType(
            ir.VoidType(),
            [ir.PointerType(ir.IntType(8))]
        )
        self.free = ir.Function(self.module, free_type, 'free')

        # strcpy declaration for string assignment
        strcpy_type = ir.FunctionType(
            ir.PointerType(ir.IntType(8)),
            [ir.PointerType(ir.IntType(8)), ir.PointerType(ir.IntType(8))]
        )
        self.strcpy = ir.Function(self.module, strcpy_type, 'strcpy')
        
        # 4GL-specific runtime functions
        self._declare_4gl_runtime()
    
    def _declare_4gl_runtime(self) -> None:
        """Declare 4GL-specific runtime support functions."""
        
        # display_integer(i32) -> void
        display_int_type = ir.FunctionType(
            ir.VoidType(),
            [ir.IntType(32)]
        )
        self.display_int = ir.Function(self.module, display_int_type, 'display_integer')
        
        # display_float(double) -> void
        display_float_type = ir.FunctionType(
            ir.VoidType(),
            [ir.DoubleType()]
        )
        self.display_float = ir.Function(self.module, display_float_type, 'display_float')
        
        # display_string(i8*) -> void
        display_str_type = ir.FunctionType(
            ir.VoidType(),
            [ir.PointerType(ir.IntType(8))]
        )
        self.display_str = ir.Function(self.module, display_str_type, 'display_string')
        
        # newline() -> void
        newline_type = ir.FunctionType(ir.VoidType(), [])
        self.newline = ir.Function(self.module, newline_type, 'newline')

    def _store_value(self, ptr: ir.Value, value: ir.Value) -> None:
        """Store `value` into memory pointed by `ptr` with type-safety checks.

        Performs necessary casts (zext/trunc/bitcast) when safe, or raises
        TypeError when the store would be unsafe.
        """
        # ptr must be a pointer
        if not isinstance(ptr.type, ir.PointerType):
            raise TypeError(f"cannot store to non-pointer target: {ptr.type}")

        dest_pointee = ptr.type.pointee

        # Direct match
        if dest_pointee == getattr(value, 'type', None):
            self.builder.store(value, ptr)
            return

        # Integer width mismatch: allow zext or trunc
        if isinstance(dest_pointee, ir.IntType) and isinstance(getattr(value, 'type', None), ir.IntType):
            dest_w = dest_pointee.width
            src_w = value.type.width
            if src_w < dest_w:
                casted = self.builder.zext(value, dest_pointee)
                self.builder.store(casted, ptr)
                return
            elif src_w > dest_w:
                casted = self.builder.trunc(value, dest_pointee)
                self.builder.store(casted, ptr)
                return

        # Pointer to i8 storage (i8*), bitcast value if it's a pointer to other type
        if isinstance(dest_pointee, ir.PointerType) and isinstance(value.type, ir.PointerType):
            # allow storing i8* into i8** etc., ensure pointee matches
            if dest_pointee == value.type:
                self.builder.store(value, ptr)
                return
            # Try bitcast value to the destination pointee type
            try:
                casted = self.builder.bitcast(value, dest_pointee)
                self.builder.store(casted, ptr)
                return
            except Exception:
                pass

        # If destination is an array type (e.g., [N x i8]) we should not store aggregate directly
        if getattr(dest_pointee, '__class__', None).__name__ == 'ArrayType':
            raise TypeError(f"direct store to array type not supported: {ptr.type}")

        # Last resort: if value is a constant integer and dest is integer, coerce
        if isinstance(dest_pointee, ir.IntType) and isinstance(value, ir.Constant) and isinstance(value.type, ir.IntType):
            src_w = value.type.width
            dest_w = dest_pointee.width
            val = value.constant
            # Truncate or mask to dest width
            if src_w > dest_w:
                mask = (1 << dest_w) - 1
                new_val = val & mask
                self.builder.store(ir.Constant(dest_pointee, new_val), ptr)
                return
            else:
                self.builder.store(ir.Constant(dest_pointee, val), ptr)
                return

        # Not safe to store
        raise TypeError(f"cannot store value of type {getattr(value,'type',None)} into {ptr.type}")
    
    def generate_code(self, program: Program) -> ir.Module:
        """Generate LLVM IR for the entire program."""
        
        # Generate all function definitions first
        for definition in program.definitions:
            if isinstance(definition, FunctionDef):
                self._generate_function_def(definition)
        
        # Generate main block
        if program.main:
            self._generate_main_block(program.main)
        
        # Optionally include runtime implementations for standalone testing
        if self.include_runtime_impl:
            self._implement_runtime_functions()
        
        return self.module
    
    def _generate_main_block(self, main_block: MainBlock) -> None:
        """Generate main function from MAIN block."""
        
        # Create main function
        main_type = ir.FunctionType(ir.IntType(32), [])
        main_func = ir.Function(self.module, main_type, "main")
        
        # Create entry block
        entry_block = main_func.append_basic_block("entry")
        self.builder = ir.IRBuilder(entry_block)
        
        # Allocate space for local variables (scoped)
        self.symbols.push_scope()
        for local_var in main_block.locals:
            self._allocate_variable(local_var)
        
        # Generate main body
        for statement in main_block.body:
            self._generate_statement(statement)
        
        # Return 0 (success)
        self._safe_ret(ir.Constant(ir.IntType(32), 0))
        # Pop main scope
        self.symbols.pop_scope()
    
    def _generate_function_def(self, func_def: FunctionDef) -> None:
        """Generate LLVM function from function definition."""
        
        # Resolve parameter types from any local DEFINEs (parser may not
        # always merge them). Build a name->(type,size) map from locals.
        local_type_map = {v.name: (v.type_name, v.size) for v in func_def.locals}

        for p in func_def.params:
            if not p.type_name and p.name in local_type_map:
                p.type_name, p.size = local_type_map[p.name]

        # Map parameter types for function signature. Use i8* for CHAR arrays
        # because LLVM function parameters can't be array types directly.
        param_types = []
        for param in func_def.params:
            if param.type_name == 'CHAR' and param.size:
                llvm_type = ir.PointerType(ir.IntType(8))
            else:
                llvm_type = self._get_llvm_type(param.type_name, param.size)
            param_types.append(llvm_type)

        # Determine return type by searching for a RETURN expression anywhere
        # in the function body (recursively). If found, infer the type.
        def _find_return_expr(stmts):
            for s in stmts:
                if isinstance(s, ReturnStatement) and s.expression is not None:
                    return s.expression
                # Recurse into compound statements
                if isinstance(s, IfStatement):
                    r = _find_return_expr(s.then_body)
                    if r:
                        return r
                    if s.else_body:
                        r = _find_return_expr(s.else_body)
                        if r:
                            return r
                if isinstance(s, WhileStatement) or isinstance(s, ForStatement):
                    r = _find_return_expr(s.body)
                    if r:
                        return r
            return None

        ret_expr = _find_return_expr(func_def.body)

        # Infer function return type from RETURN expressions when possible
        return_type = ir.VoidType()
        if ret_expr is not None:

            inferred = None
            if ret_expr is not None:
                # If returning a variable, consult params and locals for its declared type
                if isinstance(ret_expr, Variable):
                    for v in func_def.params + func_def.locals:
                        if v.name == ret_expr.name:
                            inferred = (v.type_name, v.size)
                            break
                # If returning a literal, use literal's type_name
                elif isinstance(ret_expr, Literal):
                    inferred = (ret_expr.type_name, None)

            if inferred:
                tname, tsize = inferred
                if tname == 'CHAR':
                    # Standardize on returning a heap-allocated i8* for CHAR
                    return_type = ir.PointerType(ir.IntType(8))
                else:
                    # Map other types via _get_llvm_type
                    llvm_t = self._get_llvm_type(tname, tsize)
                    return_type = llvm_t
            else:
                # Fallback to 32-bit integer
                return_type = ir.IntType(32)

        # Create function
        func_type = ir.FunctionType(return_type, param_types)
        function = ir.Function(self.module, func_type, func_def.name)
        self.functions[func_def.name] = function

        # Create entry block
        entry_block = function.append_basic_block("entry")
        self.builder = ir.IRBuilder(entry_block)

        # Remember current function return type for nested generators
        self.current_function_return_type = return_type

        # Create a new local scope for this function
        self.symbols.push_scope()
        for i, (param, arg) in enumerate(zip(func_def.params, function.args)):
            if param.type_name == 'CHAR' and param.size:
                # allocate an i8* local and store the incoming pointer
                ptr_type = ir.PointerType(ir.IntType(8))
                param_ptr = self.builder.alloca(ptr_type, name=param.name)
                self._declare_local(param.name, param_ptr, param.type_name, param.size)
                self._store_value(param_ptr, arg)
            else:
                param_var = self._allocate_variable(param)
                self._store_value(param_var, arg)
                self._declare_local(param.name, param_var, param.type_name, param.size)

        # Allocate remaining local variables
        for local_var in func_def.locals:
            # avoid re-allocating parameters handled above
            existing_ptr, _ = self.symbols.find(local_var.name)
            if existing_ptr is not None:
                continue
            self._allocate_variable(local_var)

        # Generate function body
        for statement in func_def.body:
            self._generate_statement(statement)

        # Add return if not present
        if not self.builder.block.is_terminated:
            if isinstance(return_type, ir.VoidType):
                self._safe_ret(None)
            else:
                # Return zero or null for non-void returns
                if isinstance(return_type, ir.PointerType):
                    null_ptr = ir.Constant(return_type, None)
                    self._safe_ret(null_ptr)
                else:
                    self._safe_ret(ir.Constant(return_type, 0))

        # Clear current function return type
        self.current_function_return_type = None
        # Pop function scope
        self.symbols.pop_scope()
    
    def _generate_statement(self, statement) -> None:
        """Generate code for a statement."""
        
        if isinstance(statement, LetStatement):
            self._generate_let_statement(statement)
        elif isinstance(statement, DisplayStatement):
            self._generate_display_statement(statement)
        elif isinstance(statement, IfStatement):
            self._generate_if_statement(statement)
        elif isinstance(statement, WhileStatement):
            self._generate_while_statement(statement)
        elif isinstance(statement, ForStatement):
            self._generate_for_statement(statement)
        elif isinstance(statement, ReturnStatement):
            self._generate_return_statement(statement)
        elif isinstance(statement, CallStatement):
            self._generate_call_statement(statement)
        else:
            raise NotImplementedError(f"Statement type {type(statement)} not implemented")
    
    def _generate_let_statement(self, stmt: LetStatement) -> None:
        """Generate code for LET statement (variable assignment)."""
        
        # Evaluate the expression
        value = self._generate_expression(stmt.expression)
        
        # Get or create the variable (use symbol-table helper)
        var_ptr, var_info = self._find_variable(stmt.variable)
        if var_ptr is None:
            # Create a global variable (fallback) and record diagnostic
            msg = f"Implicit global created for assignment to: {stmt.variable}"
            if not any(d.message == msg for d in self.diagnostics):
                diag = Diagnostic('WARNING', msg, metadata={"event": "implicit_global_created", "variable": stmt.variable})
                self.diagnostics.append(diag)
                try:
                    logger.warning(msg, extra={"diagnostic": diag.to_dict()})
                except Exception:
                    pass
            var_ptr = ir.GlobalVariable(
                self.module,
                ir.IntType(32),
                stmt.variable
            )
            var_ptr.initializer = ir.Constant(ir.IntType(32), 0)
            self._declare_global(stmt.variable, var_ptr, 'INTEGER', None)
        
        # Store the value
        # Heuristic: if the destination is an array alloca (CHAR array), handle
        # pointer copy (strcpy) or integer->char conversion into element 0.
        try:
            pointee = getattr(var_ptr.type, 'pointee', None)
            is_array = pointee is not None and getattr(pointee, '__class__', None) and pointee.__class__.__name__ == 'ArrayType'
        except Exception:
            is_array = False

        if is_array:
            # If RHS is a pointer (string/char*), use strcpy
            if isinstance(value.type, ir.PointerType):
                dest_ptr = self.builder.bitcast(var_ptr, ir.PointerType(ir.IntType(8)))
                self.builder.call(self.strcpy, [dest_ptr, value])
                return
            # If RHS is integer-like, truncate to i8 and store into first element
            if hasattr(value.type, 'width'):
                trunc_val = self.builder.trunc(value, ir.IntType(8))
                elem_ptr = self.builder.gep(var_ptr, [ir.Constant(ir.IntType(32), 0), ir.Constant(ir.IntType(32), 0)])
                self._store_value(elem_ptr, trunc_val)
                return

        # Fallback: if the declared type says it's CHAR, handle similarly
        if var_info is not None:
            var_type, var_size = var_info
            if var_type == 'CHAR' and var_size:
                if isinstance(value.type, ir.PointerType):
                    dest_ptr = self.builder.bitcast(var_ptr, ir.PointerType(ir.IntType(8)))
                    self.builder.call(self.strcpy, [dest_ptr, value])
                    return
                if hasattr(value.type, 'width'):
                    trunc_val = self.builder.trunc(value, ir.IntType(8))
                    elem_ptr = self.builder.gep(var_ptr, [ir.Constant(ir.IntType(32), 0), ir.Constant(ir.IntType(32), 0)])
                    self._store_value(elem_ptr, trunc_val)
                    return

        # Default store using type-safe helper
        self._store_value(var_ptr, value)
    
    def _generate_display_statement(self, stmt: DisplayStatement) -> None:
        """Generate code for DISPLAY statement."""
        
        for expr in stmt.expressions:
            value = self._generate_expression(expr)
            self._generate_display_value(value, expr)
        
        # Add newline after display
        self.builder.call(self.newline, [])
    
    def _generate_display_value(self, value: ir.Value, expr) -> None:
        """Generate code to display a value using appropriate runtime function."""
        
        if isinstance(expr, Literal):
            if expr.type_name == "INTEGER":
                self.builder.call(self.display_int, [value])
            elif expr.type_name == "FLOAT":
                self.builder.call(self.display_float, [value])
            elif expr.type_name == "STRING":
                # Create global string constant
                str_val = expr.value.strip('"\'')  # Remove quotes
                const_str = ir.Constant(
                    ir.ArrayType(ir.IntType(8), len(str_val) + 1),
                    bytearray(str_val.encode('utf-8') + b'\x00')
                )
                global_str = ir.GlobalVariable(
                    self.module, 
                    const_str.type, 
                    f"str.{hash(str_val)}"
                )
                global_str.linkage = 'internal'
                global_str.global_constant = True
                global_str.initializer = const_str
                
                # Get pointer to string
                str_ptr = self.builder.bitcast(global_str, ir.PointerType(ir.IntType(8)))
                self.builder.call(self.display_str, [str_ptr])
        else:
            # For variables, we need to determine type at runtime
            # For prototyping, assume integer
            self.builder.call(self.display_int, [value])
    
    def _generate_if_statement(self, stmt: IfStatement) -> None:
        """Generate code for IF statement."""
        
        # Evaluate condition
        cond_value = self._generate_expression(stmt.condition)
        
        # Create basic blocks
        then_block = self.builder.append_basic_block("then")
        else_block = self.builder.append_basic_block("else")
        merge_block = self.builder.append_basic_block("ifmerge")
        
        # Branch based on condition
        self._safe_cbranch(cond_value, then_block, else_block)
        
        # Generate then block
        self.builder.position_at_end(then_block)
        for then_stmt in stmt.then_body:
            self._generate_statement(then_stmt)
        self._safe_branch(merge_block)
        
        # Generate else block
        self.builder.position_at_end(else_block)
        if stmt.else_body:
            for else_stmt in stmt.else_body:
                self._generate_statement(else_stmt)
        self._safe_branch(merge_block)
        
        # Continue from merge block
        self.builder.position_at_end(merge_block)
    
    def _generate_while_statement(self, stmt: WhileStatement) -> None:
        """Generate code for WHILE statement."""
        
        # Create basic blocks
        cond_block = self.builder.append_basic_block("while_cond")
        body_block = self.builder.append_basic_block("while_body")
        exit_block = self.builder.append_basic_block("while_exit")
        
        # Branch to condition block
        self._safe_branch(cond_block)
        
        # Condition block
        self.builder.position_at_end(cond_block)
        cond_value = self._generate_expression(stmt.condition)
        self._safe_cbranch(cond_value, body_block, exit_block)
        
        # Body block
        self.builder.position_at_end(body_block)
        for body_stmt in stmt.body:
            self._generate_statement(body_stmt)
        self._safe_branch(cond_block)  # Loop back to condition
        
        # Exit block
        self.builder.position_at_end(exit_block)
    
    def _generate_for_statement(self, stmt: ForStatement) -> None:
        """Generate code for FOR statement."""
        
        # Allocate loop variable if not exists (use symbol-table helper)
        var_ptr, _ = self._find_variable(stmt.variable)
        if var_ptr is None:
            var_ptr = self._allocate_variable(VariableDecl(stmt.variable, "INTEGER"))
        
        # Evaluate start and end values
        start_val = self._generate_expression(stmt.start)
        end_val = self._generate_expression(stmt.end)
        
        # Store start value (type-safe)
        self._store_value(var_ptr, start_val)
        
        # Create basic blocks
        cond_block = self.builder.append_basic_block("for_cond")
        body_block = self.builder.append_basic_block("for_body")
        inc_block = self.builder.append_basic_block("for_inc")
        exit_block = self.builder.append_basic_block("for_exit")
        
        # Branch to condition block
        self._safe_branch(cond_block)
        
        # Condition block
        self.builder.position_at_end(cond_block)
        current_val = self.builder.load(var_ptr)
        cond_value = self.builder.icmp_signed('<=', current_val, end_val)
        self._safe_cbranch(cond_value, body_block, exit_block)
        
        # Body block
        self.builder.position_at_end(body_block)
        for body_stmt in stmt.body:
            self._generate_statement(body_stmt)
        self._safe_branch(inc_block)
        
        # Increment block
        self.builder.position_at_end(inc_block)
        current_val = self.builder.load(var_ptr)
        next_val = self.builder.add(current_val, ir.Constant(ir.IntType(32), 1))
        self._store_value(var_ptr, next_val)
        self._safe_branch(cond_block)
        
        # Exit block
        self.builder.position_at_end(exit_block)
    
    def _generate_return_statement(self, stmt: ReturnStatement) -> None:
        """Generate code for RETURN statement."""
        
        if stmt.expression:
            # If returning a CHAR local/array, always copy to heap and return i8*
            if isinstance(stmt.expression, Variable):
                name = stmt.expression.name
                ptr, info = self._find_variable(name)
                if info is not None:
                    var_type, var_size = info
                    if var_type == 'CHAR' and var_size:
                        # get source pointer
                        src_ptr = None
                        if ptr is not None:
                            try:
                                pointee = getattr(ptr.type, 'pointee', None)
                            except Exception:
                                pointee = None

                            if pointee is not None and getattr(pointee, '__class__', None).__name__ == 'ArrayType':
                                src_ptr = self.builder.bitcast(ptr, ir.PointerType(ir.IntType(8)))
                            else:
                                # For pointer-to-pointer or globals, load to get i8*
                                src_ptr = self.builder.load(ptr)

                        if src_ptr is not None:
                            size_int = int(var_size) if isinstance(var_size, str) else var_size
                            total = self.builder.add(ir.Constant(ir.IntType(64), size_int), ir.Constant(ir.IntType(64), 1))
                            heap_ptr = self.builder.call(self.malloc, [total])
                            heap_i8 = self.builder.bitcast(heap_ptr, ir.PointerType(ir.IntType(8)))
                            self.builder.call(self.strcpy, [heap_i8, src_ptr])
                            self._safe_ret(heap_i8)
                            return

            # Fallback: normal return
            ret_value = self._generate_expression(stmt.expression)

            # If we ended up with an aggregate (array) value for a CHAR
            # local, convert to an i8* by copying to the heap and returning
            # the heap pointer (safe across returns).
            if isinstance(stmt.expression, Variable):
                name = stmt.expression.name
                ptr, info = self._find_variable(name)
                if info is not None:
                    var_type, var_size = info
                    if var_type == 'CHAR' and var_size:
                        # If ret_value is an aggregate array, do heap copy
                        try:
                            is_agg = getattr(ret_value.type, '__class__', None).__name__ == 'ArrayType'
                        except Exception:
                            is_agg = False

                        if is_agg:
                            # get source pointer from declaration
                            src_ptr = None
                            if ptr is not None:
                                src_ptr = self.builder.bitcast(ptr, ir.PointerType(ir.IntType(8)))

                            if src_ptr is not None:
                                size_int = int(var_size) if isinstance(var_size, str) else var_size
                                total = self.builder.add(ir.Constant(ir.IntType(64), size_int), ir.Constant(ir.IntType(64), 1))
                                heap_ptr = self.builder.call(self.malloc, [total])
                                heap_i8 = self.builder.bitcast(heap_ptr, ir.PointerType(ir.IntType(8)))
                                self.builder.call(self.strcpy, [heap_i8, src_ptr])
                                self._safe_ret(heap_i8)
                                return

            # If the current function was declared as void, do not emit
            # a non-void `ret` — emit `ret void` instead to keep the
            # function signature consistent and avoid invalid IR.
            if hasattr(self, 'current_function_return_type') and isinstance(self.current_function_return_type, ir.VoidType):
                self._safe_ret(None)
                return

            self._safe_ret(ret_value)
        else:
            self._safe_ret(None)
    
    def _generate_call_statement(self, stmt: CallStatement) -> None:
        """Generate code for CALL statement."""
        
        self._generate_function_call(stmt.function, stmt.arguments)
    
    def _generate_expression(self, expr) -> ir.Value:
        """Generate code for an expression and return the value."""
        
        if isinstance(expr, BinaryOp):
            return self._generate_binary_op(expr)
        elif isinstance(expr, UnaryOp):
            return self._generate_unary_op(expr)
        elif isinstance(expr, Literal):
            return self._generate_literal(expr)
        elif isinstance(expr, Variable):
            return self._generate_variable_access(expr)
        elif isinstance(expr, FunctionCall):
            return self._generate_function_call(expr.name, expr.arguments)
        else:
            raise NotImplementedError(f"Expression type {type(expr)} not implemented")
    
    def _generate_binary_op(self, expr: BinaryOp) -> ir.Value:
        """Generate code for binary operation."""
        
        left = self._generate_expression(expr.left)
        right = self._generate_expression(expr.right)
        
        # Normalize operator (strip whitespace) and assume integer operations
        op = expr.operator.strip()
        if op in ['+', '-', '*', '/']:
            if op == '+':
                return self.builder.add(left, right)
            elif op == '-':
                return self.builder.sub(left, right)
            elif op == '*':
                return self.builder.mul(left, right)
            elif op == '/':
                return self.builder.sdiv(left, right)

        if op in ['<', '>', '<=', '>=', '==', '<>']:
            # If one side is a pointer to i8 (CHAR) and the other is integer,
            # load the first element of the char pointer and compare as integers.
            try:
                ltype = getattr(left, 'type', None)
                rtype = getattr(right, 'type', None)
            except Exception:
                ltype = rtype = None

            # Helper to load from i8* to an i32 for comparison
            def _load_char_as_int(ptr_val):
                # load i8 from pointer and zext to i32
                loaded = self.builder.load(ptr_val)
                return self.builder.zext(loaded, ir.IntType(32))

            # Normalize mismatched pointer/int comparisons
            if getattr(ltype, 'pointee', None) is not None and getattr(getattr(ltype, 'pointee'), 'width', None) == 8 and isinstance(rtype, ir.IntType):
                left = _load_char_as_int(left)
                right = self.builder.zext(right, ir.IntType(32)) if getattr(right, 'width', None) != 32 else right
            elif getattr(rtype, 'pointee', None) is not None and getattr(getattr(rtype, 'pointee'), 'width', None) == 8 and isinstance(ltype, ir.IntType):
                right = _load_char_as_int(right)
                left = self.builder.zext(left, ir.IntType(32)) if getattr(left, 'width', None) != 32 else left

            op_map = {
                '<': '<', '>': '>', '<=': '<=', '>=': '>=',
                '==': '==', '<>': '!='
            }
            key = op
            if key not in op_map:
                raise NotImplementedError(f"Comparison operator {expr.operator!r} not supported")
            return self.builder.icmp_signed(op_map[key], left, right)
        elif op in ['AND', 'OR']:
            # Convert to i1 for logical operations
            left_bool = self.builder.icmp_signed('!=', left, ir.Constant(ir.IntType(32), 0))
            right_bool = self.builder.icmp_signed('!=', right, ir.Constant(ir.IntType(32), 0))
            
            if expr.operator == 'AND':
                result = self.builder.and_(left_bool, right_bool)
            else:  # OR
                result = self.builder.or_(left_bool, right_bool)
            
            # Convert back to i32
            return self.builder.zext(result, ir.IntType(32))
        
        raise NotImplementedError(f"Binary operator {expr.operator} not implemented")
    
    def _generate_unary_op(self, expr: UnaryOp) -> ir.Value:
        """Generate code for unary operation."""
        
        operand = self._generate_expression(expr.operand)
        
        if expr.operator == '-':
            return self.builder.neg(operand)
        elif expr.operator == 'NOT':
            # Convert to boolean, negate, convert back
            bool_val = self.builder.icmp_signed('!=', operand, ir.Constant(ir.IntType(32), 0))
            not_val = self.builder.not_(bool_val)
            return self.builder.zext(not_val, ir.IntType(32))
        elif expr.operator == '+':
            return operand  # Unary plus is a no-op
        
        raise NotImplementedError(f"Unary operator {expr.operator} not implemented")
    
    def _generate_literal(self, expr: Literal) -> ir.Value:
        """Generate code for literal value."""
        
        if expr.type_name == "INTEGER":
            return ir.Constant(ir.IntType(32), int(expr.value))
        elif expr.type_name == "FLOAT":
            return ir.Constant(ir.DoubleType(), float(expr.value))
        elif expr.type_name == "STRING":
            # For now, return string length as integer
            str_content = expr.value.strip('"\'')
            return ir.Constant(ir.IntType(32), len(str_content))
        else:
            # Default to integer 0
            return ir.Constant(ir.IntType(32), 0)
    
    def _generate_variable_access(self, expr: Variable) -> ir.Value:
        """Generate code for variable access."""
        # Use symbol-table helper to resolve declaration and pointer
        var_ptr, var_info = self._find_variable(expr.name)

        if var_info is not None:
            var_type, var_size = var_info
            if var_type == 'CHAR' and var_size:
                if var_ptr is not None:
                    try:
                        pointee = getattr(var_ptr.type, 'pointee', None)
                    except Exception:
                        pointee = None

                    # If this alloca points to an ArrayType (e.g., [N x i8]*),
                    # return a bitcast to i8* (pointer to first element).
                    if pointee is not None and getattr(pointee, '__class__', None).__name__ == 'ArrayType':
                        return self.builder.bitcast(var_ptr, ir.PointerType(ir.IntType(8)))
                    # If this is a pointer-to-pointer (i8**), load to get i8*
                    if pointee is not None and getattr(pointee, '__class__', None).__name__ == 'PointerType':
                        loaded = self.builder.load(var_ptr)
                        return loaded

        # Fallback: normal load for non-CHAR or unknown variables
        if var_ptr is not None:
            return self.builder.load(var_ptr)

        # Undefined variable - return 0 for prototyping
        return ir.Constant(ir.IntType(32), 0)
    
    def _generate_function_call(self, func_name: str, arguments: List) -> ir.Value:
        """Generate code for function call."""
        
        if func_name in self.functions:
            func = self.functions[func_name]
            arg_values = [self._generate_expression(arg) for arg in arguments]
            return self.builder.call(func, arg_values)
        else:
            # Call to undefined function - for prototyping, return 0
            return ir.Constant(ir.IntType(32), 0)
    
    def _allocate_variable(self, var_decl: VariableDecl) -> ir.Value:
        """Allocate memory for a variable."""
        
        llvm_type = self._get_llvm_type(var_decl.type_name, var_decl.size)
        ptr = self.builder.alloca(llvm_type, name=var_decl.name)
        self._declare_local(var_decl.name, ptr, var_decl.type_name, var_decl.size)
        
        # Initialize with default value
        try:
            is_array = hasattr(llvm_type, 'element') or getattr(llvm_type, '__class__', None).__name__ == 'ArrayType'
        except Exception:
            is_array = False

        if is_array:
            # initialize array with null bytes; var_decl.size may be string
            size = int(var_decl.size) if isinstance(var_decl.size, str) else var_decl.size
            init_val = ir.Constant(llvm_type, bytearray(b'\x00' * size))
        elif var_decl.type_name in ['INTEGER', 'SMALLINT']:
            init_val = ir.Constant(llvm_type, 0)
        elif var_decl.type_name == 'FLOAT':
            init_val = ir.Constant(llvm_type, 0.0)
        elif var_decl.type_name == 'CHAR':
            init_val = ir.Constant(llvm_type, 0)
        else:
            init_val = ir.Constant(llvm_type, 0)

        # Use type-safe store helper
        try:
            self._store_value(ptr, init_val)
        except Exception:
            # As a last resort, perform the direct store (preserve previous behavior)
            self.builder.store(init_val, ptr)
        # Record variable type/size for codegen helpers
        # variable_types already recorded by _declare_local above
        return ptr
    
    def _get_llvm_type(self, type_name: str, size: Optional[int] = None) -> ir.Type:
        """Map 4GL type to LLVM type."""
        
        if type_name in self.type_map:
            base_type = self.type_map[type_name]
            if type_name == 'CHAR' and size:
                int_size = int(size) if isinstance(size, str) else size
                return ir.ArrayType(base_type, int_size)
            return base_type
        
        # Default to i32 for unknown types
        return ir.IntType(32)

    # ===== Symbol table helpers =====
    def _find_variable(self, name: str):
        """Return (ptr, (type_name, size)) for a variable name, or (None, None)."""
        # Prefer SymbolTable.lookup
        try:
            ptr, vt = self.symbols.find(name)
        except Exception:
            ptr = None
            vt = None

        # Record diagnostic for undefined variable usage (non-fatal)
        if ptr is None and vt is None:
            msg = f"Undefined variable used: {name}"
            if not any(d.message == msg for d in self.diagnostics):
                diag = Diagnostic('WARNING', msg, metadata={"event": "undefined_variable", "variable": name})
                self.diagnostics.append(diag)
                try:
                    logger.warning(msg, extra={"diagnostic": diag.to_dict()})
                except Exception:
                    pass

        return ptr, vt

    def get_diagnostics(self) -> List[str]:
        """Return diagnostics collected during code generation."""
        # Return serializable dicts for external consumers
        return [d.to_dict() for d in self.diagnostics]

    def _declare_local(self, name: str, ptr: ir.Value, type_name: str = None, size: Optional[int] = None):
        """Register a local variable pointer and its declared type/size."""
        # Delegate to SymbolTable for scoped locals
        self.symbols.declare_local(name, ptr, type_name, size)

    def _declare_global(self, name: str, ptr: ir.GlobalVariable, type_name: str = None, size: Optional[int] = None):
        """Register a global variable and its declared type/size."""
        # Delegate to SymbolTable for globals
        self.symbols.declare_global(name, ptr, type_name, size)
    
    def _implement_runtime_functions(self) -> None:
        """Implement runtime functions for standalone testing."""
        
        # Implement display_string function
        display_str_impl = self.module.get_global('display_string')
        if display_str_impl.is_declaration:
            block = display_str_impl.append_basic_block('entry')
            builder = ir.IRBuilder(block)
            
            # Get the string parameter
            str_ptr = display_str_impl.args[0]
            
            # Call printf with "%s" format string
            fmt_str = ir.Constant(
                ir.ArrayType(ir.IntType(8), 3),
                bytearray(b'%s\00')
            )
            fmt_global = ir.GlobalVariable(self.module, fmt_str.type, name="fmt_str")
            fmt_global.linkage = 'internal'
            fmt_global.global_constant = True
            fmt_global.initializer = fmt_str
            
            fmt_ptr = builder.bitcast(fmt_global, ir.PointerType(ir.IntType(8)))
            builder.call(self.printf, [fmt_ptr, str_ptr])
            builder.ret_void()
        
        # Implement newline function
        newline_impl = self.module.get_global('newline')
        if newline_impl.is_declaration:
            block = newline_impl.append_basic_block('entry')
            builder = ir.IRBuilder(block)
            
            # Call printf with "\n" format string
            fmt_str = ir.Constant(
                ir.ArrayType(ir.IntType(8), 2),
                bytearray(b'\n\00')
            )
            fmt_global = ir.GlobalVariable(self.module, fmt_str.type, name="fmt_newline")
            fmt_global.linkage = 'internal'
            fmt_global.global_constant = True
            fmt_global.initializer = fmt_str
            
            fmt_ptr = builder.bitcast(fmt_global, ir.PointerType(ir.IntType(8)))
            builder.call(self.printf, [fmt_ptr])
            builder.ret_void()

class CompilationEngine:
    """Handles the complete compilation pipeline from source to executable."""
    
    def __init__(self):
        # Initialize LLVM targets
        try:
            # In newer versions of llvmlite, initialization is automatic
            # But we still try to initialize for compatibility
            if hasattr(llvm, 'initialize'):
                llvm.initialize()
            if hasattr(llvm, 'initialize_native_target'):
                llvm.initialize_native_target()
            if hasattr(llvm, 'initialize_native_asmprinter'):
                llvm.initialize_native_asmprinter()
        except Exception:
            pass  # If this fails, we'll fall back to generic settings
        
        self.target_machine = None
        self._setup_target()
    
    def _setup_target(self) -> None:
        """Setup LLVM target machine."""
        try:
            target = llvm.Target.from_default_triple()
            self.target_machine = target.create_target_machine()
        except Exception as e:
            print(f"Warning: Could not setup target machine: {e}")
            print("Falling back to basic IR generation without native target")
            self.target_machine = None
    
    def compile_to_object(self, ir_string: str, output_file: str) -> None:
        """Compile LLVM IR to object file."""
        try:
            if self.target_machine is None:
                raise RuntimeError("No target machine available")
                
            # Parse IR
            mod = llvm.parse_assembly(ir_string)
            mod.verify()
            
            # Optimize
            pmb = llvm.create_pass_manager_builder()
            pmb.opt_level = 2
            pm = llvm.create_module_pass_manager()
            pmb.populate(pm)
            pm.run(mod)
            
            # Generate object code
            obj_data = self.target_machine.emit_object(mod)
            
            with open(output_file, 'wb') as f:
                f.write(obj_data)
                
            print(f"✅ Object file generated: {output_file}")
                
        except Exception as e:
            print(f"❌ Error compiling to object: {e}")
            print("Falling back to LLVM IR only")
            # Fallback: write IR file instead
            ir_file = output_file.replace('.o', '.ll')
            with open(ir_file, 'w') as f:
                f.write(ir_string)
            print(f"📄 LLVM IR written to: {ir_file}")
            raise
    
    def compile_to_executable(self, ir_string: str, output_file: str, build_type: str = 'debug') -> None:
        """
        Compile LLVM IR to executable.
        
        Args:
            ir_string: LLVM IR code
            output_file: Output executable path  
            build_type: Build type ('debug' or 'release') - now accepts this parameter
        """
        from runtime.build import RuntimeBuilder
        import subprocess
        from pathlib import Path
        
        try:
            # Step 1: Get runtime
            builder = RuntimeBuilder()
            runtime_obj = builder.compile_runtime()
            
            # Step 2: Save IR to temporary file
            temp_ir = Path(output_file).with_suffix('.temp.ll')
            with open(temp_ir, 'w') as f:
                f.write(ir_string)
            
            # Step 3: Use GCC to compile LLVM IR + runtime
            cmd = ['gcc', str(temp_ir), str(runtime_obj), '-o', output_file]
            
            print(f"Linking with GCC: {' '.join(cmd)}")
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            
            # Cleanup
            temp_ir.unlink()
            
            print(f"✅ Executable generated: {output_file}")
            
        except subprocess.CalledProcessError as e:
            print(f"❌ Linking failed: {e.stderr}")
            # Keep the IR file for debugging
            print(f"📄 LLVM IR saved for debugging: {temp_ir}")
            raise
        except Exception as e:
            print(f"❌ Failed to create executable: {e}")
            # Save IR as fallback
            ir_file = Path(output_file).with_suffix('.ll')
            with open(ir_file, 'w') as f:
                f.write(ir_string)
            print(f"📄 LLVM IR saved as fallback: {ir_file}")

    # Expose diagnostics retrieval for external use
    def get_diagnostics(self) -> List[str]:
        """Return diagnostics collected during compilation (if any)."""
        # No diagnostics at this layer; kept for API symmetry
        return []