# src/codegen/codegen.py
"""
LLVM-based Code Generator for Informix 4GL

Uses LLVMlite to generate LLVM IR from AST.
Provides both JIT compilation and static compilation to object files.

Refactored to use:
- src.backend.llvm.LLVMBackend for module/target setup
- src.backend.llvm.LLVMTypeMapper for type conversions
- src.backend.llvm.LLVMRuntimeDecls for runtime functions
"""

import llvmlite.ir as ir
import llvmlite.binding as llvm
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass

# Import new backend modules
from src.backend.llvm import LLVMBackend, LLVMTypeMapper, LLVMRuntimeDecls

from src.parser.ast_nodes import (
    Program, MainBlock, FunctionDef, VariableDecl, 
    LetStatement, DisplayStatement, IfStatement, WhileStatement,
    ForStatement, ReturnStatement, CallStatement,
    BinaryOp, UnaryOp, Literal, Variable, FunctionCall
)
from src.parser.ast_nodes import PromptStatement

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
    """LLVM-based code generator for 4GL AST.
    
    Uses:
    - LLVMBackend for module setup and target configuration
    - LLVMTypeMapper for type conversions
    - LLVMRuntimeDecls for runtime function declarations
    """
    
    def __init__(self, module_name: str = "main"):
        # Initialize the LLVM backend
        self._backend = LLVMBackend(module_name)
        self._backend.initialize()
        
        # Convenience references
        self.module = self._backend.module
        self._type_mapper = self._backend.types
        self._runtime = self._backend.runtime
        
        self.builder: Optional[ir.IRBuilder] = None
        
        # Symbol table abstraction (scoped locals + globals)
        # Note: This tracks IR values, separate from semantic SymbolTable
        self.symbols = SymbolTable()
        self.functions: Dict[str, ir.Function] = {}
        
        # Legacy type_map for backward compatibility with _get_llvm_type
        self.type_map: Dict[str, ir.Type] = {
            'INTEGER': self._type_mapper.i32,
            'SMALLINT': self._type_mapper.i16,
            'FLOAT': self._type_mapper.double,
            'DECIMAL': self._type_mapper.double,
            'MONEY': self._type_mapper.double,
            'CHAR': self._type_mapper.i8,
            'VARCHAR': self._type_mapper.i8,
            'STRING': self._type_mapper.i8_ptr,
            'DATE': self._type_mapper.i64,
            'VOID': self._type_mapper.void
        }

        # Map record type name -> ordered list of field names (upper-case)
        self.record_field_index: Dict[str, List[str]] = {}
        
        # Runtime functions (exposed for direct access)
        self.printf = self._runtime.printf
        self.malloc = self._runtime.malloc
        self.free = self._runtime.free
        self.strcpy = self._runtime.strcpy
        self.memset = self._runtime.memset
        self.memcpy = self._runtime.memcpy
        self.read_int = self._runtime.read_int
        self.read_float = self._runtime.read_float
        self.read_str = self._runtime.read_str
        # positioned display
        self.display_str_at = getattr(self._runtime, 'display_str_at', None)
        self.display_int_at = getattr(self._runtime, 'display_int_at', None)
        self.display_float_at = getattr(self._runtime, 'display_float_at', None)
        self.display_int = self._runtime.display_int
        self.display_float = self._runtime.display_float
        self.display_str = self._runtime.display_str
        self.newline = self._runtime.newline
        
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
        # Ensure condition is an i1 value for LLVM `cbranch`
        try:
            ctype = getattr(cond, 'type', None)
            if isinstance(ctype, ir.IntType) and ctype.width == 1:
                cond_i1 = cond
            else:
                # If integer wider than 1, compare != 0
                if isinstance(ctype, ir.IntType):
                    zero = ir.Constant(ctype, 0)
                    cond_i1 = self.builder.icmp_signed('!=', cond, zero)
                elif isinstance(ctype, ir.PointerType):
                    null = ir.Constant(ctype, None)
                    cond_i1 = self.builder.icmp_signed('!=', cond, null)
                else:
                    # Fallback: try to bitcast or zext to i32 then compare
                    try:
                        as_i32 = self.builder.zext(cond, ir.IntType(32))
                        cond_i1 = self.builder.icmp_signed('!=', as_i32, ir.Constant(ir.IntType(32), 0))
                    except Exception:
                        cond_i1 = cond
        except Exception:
            cond_i1 = cond

        self.builder.cbranch(cond_i1, t, f)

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
        # First, process record definitions so struct types are available
        # to subsequent code generation (variable allocations, params).
        for definition in program.definitions:
            from src.parser.ast_nodes import RecordDef
            if isinstance(definition, RecordDef):
                # Build LLVM struct type for the record
                field_types: List[ir.Type] = []
                for f in definition.fields:
                    llvm_ft = self._get_llvm_type(f.type_name, f.size)
                    field_types.append(llvm_ft)

                struct_type = ir.LiteralStructType(field_types)
                # Store in type_map under upper-case name for lookup
                uname = definition.name.upper()
                self.type_map[uname] = struct_type
                # Record field name order for GEP indexing (store upper-case for case-insensitive match)
                self.record_field_index[uname] = [f.name.upper() for f in definition.fields]

        # Emit top-level global variable definitions (DEFINE at module scope)
        from src.parser.ast_nodes import VariableDecl
        for definition in program.definitions:
            if isinstance(definition, VariableDecl):
                # Handle array globals specially
                if getattr(definition, 'is_array', False):
                    elem_ty = self._get_llvm_type(definition.type_name, definition.size)
                    length = int(definition.upper_bound - definition.lower_bound + 1)
                    llvm_type = ir.ArrayType(elem_ty, length)
                else:
                    llvm_type = self._get_llvm_type(definition.type_name, definition.size)

                # Module-level DEFINE -> static global variable
                gv = ir.GlobalVariable(self.module, llvm_type, definition.name)

                # Try to initialize with a zero-initializer via the type mapper
                try:
                    init_val = self._type_mapper.get_zero_initializer(llvm_type)
                except Exception:
                    # Fallbacks for common kinds
                    try:
                        if isinstance(llvm_type, ir.IntType):
                            init_val = ir.Constant(llvm_type, 0)
                        elif getattr(llvm_type, '__class__', None).__name__ == 'ArrayType':
                            size = int(definition.upper_bound - definition.lower_bound + 1)
                            init_val = ir.Constant(llvm_type, bytearray(b'\x00' * size))
                        else:
                            init_val = ir.Constant(llvm_type, None)
                    except Exception:
                        init_val = ir.Constant(llvm_type, None)

                try:
                    gv.initializer = init_val
                except Exception:
                    # Some composite types may not accept the initializer; ignore
                    pass

                # Register global in symbol table for later lookup. For arrays store the length in size
                declared_size = None
                if getattr(definition, 'is_array', False):
                    declared_size = int(definition.upper_bound - definition.lower_bound + 1)
                self._declare_global(definition.name, gv, definition.type_name, declared_size)

        # No dynamic storage keywords: module-level variables are static globals

        # Generate all function definitions next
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

    # --- Helpers for field access and l-values ---
    def _get_lvalue_ptr(self, expr):
        """Return an LLVM pointer for a left-hand-side expression (Variable or FieldAccess)."""
        from src.parser.ast_nodes import Variable, FieldAccess

        # Variable: return its alloca/global pointer from symbol table
        if isinstance(expr, Variable):
            ptr, info = self._find_variable(expr.name)
            return ptr, info

        # Field access: compute GEP from base pointer
        if isinstance(expr, FieldAccess):
            # Get base pointer (must be an addressable value)
            base_ptr, base_info = self._get_lvalue_ptr(expr.base)
            if base_ptr is None:
                return None, None

            # Determine the record's element index
            # base_info may contain type name for the record
            if base_info is None:
                return None, None
            base_type_name, _ = base_info
            if not base_type_name:
                return None, None
            key = base_type_name.upper()

            # Find field list for this record
            fields = getattr(self, 'record_field_index', {}).get(key)
            if not fields:
                return None, None
            try:
                # Field names stored upper-case; match case-insensitively
                idx = fields.index(expr.field.upper())
            except ValueError:
                return None, None

            # Compute GEP: first index 0 for struct pointer, then field index
            # Ensure base_ptr is a pointer to the struct
            try:
                gep = self.builder.gep(base_ptr, [ir.Constant(ir.IntType(32), 0), ir.Constant(ir.IntType(32), idx)])
                return gep, ('FIELD', None)
            except Exception:
                return None, None

        # Array access: compute GEP with index-1 and optional bounds check
        from src.parser.ast_nodes import ArrayAccess
        if isinstance(expr, ArrayAccess):
            base_ptr, base_info = self._get_lvalue_ptr(expr.base)
            if base_ptr is None:
                return None, None

            # base_info may contain (type_name, size) where size is array length
            if base_info is None:
                return None, None
            _, arr_size = base_info
            if arr_size is None:
                return None, None

            # Generate index value
            idx_val = self._generate_expression(expr.index)
            # Ensure i32
            if getattr(idx_val, 'type', None) != ir.IntType(32):
                try:
                    idx_val = self.builder.zext(idx_val, ir.IntType(32))
                except Exception:
                    idx_val = self.builder.trunc(idx_val, ir.IntType(32))

            # Bounds check: if idx < 1 or idx > arr_size -> call exit after printing message
            # Make sure exit is declared
            try:
                exit_fn = self.module.get_global('exit')
            except KeyError:
                exit_type = ir.FunctionType(ir.VoidType(), [ir.IntType(32)])
                exit_fn = ir.Function(self.module, exit_type, 'exit')

            # Build blocks
            ok_block = self.builder.append_basic_block('array_ok')
            err_block = self.builder.append_basic_block('array_err')
            # cond_low = idx_val < 1
            cond_low = self.builder.icmp_signed('<', idx_val, ir.Constant(ir.IntType(32), 1))
            cond_high = self.builder.icmp_signed('>', idx_val, ir.Constant(ir.IntType(32), int(arr_size)))
            cond_any = self.builder.or_(cond_low, cond_high)
            self._safe_cbranch(cond_any, err_block, ok_block)

            # err block
            self.builder.position_at_end(err_block)
            msg = "Array index out of bounds\n"
            const_msg = ir.Constant(ir.ArrayType(ir.IntType(8), len(msg) + 1), bytearray(msg.encode('utf-8') + b'\x00'))
            gname = f"fmt_ab_{abs(hash(msg))}"
            try:
                gm = self.module.get_global(gname)
            except KeyError:
                gm = ir.GlobalVariable(self.module, const_msg.type, name=gname)
                gm.linkage = 'internal'
                gm.global_constant = True
                gm.initializer = const_msg
            ptr = self.builder.bitcast(gm, ir.PointerType(ir.IntType(8)))
            self.builder.call(self.display_str, [ptr])
            self.builder.call(exit_fn, [ir.Constant(ir.IntType(32), 1)])
            # unreachable following exit
            self.builder.unreachable()

            # ok block
            self.builder.position_at_end(ok_block)

            # zero-based index
            zero_idx = self.builder.sub(idx_val, ir.Constant(ir.IntType(32), 1))
            try:
                gep = self.builder.gep(base_ptr, [ir.Constant(ir.IntType(32), 0), zero_idx])
                return gep, ('ARRAY_ELEM', None)
            except Exception:
                return None, None

        return None, None
    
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
        elif isinstance(statement, PromptStatement):
            self._generate_prompt_statement(statement)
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

        # Special-case: substring assignment `base[start,end] = expr`
        from src.parser.ast_nodes import SubstringAccess
        if isinstance(stmt.variable, SubstringAccess):
            # Resolve base pointer and declared info
            base = stmt.variable.base
            start_expr = stmt.variable.start
            end_expr = stmt.variable.end

            base_ptr, base_info = self._get_lvalue_ptr(base)
            if base_ptr is None:
                # fallback warning
                diag = Diagnostic('WARNING', 'Undefined substring base', metadata={})
                self.diagnostics.append(diag)
                return

            # Determine declared kind and max length if available
            declared_kind = None
            declared_max = None
            if base_info is not None:
                try:
                    declared_kind, declared_max = base_info
                except Exception:
                    declared_kind = base_info

            # Ensure start/end values are generated as i32
            s_val = self._generate_expression(start_expr)
            e_val = self._generate_expression(end_expr)
            # normalize to i32
            if getattr(s_val, 'type', None) != ir.IntType(32):
                try:
                    s_val = self.builder.zext(s_val, ir.IntType(32))
                except Exception:
                    s_val = self.builder.trunc(s_val, ir.IntType(32))
            if getattr(e_val, 'type', None) != ir.IntType(32):
                try:
                    e_val = self.builder.zext(e_val, ir.IntType(32))
                except Exception:
                    e_val = self.builder.trunc(e_val, ir.IntType(32))

            # Runtime bounds checks: start >= 1 and (if known) end <= declared_max
            try:
                exit_fn = self.module.get_global('exit')
            except KeyError:
                exit_type = ir.FunctionType(ir.VoidType(), [ir.IntType(32)])
                exit_fn = ir.Function(self.module, exit_type, 'exit')

            ok_block = self.builder.append_basic_block('substr_ok')
            err_block = self.builder.append_basic_block('substr_err')

            cond_low = self.builder.icmp_signed('<', s_val, ir.Constant(ir.IntType(32), 1))
            if declared_max is not None:
                cond_high = self.builder.icmp_signed('>', e_val, ir.Constant(ir.IntType(32), int(declared_max)))
                cond_any = self.builder.or_(cond_low, cond_high)
            else:
                cond_any = cond_low

            self._safe_cbranch(cond_any, err_block, ok_block)

            # err block
            self.builder.position_at_end(err_block)
            msg = "Substring index out of bounds\n"
            const_msg = ir.Constant(ir.ArrayType(ir.IntType(8), len(msg) + 1), bytearray(msg.encode('utf-8') + b'\x00'))
            gname = f"fmt_sub_ab_{abs(hash(msg))}"
            try:
                gm = self.module.get_global(gname)
            except KeyError:
                gm = ir.GlobalVariable(self.module, const_msg.type, name=gname)
                gm.linkage = 'internal'
                gm.global_constant = True
                gm.initializer = const_msg
            ptr = self.builder.bitcast(gm, ir.PointerType(ir.IntType(8)))
            self.builder.call(self.display_str, [ptr])
            self.builder.call(exit_fn, [ir.Constant(ir.IntType(32), 1)])
            self.builder.unreachable()

            # ok block
            self.builder.position_at_end(ok_block)

            # Compute zero-based destination pointer: bitcast base_ptr to i8* then gep by (s_val-1)
            base_i8 = self.builder.bitcast(base_ptr, ir.PointerType(ir.IntType(8)))
            zero_idx = self.builder.sub(s_val, ir.Constant(ir.IntType(32), 1))
            dest_ptr = self.builder.gep(base_i8, [zero_idx])

            # Ensure source is i8* (string). If RHS not a pointer, try bitcast/load
            src = value
            if not (isinstance(getattr(src, 'type', None), ir.PointerType) and isinstance(src.type.pointee, ir.IntType) and src.type.pointee.width == 8):
                # If RHS is aggregate (CHAR array), try bitcast the alloca to i8*
                try:
                    src = self.builder.bitcast(src, ir.PointerType(ir.IntType(8)))
                except Exception:
                    # Fallback: load if it's a pointer-to-pointer
                    try:
                        src = self.builder.load(src)
                    except Exception:
                        # Give up
                        return

            # Get source length at runtime
            strlen = self._runtime.string_length
            src_len = self.builder.call(strlen, [src])

            # Compute max_copy = e_val - s_val + 1
            diff = self.builder.sub(e_val, s_val)
            max_copy = self.builder.add(diff, ir.Constant(ir.IntType(32), 1))

            # copy_len = min(src_len, max_copy)
            # both are i32; compare and select
            cmp = self.builder.icmp_signed('<', src_len, max_copy)
            copy_len = self.builder.select(cmp, src_len, max_copy)

            # Call memcpy(dest_ptr, src, zext(copy_len, i64))
            dest_i8 = dest_ptr
            if getattr(dest_i8, 'type', None) != ir.PointerType(ir.IntType(8)):
                dest_i8 = self.builder.bitcast(dest_i8, ir.PointerType(ir.IntType(8)))
            self.builder.call(self.memcpy, [dest_i8, src, self.builder.zext(copy_len, ir.IntType(64))])

            # If copy_len < max_copy: pad or set terminator depending on declared kind
            need_pad_block = self.builder.append_basic_block('substr_needpad')
            after_pad_block = self.builder.append_basic_block('substr_afterpad')
            cond_pad = self.builder.icmp_signed('<', copy_len, max_copy)
            self._safe_cbranch(cond_pad, need_pad_block, after_pad_block)

            # pad block
            self.builder.position_at_end(need_pad_block)
            remaining = self.builder.sub(max_copy, copy_len)
            # compute pad_dest = dest_i8 + zext(copy_len,i32)
            pad_dest = self.builder.gep(dest_i8, [self.builder.zext(copy_len, ir.IntType(32))])
            if declared_kind == 'CHAR':
                # memset(pad_dest, ' ', remaining)
                self.builder.call(self.memset, [pad_dest, ir.Constant(ir.IntType(32), 32), self.builder.zext(remaining, ir.IntType(64))])
            elif declared_kind == 'VARCHAR':
                # set terminator at pad_dest (first byte after copied data)
                term_ptr = self.builder.bitcast(pad_dest, ir.PointerType(ir.IntType(8)))
                self.builder.store(ir.Constant(ir.IntType(8), 0), term_ptr)
            # else: for TEXT or unknown, do nothing
            self._safe_branch(after_pad_block)

            self.builder.position_at_end(after_pad_block)
            return
        # Determine l-value pointer and info. Support legacy string name
        if isinstance(stmt.variable, str):
            var_ptr, var_info = self._find_variable(stmt.variable)
        else:
            var_ptr, var_info = self._get_lvalue_ptr(stmt.variable)

        if var_ptr is None:
            # Previously this raised an error and aborted codegen. Instead,
            # emit a non-fatal diagnostic (warning) and synthesize a module-
            # level global so code generation can continue for compatibility
            # with CLI behavior. The semantic analyzer now emits the warning
            # so this is a best-effort fallback.
            name = None
            if isinstance(stmt.variable, str):
                name = stmt.variable
            else:
                name = getattr(stmt.variable, 'name', None) or getattr(stmt.variable, 'field', None)
            msg = f"Undefined variable in assignment: {name or '<unknown>'}"
            diag = Diagnostic('WARNING', msg, metadata={"event": "undefined_variable", "variable": name})
            self.diagnostics.append(diag)
            try:
                logger.warning(msg, extra={"diagnostic": diag.to_dict()})
            except Exception:
                logger.warning(msg)

            # Synthesize a global with a type matching the RHS value when possible
            gv_type = None
            try:
                if getattr(value, 'type', None) is not None:
                    # Use the value's LLVM type as the global's storage type
                    gv_type = value.type
                else:
                    gv_type = ir.IntType(32)
            except Exception:
                gv_type = ir.IntType(32)

            try:
                gv = ir.GlobalVariable(self.module, gv_type, name)
                # Set a reasonable initializer
                if isinstance(gv_type, ir.IntType):
                    gv.initializer = ir.Constant(gv_type, 0)
                else:
                    try:
                        gv.initializer = ir.Constant(gv_type, None)
                    except Exception:
                        pass
            except Exception:
                # Fallback to i32 global if direct construction fails
                gv = ir.GlobalVariable(self.module, ir.IntType(32), name)
                gv.initializer = ir.Constant(ir.IntType(32), 0)

            # Register synthesized global and use it as the lvalue pointer
            self._declare_global(name, gv, None, None)
            var_ptr = gv
        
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
        # Create or reuse a single-space string constant for separators
        fmt_space = ir.Constant(
            ir.ArrayType(ir.IntType(8), 2),
            bytearray(b' \x00')
        )
        space_name = "fmt_space"
        fmt_global = None
        try:
            fmt_global = self.module.get_global(space_name)
        except KeyError:
            fmt_global = ir.GlobalVariable(self.module, fmt_space.type, name=space_name)
            fmt_global.linkage = 'internal'
            fmt_global.global_constant = True
            fmt_global.initializer = fmt_space

        # If formatted-mode coordinates provided, emit positioned display calls
        if getattr(stmt, 'row', None) is not None and getattr(stmt, 'col', None) is not None:
            row_val = self._generate_expression(stmt.row)
            col_val = self._generate_expression(stmt.col)
            # Normalize to i32
            if getattr(row_val, 'type', None) != ir.IntType(32):
                try:
                    row_val = self.builder.zext(row_val, ir.IntType(32))
                except Exception:
                    row_val = self.builder.trunc(row_val, ir.IntType(32))
            if getattr(col_val, 'type', None) != ir.IntType(32):
                try:
                    col_val = self.builder.zext(col_val, ir.IntType(32))
                except Exception:
                    col_val = self.builder.trunc(col_val, ir.IntType(32))

            for i, expr in enumerate(stmt.expressions):
                value = self._generate_expression(expr)
                vtype = getattr(value, 'type', None)
                # Strings / i8* -> display_string_at
                try:
                    if isinstance(vtype, ir.PointerType) and isinstance(vtype.pointee, ir.IntType) and vtype.pointee.width == 8:
                        # CHAR variables may need padding; reuse _generate_display_value's padding logic
                        if hasattr(expr, 'name'):
                            ptr, info = self._find_variable(expr.name)
                            if info is not None and info[0] == 'CHAR' and info[1]:
                                vsize = int(info[1])
                                buf_ty = ir.ArrayType(ir.IntType(8), vsize + 1)
                                temp = self.builder.alloca(buf_ty)
                                temp_ptr = self.builder.bitcast(temp, ir.PointerType(ir.IntType(8)))
                                self.builder.call(self.strcpy, [temp_ptr, value])
                                # pad as in display_value
                                strlen = self._runtime.string_length
                                len_val = self.builder.call(strlen, [temp_ptr])
                                remaining = self.builder.sub(ir.Constant(ir.IntType(32), vsize), len_val)
                                cond = self.builder.icmp_signed('>', remaining, ir.Constant(ir.IntType(32), 0))
                                pad_block = self.builder.append_basic_block('pad')
                                no_pad_block = self.builder.append_basic_block('nopad')
                                after_pad = self.builder.append_basic_block('afterpad')
                                self._safe_cbranch(cond, pad_block, no_pad_block)
                                self.builder.position_at_end(pad_block)
                                dest_ptr = self.builder.gep(temp_ptr, [len_val])
                                self.builder.call(self.memset, [dest_ptr, ir.Constant(ir.IntType(32), 32), self.builder.zext(remaining, ir.IntType(64))])
                                self._safe_branch(after_pad)
                                self.builder.position_at_end(no_pad_block)
                                self._safe_branch(after_pad)
                                self.builder.position_at_end(after_pad)
                                term_ptr = self.builder.gep(temp_ptr, [ir.Constant(ir.IntType(32), vsize)])
                                self.builder.store(ir.Constant(ir.IntType(8), 0), term_ptr)
                                self.builder.call(self.display_str_at, [row_val, col_val, temp_ptr])
                                continue
                        # general i8* pointer
                        self.builder.call(self.display_str_at, [row_val, col_val, value])
                        continue
                except Exception:
                    pass

                # Integer
                if isinstance(vtype, ir.IntType):
                    self.builder.call(self.display_int_at, [row_val, col_val, value])
                    continue

                # Float/double
                if getattr(vtype, '__class__', None).__name__ == 'DoubleType':
                    self.builder.call(self.display_float_at, [row_val, col_val, value])
                    continue

                # Fallback: call display_str on the expression
                self._generate_display_value(value, expr)
            return

        # Line-mode / default behavior
        for i, expr in enumerate(stmt.expressions):
            value = self._generate_expression(expr)
            self._generate_display_value(value, expr)
            # Insert a space between displayed items (but not after last)
            if i < len(stmt.expressions) - 1:
                space_ptr = self.builder.bitcast(fmt_global, ir.PointerType(ir.IntType(8)))
                self.builder.call(self.display_str, [space_ptr])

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
                str_val = expr.value.strip('\"\'')  # Remove quotes
                const_str = ir.Constant(
                    ir.ArrayType(ir.IntType(8), len(str_val) + 1),
                    bytearray(str_val.encode('utf-8') + b'\x00')
                )
                gname = f"str.{abs(hash(str_val))}"
                try:
                    global_str = self.module.get_global(gname)
                except KeyError:
                    global_str = ir.GlobalVariable(self.module, const_str.type, gname)
                    global_str.linkage = 'internal'
                    global_str.global_constant = True
                    global_str.initializer = const_str

                # Get pointer to string
                str_ptr = self.builder.bitcast(global_str, ir.PointerType(ir.IntType(8)))
                self.builder.call(self.display_str, [str_ptr])
            else:
                # Fallback for unknown literal type
                self.builder.call(self.display_int, [value])
            return

        # Non-literal expressions: decide based on the produced IR value type.
        vtype = getattr(value, 'type', None)

        # If this is an i8* (pointer to i8) we treat it as a string
        try:
            if isinstance(vtype, ir.PointerType) and isinstance(vtype.pointee, ir.IntType) and vtype.pointee.width == 8:
                # If this expression corresponds to a CHAR variable, display with padding
                try:
                    # expr may be a Variable AST node; check declared var info
                    if hasattr(expr, 'name'):
                        ptr, info = self._find_variable(expr.name)
                        if info is not None:
                            vname, vsize = info
                            if vname == 'CHAR' and vsize:
                                # Allocate temp buffer [vsize+1] on stack
                                buf_ty = ir.ArrayType(ir.IntType(8), int(vsize) + 1)
                                temp = self.builder.alloca(buf_ty)
                                temp_ptr = self.builder.bitcast(temp, ir.PointerType(ir.IntType(8)))
                                # Copy source into temp using strcpy
                                self.builder.call(self.strcpy, [temp_ptr, value])
                                # Get actual length
                                strlen = self._runtime.string_length
                                len_val = self.builder.call(strlen, [temp_ptr])
                                # pad remainder with spaces if needed
                                # compute remaining = vsize - len_val
                                remaining = self.builder.sub(ir.Constant(ir.IntType(32), int(vsize)), len_val)
                                # if remaining > 0 memset(temp_ptr + len_val, ' ', remaining)
                                cond = self.builder.icmp_signed('>', remaining, ir.Constant(ir.IntType(32), 0))
                                pad_block = self.builder.append_basic_block('pad')
                                no_pad_block = self.builder.append_basic_block('nopad')
                                after_pad = self.builder.append_basic_block('afterpad')
                                self._safe_cbranch(cond, pad_block, no_pad_block)

                                # pad block
                                self.builder.position_at_end(pad_block)
                                # compute dest = temp_ptr + len_val
                                dest_ptr = self.builder.gep(temp_ptr, [len_val])
                                # call memset(dest_ptr, 32, remaining)
                                self.builder.call(self.memset, [dest_ptr, ir.Constant(ir.IntType(32), 32), self.builder.zext(remaining, ir.IntType(64))])
                                self._safe_branch(after_pad)

                                # no pad
                                self.builder.position_at_end(no_pad_block)
                                self._safe_branch(after_pad)

                                # after pad
                                self.builder.position_at_end(after_pad)
                                # set terminating null at temp[vsize]
                                term_ptr = self.builder.gep(temp_ptr, [ir.Constant(ir.IntType(32), int(vsize))])
                                self.builder.store(ir.Constant(ir.IntType(8), 0), term_ptr)
                                self.builder.call(self.display_str, [temp_ptr])
                                return
                except Exception:
                    pass
                self.builder.call(self.display_str, [value])
                return
        except Exception:
            pass

        # If it's an integer, display as integer
        if isinstance(vtype, ir.IntType):
            self.builder.call(self.display_int, [value])
            return

        # If it's a float/double
        if getattr(vtype, '__class__', None).__name__ == 'DoubleType':
            self.builder.call(self.display_float, [value])
            return

        # Conservatively default to integer display
        self.builder.call(self.display_int, [value])
    
    def _generate_prompt_statement(self, stmt: PromptStatement) -> None:
        """Generate code for PROMPT statement: display prompts then read into variables."""
        # Pair prompts and variables; if lengths differ, iterate min length
        pairs = list(zip(stmt.prompts or [], stmt.variables or []))
        for prompt_expr, var_expr in pairs:
            # Display prompt (no newline)
            pval = self._generate_expression(prompt_expr)
            self._generate_display_value(pval, prompt_expr)

            # Resolve variable lvalue pointer and declared info
            var_ptr, var_info = None, None
            # var_expr may be Variable AST node or other lvalue
            try:
                var_ptr, var_info = self._get_lvalue_ptr(var_expr)
            except Exception:
                var_ptr, var_info = self._find_variable(getattr(var_expr, 'name', None))

            if var_ptr is None:
                # Cannot read into undefined target; emit diagnostic and skip
                diag = Diagnostic('WARNING', f"PROMPT target undefined: {getattr(var_expr,'name',None)}")
                self.diagnostics.append(diag)
                continue

            # Determine declared type name and size (if available)
            declared_type = None
            declared_size = None
            if var_info:
                try:
                    declared_type, declared_size = var_info
                except Exception:
                    declared_type = var_info

            # Integer read
            if declared_type and declared_type.upper() in ('INTEGER', 'SMALLINT'):
                val = self.builder.call(self.read_int, [])
                self._store_value(var_ptr, val)
                continue

            # Float / decimal read
            if declared_type and declared_type.upper() in ('FLOAT', 'DOUBLE', 'REAL', 'SMALLFLOAT', 'DECIMAL', 'MONEY', 'NUMERIC', 'DEC'):
                val = self.builder.call(self.read_float, [])
                # If the destination is an integer pointer, convert float -> int
                try:
                    dest_pointee = getattr(var_ptr.type, 'pointee', None)
                    if isinstance(dest_pointee, ir.IntType):
                        # Convert double to signed integer of appropriate width
                        dest_int = ir.IntType(dest_pointee.width)
                        conv = self.builder.fptosi(val, dest_int)
                        self._store_value(var_ptr, conv)
                    else:
                        self._store_value(var_ptr, val)
                except Exception:
                    # Fallback: attempt direct store
                    self._store_value(var_ptr, val)
                continue

            # String-like read: CHAR/VARCHAR/TEXT or unknown default
            # Determine buffer pointer and max length (include room for NUL)
            max_len = None
            # If declared_size available, use it + 1 for terminator; otherwise fall back to 1024
            if declared_size:
                try:
                    max_len = int(declared_size) + 1
                except Exception:
                    max_len = 1024
            else:
                max_len = 1024

            # Prepare destination pointer as i8*
            dest_ptr = var_ptr
            try:
                if not (isinstance(dest_ptr.type, ir.PointerType) and isinstance(dest_ptr.type.pointee, ir.IntType) and dest_ptr.type.pointee.width == 8):
                    dest_ptr = self.builder.bitcast(dest_ptr, ir.PointerType(ir.IntType(8)))
            except Exception:
                try:
                    dest_ptr = self.builder.bitcast(dest_ptr, ir.PointerType(ir.IntType(8)))
                except Exception:
                    # Can't bitcast; skip
                    diag = Diagnostic('WARNING', f"PROMPT target not string-compatible: {getattr(var_expr,'name',None)}")
                    self.diagnostics.append(diag)
                    continue

            # Call read_string(dest_ptr, max_len)
            self.builder.call(self.read_str, [dest_ptr, ir.Constant(ir.IntType(32), max_len)])
        # PROMPT does not automatically add newline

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
        # FieldAccess: compute pointer and load the value
        from src.parser.ast_nodes import FieldAccess, ArrayAccess
        if isinstance(expr, FieldAccess):
            ptr, info = self._get_lvalue_ptr(expr)
            if ptr is None:
                return ir.Constant(ir.IntType(32), 0)
            return self.builder.load(ptr)

        # Array access: compute pointer and load element
        if isinstance(expr, ArrayAccess):
            ptr, info = self._get_lvalue_ptr(expr)
            if ptr is None:
                return ir.Constant(ir.IntType(32), 0)
            return self.builder.load(ptr)
        elif isinstance(expr, FunctionCall):
            return self._generate_function_call(expr.name, expr.arguments)
        else:
            raise NotImplementedError(f"Expression type {type(expr)} not implemented")
    
    def _generate_binary_op(self, expr: BinaryOp) -> ir.Value:
        """Generate code for binary operation."""
        
        left = self._generate_expression(expr.left)
        right = self._generate_expression(expr.right)
        
        # Normalize operator (strip whitespace)
        op = expr.operator.strip()
        # Arithmetic: support integer and floating (double) ops and mixed types
        if op in ['+', '-', '*', '/']:
            ltype = getattr(left, 'type', None)
            rtype = getattr(right, 'type', None)

            l_is_double = isinstance(ltype, ir.DoubleType)
            r_is_double = isinstance(rtype, ir.DoubleType)

            # If either operand is double, promote both to double and use fp ops
            if l_is_double or r_is_double:
                if not l_is_double:
                    left = self.builder.sitofp(left, ir.DoubleType())
                if not r_is_double:
                    right = self.builder.sitofp(right, ir.DoubleType())

                if op == '+':
                    return self.builder.fadd(left, right)
                elif op == '-':
                    return self.builder.fsub(left, right)
                elif op == '*':
                    return self.builder.fmul(left, right)
                elif op == '/':
                    return self.builder.fdiv(left, right)
            else:
                # Integer arithmetic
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

            # If both sides are i8* pointers, use strcmp for string comparisons
            if isinstance(getattr(ltype, 'pointee', None), ir.IntType) and getattr(ltype.pointee, 'width', None) == 8 \
               and isinstance(getattr(rtype, 'pointee', None), ir.IntType) and getattr(rtype.pointee, 'width', None) == 8:
                # Use strcmp(left, right) -> int, compare to 0
                strcmp_fn = getattr(self._runtime, 'strcmp', None)
                if strcmp_fn is None:
                    # Fallback: compare pointers (unsafe)
                    cmp_res = self.builder.icmp_signed('==', left, right) if op in ('==',) else self.builder.icmp_signed('!=', left, right)
                    return self.builder.zext(cmp_res, ir.IntType(32))

                cmp_call = self.builder.call(strcmp_fn, [left, right])
                if op == '==':
                    cmp_bool = self.builder.icmp_signed('==', cmp_call, ir.Constant(ir.IntType(32), 0))
                elif op == '<>':
                    cmp_bool = self.builder.icmp_signed('!=', cmp_call, ir.Constant(ir.IntType(32), 0))
                else:
                    # For ordering ops, use sign of strcmp result
                    if op == '<':
                        cmp_bool = self.builder.icmp_signed('<', cmp_call, ir.Constant(ir.IntType(32), 0))
                    elif op == '>':
                        cmp_bool = self.builder.icmp_signed('>', cmp_call, ir.Constant(ir.IntType(32), 0))
                    elif op == '<=':
                        cmp_bool = self.builder.icmp_signed('<=', cmp_call, ir.Constant(ir.IntType(32), 0))
                    elif op == '>=':
                        cmp_bool = self.builder.icmp_signed('>=', cmp_call, ir.Constant(ir.IntType(32), 0))
                    else:
                        cmp_bool = self.builder.icmp_signed('==', cmp_call, ir.Constant(ir.IntType(32), 0))

                return self.builder.zext(cmp_bool, ir.IntType(32))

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
        elif expr.operator == 'CLIPPED':
            # Trim trailing spaces from a string-like operand and return heap i8*
            # Ensure operand is i8* (pointer to i8)
            src = operand
            if not (isinstance(getattr(src, 'type', None), ir.PointerType) and isinstance(src.type.pointee, ir.IntType) and getattr(src.type.pointee, 'width', None) == 8):
                try:
                    src = self.builder.bitcast(src, ir.PointerType(ir.IntType(8)))
                except Exception:
                    try:
                        src = self.builder.load(src)
                    except Exception:
                        return src

            # call strlen
            strlen_fn = self._runtime.string_length
            length = self.builder.call(strlen_fn, [src])  # i32

            # Loop to decrement length while last char == ' '
            loop_check = self.builder.append_basic_block('clip_check')
            loop_body = self.builder.append_basic_block('clip_body')
            loop_done = self.builder.append_basic_block('clip_done')

            self._safe_branch(loop_check)

            # check
            self.builder.position_at_end(loop_check)
            is_zero = self.builder.icmp_signed('==', length, ir.Constant(ir.IntType(32), 0))
            self._safe_cbranch(is_zero, loop_done, loop_body)

            # body: load last byte and compare to space
            self.builder.position_at_end(loop_body)
            idx = self.builder.sub(length, ir.Constant(ir.IntType(32), 1))
            ch_ptr = self.builder.gep(src, [idx])
            ch = self.builder.load(ch_ptr)
            is_space = self.builder.icmp_signed('==', ch, ir.Constant(ir.IntType(8), 32))
            # if space, length = length -1 and repeat
            dec_block = self.builder.append_basic_block('clip_dec')
            cont_block = self.builder.append_basic_block('clip_cont')
            self._safe_cbranch(is_space, dec_block, cont_block)

            self.builder.position_at_end(dec_block)
            length = self.builder.sub(length, ir.Constant(ir.IntType(32), 1))
            self._safe_branch(loop_check)

            self.builder.position_at_end(cont_block)
            self._safe_branch(loop_done)

            # done
            self.builder.position_at_end(loop_done)
            # allocate heap of length+1
            total = self.builder.add(length, ir.Constant(ir.IntType(32), 1))
            total64 = self.builder.zext(total, ir.IntType(64))
            heap_ptr = self.builder.call(self.malloc, [total64])
            heap_i8 = self.builder.bitcast(heap_ptr, ir.PointerType(ir.IntType(8)))
            # copy length bytes
            self.builder.call(self.memcpy, [heap_i8, src, self.builder.zext(length, ir.IntType(64))])
            # set terminating null
            term_ptr = self.builder.gep(heap_i8, [length])
            self.builder.store(ir.Constant(ir.IntType(8), 0), term_ptr)
            return heap_i8
        
        raise NotImplementedError(f"Unary operator {expr.operator} not implemented")
    
    def _generate_literal(self, expr: Literal) -> ir.Value:
        """Generate code for literal value."""
        if expr.type_name == "INTEGER":
            return ir.Constant(ir.IntType(32), int(expr.value))
        elif expr.type_name == "FLOAT":
            return ir.Constant(ir.DoubleType(), float(expr.value))
        elif expr.type_name == "STRING":
            # Return a pointer to a global null-terminated string constant
            str_content = expr.value.strip('"\'')
            const_str = ir.Constant(
                ir.ArrayType(ir.IntType(8), len(str_content) + 1),
                bytearray(str_content.encode('utf-8') + b'\x00')
            )
            gname = f"str.{abs(hash(str_content))}"
            try:
                global_str = self.module.get_global(gname)
            except KeyError:
                global_str = ir.GlobalVariable(self.module, const_str.type, gname)
                global_str.linkage = 'internal'
                global_str.global_constant = True
                global_str.initializer = const_str

            # Bitcast to i8* and return pointer
            return self.builder.bitcast(global_str, ir.PointerType(ir.IntType(8)))
        else:
            # Default to integer 0
            return ir.Constant(ir.IntType(32), 0)
    
    def _generate_variable_access(self, expr: Variable) -> ir.Value:
        """Generate code for variable access."""
        # Use symbol-table helper to resolve declaration and pointer
        var_ptr, var_info = self._find_variable(expr.name)
        # No dynamic storage keywords: globals are static; handle CHAR locals/globals uniformly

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
            if var_info is not None:
                var_type, var_size = var_info
                if var_type == 'VARCHAR' and var_size:
                    if var_ptr is not None:
                        try:
                            pointee = getattr(var_ptr.type, 'pointee', None)
                        except Exception:
                            pointee = None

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
        # Handle array declarations on VariableDecl objects
        if getattr(var_decl, 'is_array', False):
            elem_llvm = self._get_llvm_type(var_decl.type_name, var_decl.size)
            length = int(var_decl.upper_bound - var_decl.lower_bound + 1)
            llvm_type = ir.ArrayType(elem_llvm, length)
        else:
            llvm_type = self._get_llvm_type(var_decl.type_name, var_decl.size)

        ptr = self.builder.alloca(llvm_type, name=var_decl.name)
        # For arrays, record declared length as the size for lookups
        declared_size = None
        if getattr(var_decl, 'is_array', False):
            declared_size = int(var_decl.upper_bound - var_decl.lower_bound + 1)
        else:
            declared_size = var_decl.size
        self._declare_local(var_decl.name, ptr, var_decl.type_name, declared_size)
        
        # Initialize with default value
        try:
            is_array = hasattr(llvm_type, 'element') or getattr(llvm_type, '__class__', None).__name__ == 'ArrayType'
        except Exception:
            is_array = False

        if is_array:
            # initialize array with null bytes; var_decl.size may be string
            # For declared arrays, var_decl.size may be None; try upper_bound
            if getattr(var_decl, 'is_array', False):
                size = int(var_decl.upper_bound - var_decl.lower_bound + 1)
            else:
                size = int(var_decl.size) if isinstance(var_decl.size, str) else var_decl.size
            init_val = ir.Constant(llvm_type, bytearray(b'\x00' * size))
        elif getattr(llvm_type, '__class__', None).__name__ == 'LiteralStructType':
            # Initialize struct with zero initializer using the type mapper helper
            try:
                init_val = self._type_mapper.get_zero_initializer(llvm_type)
            except Exception:
                # Fallback to null constant if helper fails
                init_val = ir.Constant(llvm_type, [ir.Constant(self._type_mapper.i32, 0) for _ in getattr(llvm_type, 'elements', [])])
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
        """Map 4GL type to LLVM type.
        
        Uses LLVMTypeMapper for consistent type mapping.
        """
        # Normalize type name
        upper_name = (type_name or 'INTEGER').upper()
        
        # Handle CHAR arrays specially
        if upper_name == 'CHAR' and size:
            int_size = int(size) if isinstance(size, str) else size
            return ir.ArrayType(self._type_mapper.i8, int_size)
        # Handle VARCHAR as fixed buffer of declared length + 1 (end-of-data marker)
        if upper_name == 'VARCHAR' and size:
            int_size = int(size) if isinstance(size, str) else size
            return ir.ArrayType(self._type_mapper.i8, int_size + 1)
        # Map DECIMAL/MONEY/NUMERIC to double for runtime representation
        if upper_name in ('DECIMAL', 'MONEY', 'NUMERIC', 'DEC'):
            return self._type_mapper.double
        
        # Use cached type_map for primitives
        if upper_name in self.type_map:
            return self.type_map[upper_name]
        
        # Default to i32 for unknown types
        return self._type_mapper.i32

    def _sizeof(self, llvm_type: ir.Type) -> int:
        """Compute size in bytes of an LLVM type using target data when
        available. Falls back to a conservative heuristic if target-data
        queries are not possible (e.g., llvmlite binding limitations).
        """
        # First, try to use LLVM target-data for exact ABI size
        try:
            layout = getattr(self.module, 'data_layout', None)
            if layout:
                td = llvm.create_target_data(str(layout))
                try:
                    # TargetData.get_abi_size may accept llvmlite.ir types
                    s = td.get_abi_size(llvm_type)
                    return int(s)
                except Exception:
                    # If the direct call fails, try a fallback by materializing
                    # a temporary module with a global of the requested type and
                    # asking the binding api for that global's type size.
                    try:
                        tmp_mod = ir.Module(name="_sizeof_tmp")
                        g = ir.GlobalVariable(tmp_mod, llvm_type, name="_tmp")
                        # parse with binding to get a binding-level module
                        bmod = llvm.parse_assembly(str(tmp_mod))
                        bmod.verify()
                        td2 = llvm.create_target_data(str(layout))
                        # find the global in binding module and query its type
                        bglob = None
                        for gv in bmod.global_variables:
                            bglob = gv
                            break
                        if bglob is not None:
                            s2 = td2.get_abi_size(bglob.type.pointee)
                            return int(s2)
                    except Exception:
                        pass
        except Exception:
            # Best-effort only; fall back to heuristic below
            pass

        # Heuristic fallback (alignment-aware)
        def align_to(x: int, a: int) -> int:
            return ((x + a - 1) // a) * a

        def align_of(t: ir.Type) -> int:
            # Return alignment in bytes for basic LLVM types (conservative)
            if isinstance(t, ir.IntType):
                return max(1, t.width // 8)
            if getattr(t, '__class__', None).__name__ == 'DoubleType':
                return 8
            if getattr(t, '__class__', None).__name__ == 'FloatType':
                return 4
            if isinstance(t, ir.PointerType):
                return 8
            if getattr(t, '__class__', None).__name__ == 'ArrayType':
                return align_of(t.element)
            if getattr(t, '__class__', None).__name__ == 'LiteralStructType':
                max_a = 1
                for e in getattr(t, 'elements', []):
                    max_a = max(max_a, align_of(e))
                return max_a
            return 8

        # Int types
        if isinstance(llvm_type, ir.IntType):
            return max(1, llvm_type.width // 8)
        # Double
        if getattr(llvm_type, '__class__', None).__name__ == 'DoubleType':
            return 8
        # Float
        if getattr(llvm_type, '__class__', None).__name__ == 'FloatType':
            return 4
        # Pointer -> pointer size (conservative)
        if isinstance(llvm_type, ir.PointerType):
            return 8
        # Array: element size * count, aligned to element alignment
        if getattr(llvm_type, '__class__', None).__name__ == 'ArrayType':
            elem = llvm_type.element
            count = int(llvm_type.count)
            elem_size = self._sizeof(elem)
            return elem_size * count
        # Literal struct: compute offsets with natural alignment and tail padding
        if getattr(llvm_type, '__class__', None).__name__ == 'LiteralStructType':
            offset = 0
            max_a = 1
            for e in getattr(llvm_type, 'elements', []):
                a = align_of(e)
                max_a = max(max_a, a)
                offset = align_to(offset, a)
                offset += self._sizeof(e)
            total = align_to(offset, max_a)
            return total
        # Fallback: 8 bytes
        return 8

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
    """Handles the complete compilation pipeline from source to executable.
    
    Uses:
    - LLVMBackend for LLVM initialization and target setup
    - src.runner.NativeCompiler for native executable generation
    """
    
    def __init__(self):
        # LLVM initialization is handled by LLVMBackend._init_llvm()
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
                
            print(f"[OK] Object file generated: {output_file}")
                
        except Exception as e:
            print(f"[FAIL] Error compiling to object: {e}")
            print("Falling back to LLVM IR only")
            # Fallback: write IR file instead
            ir_file = output_file.replace('.o', '.ll')
            with open(ir_file, 'w') as f:
                f.write(ir_string)
            print(f"[INFO] LLVM IR written to: {ir_file}")
            raise
    
    def compile_to_executable(self, ir_string: str, output_file: str, build_type: str = 'debug') -> None:
        """
        Compile LLVM IR to executable using NativeCompiler.
        
        Args:
            ir_string: LLVM IR code
            output_file: Output executable path  
            build_type: Build type ('debug' or 'release')
        """
        from src.runner import NativeCompiler, CompilerError
        from src.runner.compiler import OptimizationLevel
        from pathlib import Path
        
        # Map build_type to optimization level
        opt_level = OptimizationLevel.DEBUG if build_type == 'debug' else OptimizationLevel.RELEASE
        
        try:
            compiler = NativeCompiler()
            result = compiler.compile(
                ir_code=ir_string,
                output_path=output_file,
                optimization=opt_level,
                keep_intermediates=True,
            )
            
            if result.success:
                print(f"[OK] Executable generated: {result.executable_path}")
            else:
                raise RuntimeError(f"Compilation failed - executable not created")
                
        except CompilerError as e:
            print(f"[FAIL] Compilation failed: {e}")
            if e.stderr:
                print(f"Details: {e.stderr}")
            # Save IR as fallback
            ir_file = Path(output_file).with_suffix('.ll')
            with open(ir_file, 'w') as f:
                f.write(ir_string)
            print(f"[INFO] LLVM IR saved as fallback: {ir_file}")
            raise

    # Expose diagnostics retrieval for external use
    def get_diagnostics(self) -> List[str]:
        """Return diagnostics collected during compilation (if any)."""
        # No diagnostics at this layer; kept for API symmetry
        return []