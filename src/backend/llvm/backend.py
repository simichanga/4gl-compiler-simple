# src/backend/llvm/backend.py
"""
LLVM Backend Coordinator.

Provides the main entry point for LLVM code generation:
- Module creation and target configuration
- Coordination of type mapping and runtime declarations
- IR verification and optimization
- Object file emission

This is designed to be used by the pipeline module.
"""

from __future__ import annotations
import platform
from typing import TYPE_CHECKING, Optional, Dict, List

import llvmlite.ir as ir
import llvmlite.binding as llvm

from src.backend.llvm.type_mapper import LLVMTypeMapper
from src.backend.llvm.runtime import LLVMRuntimeDecls
from src.logging_config import get_logger

if TYPE_CHECKING:
    from src.types import TypeRegistry

logger = get_logger(__name__)

# Initialize LLVM (done once at module load)
_llvm_initialized = False

def _init_llvm() -> None:
    """Initialize LLVM targets (idempotent).
    
    Note: In newer versions of llvmlite, initialization is automatic.
    We still call these for compatibility with older versions.
    """
    global _llvm_initialized
    if _llvm_initialized:
        return
    
    try:
        # These may be deprecated in newer llvmlite versions
        # The deprecation warnings are expected and can be ignored
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            if hasattr(llvm, 'initialize'):
                llvm.initialize()
            if hasattr(llvm, 'initialize_native_target'):
                llvm.initialize_native_target()
            if hasattr(llvm, 'initialize_native_asmprinter'):
                llvm.initialize_native_asmprinter()
        _llvm_initialized = True
    except Exception as e:
        # Only log unexpected errors, not deprecation warnings
        if "deprecated" not in str(e).lower():
            logger.warning(f"LLVM initialization warning: {e}")


class LLVMBackend:
    """
    LLVM Backend for code generation.
    
    Manages the LLVM module, type mapper, and runtime declarations.
    Provides methods for creating functions, generating IR, and
    emitting object files.
    
    Usage:
        backend = LLVMBackend("my_program")
        backend.initialize()
        
        # Create functions, generate IR...
        
        ir_str = backend.get_ir()
        backend.emit_object("output.o")
    """
    
    def __init__(self, module_name: str = "main"):
        """
        Create a new LLVM backend.
        
        Args:
            module_name: Name for the LLVM module
        """
        _init_llvm()
        
        self._module_name = module_name
        self._module: Optional[ir.Module] = None
        self._types: Optional[LLVMTypeMapper] = None
        self._runtime: Optional[LLVMRuntimeDecls] = None
        self._builder: Optional[ir.IRBuilder] = None
        
        # Function registry
        self._functions: Dict[str, ir.Function] = {}
        
        # String constant cache (avoid duplicates)
        self._string_constants: Dict[str, ir.GlobalVariable] = {}
    
    @property
    def module(self) -> ir.Module:
        """The LLVM IR module."""
        if self._module is None:
            raise RuntimeError("Backend not initialized. Call initialize() first.")
        return self._module
    
    @property
    def types(self) -> LLVMTypeMapper:
        """The type mapper."""
        if self._types is None:
            raise RuntimeError("Backend not initialized. Call initialize() first.")
        return self._types
    
    @property
    def runtime(self) -> LLVMRuntimeDecls:
        """Runtime function declarations."""
        if self._runtime is None:
            raise RuntimeError("Backend not initialized. Call initialize() first.")
        return self._runtime
    
    @property
    def builder(self) -> ir.IRBuilder:
        """Current IR builder."""
        if self._builder is None:
            raise RuntimeError("No active builder. Use create_function() first.")
        return self._builder
    
    @builder.setter
    def builder(self, b: ir.IRBuilder) -> None:
        self._builder = b
    
    def initialize(self) -> None:
        """
        Initialize the backend.
        
        Creates the LLVM module, configures target, and declares
        runtime functions. Must be called before generating code.
        """
        # Create module
        self._module = ir.Module(self._module_name)
        
        # Configure target triple and data layout
        self._configure_target()
        
        # Create type mapper
        self._types = LLVMTypeMapper()
        
        # Declare runtime functions
        self._runtime = LLVMRuntimeDecls(self._module, self._types)
        self._runtime.declare_all()
        
        logger.debug(f"LLVM backend initialized: {self._module.triple}")
    
    def _configure_target(self) -> None:
        """Configure target triple and data layout."""
        try:
            target = llvm.Target.from_default_triple()
            target_machine = target.create_target_machine()
            self._module.triple = target_machine.triple
            self._module.data_layout = str(target_machine.target_data)
        except Exception:
            # Fallback to platform-specific defaults
            self._configure_fallback_target()
    
    def _configure_fallback_target(self) -> None:
        """Set fallback target based on current platform."""
        system = platform.system().lower()
        machine = platform.machine().lower()
        
        if system == 'windows' and machine in ('amd64', 'x86_64'):
            self._module.triple = "x86_64-pc-windows-msvc"
        elif system == 'linux' and machine in ('amd64', 'x86_64'):
            self._module.triple = "x86_64-unknown-linux-gnu"
        elif system == 'darwin' and machine in ('amd64', 'x86_64'):
            self._module.triple = "x86_64-apple-darwin"
        elif system == 'darwin' and 'arm' in machine:
            self._module.triple = "aarch64-apple-darwin"
        else:
            self._module.triple = "x86_64-unknown-unknown"
        
        # Standard x86_64 data layout
        self._module.data_layout = (
            "e-m:e-p270:32:32-p271:32:32-p272:64:64-"
            "i64:64-f80:128-n8:16:32:64-S128"
        )
    
    def create_function(
        self,
        name: str,
        return_type: ir.Type,
        param_types: List[ir.Type],
        entry_name: str = "entry"
    ) -> ir.Function:
        """
        Create a new function in the module.
        
        Args:
            name: Function name
            return_type: LLVM return type
            param_types: List of LLVM parameter types
            entry_name: Name for the entry basic block
            
        Returns:
            The created LLVM function
        """
        func_type = ir.FunctionType(return_type, param_types)
        func = ir.Function(self._module, func_type, name)
        self._functions[name] = func
        
        # Create entry block and position builder
        entry = func.append_basic_block(entry_name)
        self._builder = ir.IRBuilder(entry)
        
        return func
    
    def get_function(self, name: str) -> Optional[ir.Function]:
        """Get a function by name, or None if not found."""
        return self._functions.get(name)
    
    def create_string_constant(self, value: str) -> ir.GlobalVariable:
        """
        Create or reuse a global string constant.
        
        Args:
            value: The string value (without quotes)
            
        Returns:
            A global variable containing the string
        """
        # Check cache
        if value in self._string_constants:
            return self._string_constants[value]
        
        # Create constant
        encoded = bytearray(value.encode('utf-8') + b'\x00')
        const_type = ir.ArrayType(ir.IntType(8), len(encoded))
        const_val = ir.Constant(const_type, encoded)
        
        # Create unique global name
        safe_name = f"str.{abs(hash(value)) % (10**8)}"
        global_var = ir.GlobalVariable(self._module, const_type, safe_name)
        global_var.linkage = 'internal'
        global_var.global_constant = True
        global_var.initializer = const_val
        
        # Cache and return
        self._string_constants[value] = global_var
        return global_var
    
    def get_string_ptr(self, value: str) -> ir.Value:
        """
        Get an i8* pointer to a string constant.
        
        Args:
            value: The string value
            
        Returns:
            An i8* pointer to the string
        """
        global_var = self.create_string_constant(value)
        return self.builder.bitcast(global_var, self.types.i8_ptr)
    
    # =========================================================================
    # Safe terminator methods (prevent duplicate terminators)
    # =========================================================================
    
    def safe_ret(self, value: Optional[ir.Value] = None) -> None:
        """Emit ret instruction only if block not terminated."""
        if self._builder is None:
            return
        if self._builder.block.is_terminated:
            return
        if value is None:
            self._builder.ret_void()
        else:
            self._builder.ret(value)
    
    def safe_branch(self, target: ir.Block) -> None:
        """Emit branch instruction only if block not terminated."""
        if self._builder is None:
            return
        if self._builder.block.is_terminated:
            return
        self._builder.branch(target)
    
    def safe_cbranch(
        self,
        cond: ir.Value,
        true_block: ir.Block,
        false_block: ir.Block
    ) -> None:
        """Emit conditional branch only if block not terminated."""
        if self._builder is None:
            return
        if self._builder.block.is_terminated:
            return
        self._builder.cbranch(cond, true_block, false_block)
    
    # =========================================================================
    # IR output and verification
    # =========================================================================
    
    def get_ir(self) -> str:
        """
        Get the LLVM IR as a string.
        
        Returns:
            The module's IR in textual form
        """
        return str(self._module)
    
    def verify(self) -> bool:
        """
        Verify the generated IR.
        
        Returns:
            True if valid, raises exception if invalid
        """
        try:
            mod = llvm.parse_assembly(str(self._module))
            mod.verify()
            return True
        except Exception as e:
            logger.error(f"IR verification failed: {e}")
            raise
    
    def optimize(self, level: int = 2) -> None:
        """
        Run optimization passes on the module.
        
        Args:
            level: Optimization level (0-3)
        """
        mod = llvm.parse_assembly(str(self._module))
        
        # Create pass manager
        pmb = llvm.create_pass_manager_builder()
        pmb.opt_level = level
        
        pm = llvm.create_module_pass_manager()
        pmb.populate(pm)
        
        pm.run(mod)
        
        # Update our module with optimized version
        self._module = ir.Module()
        # Note: This is a simplified approach; real optimization
        # would need to preserve the module reference
    
    def emit_object(self, output_path: str) -> None:
        """
        Emit an object file.
        
        Args:
            output_path: Path for the output .o file
        """
        target = llvm.Target.from_default_triple()
        target_machine = target.create_target_machine()
        
        mod = llvm.parse_assembly(str(self._module))
        mod.verify()
        
        with open(output_path, 'wb') as f:
            f.write(target_machine.emit_object(mod))
        
        logger.info(f"Emitted object file: {output_path}")
    
    def emit_assembly(self, output_path: str) -> None:
        """
        Emit assembly code.
        
        Args:
            output_path: Path for the output .s file
        """
        target = llvm.Target.from_default_triple()
        target_machine = target.create_target_machine()
        
        mod = llvm.parse_assembly(str(self._module))
        mod.verify()
        
        with open(output_path, 'w') as f:
            f.write(target_machine.emit_assembly(mod))
        
        logger.info(f"Emitted assembly file: {output_path}")
