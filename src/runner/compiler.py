# src/runner/compiler.py
"""
Native compiler for LLVM IR.

Handles the compilation of LLVM IR to native executables using available
system compilers (clang preferred, gcc as fallback).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional, List, Sequence

from src.logging_config import get_logger

logger = get_logger(__name__)


class OptimizationLevel(Enum):
    """Optimization levels for compilation."""
    DEBUG = 0      # -O0 with debug symbols
    RELEASE = 2    # -O2 balanced
    FAST = 3       # -O3 aggressive


class CompilerError(Exception):
    """Raised when compilation fails."""
    
    def __init__(self, message: str, stderr: str = "", returncode: int = 1):
        super().__init__(message)
        self.stderr = stderr
        self.returncode = returncode


@dataclass
class CompilationResult:
    """Result of a successful compilation."""
    
    executable_path: Path
    ir_path: Optional[Path] = None
    object_path: Optional[Path] = None
    runtime_path: Optional[Path] = None
    compiler_used: str = ""
    optimization_level: OptimizationLevel = OptimizationLevel.DEBUG
    warnings: List[str] = field(default_factory=list)
    
    @property
    def success(self) -> bool:
        """Check if executable was created."""
        return self.executable_path.exists()


class NativeCompiler:
    """
    Compiles LLVM IR to native executables.
    
    Features:
    - Auto-detects available compiler (clang preferred, gcc fallback)
    - Handles runtime library compilation and linking
    - Cross-platform support (Windows/Linux/macOS)
    - Configurable optimization levels
    - Clean temporary file management
    
    Example:
        compiler = NativeCompiler()
        result = compiler.compile(ir_code, output_path="build/myprogram")
        if result.success:
            print(f"Built: {result.executable_path}")
    """
    
    # Compiler preference order
    COMPILER_PREFERENCE = ['clang', 'gcc', 'cc']
    
    def __init__(
        self, 
        runtime_dir: Optional[Path] = None,
        build_dir: Optional[Path] = None,
    ):
        """
        Initialize the native compiler.
        
        Args:
            runtime_dir: Directory containing runtime.c (defaults to src/runtime)
            build_dir: Directory for intermediate build files (defaults to temp)
        """
        self._compiler: Optional[str] = None
        self._runtime_dir = runtime_dir or self._default_runtime_dir()
        self._build_dir = build_dir
        self._cached_runtime_obj: Optional[Path] = None
        
    @staticmethod
    def _default_runtime_dir() -> Path:
        """Get the default runtime directory."""
        # Navigate from src/runner to src/runtime
        return Path(__file__).parent.parent / "runtime"
    
    def _find_compiler(self) -> str:
        """
        Find an available C compiler.
        
        Returns:
            Name of the compiler executable.
            
        Raises:
            CompilerError: If no compiler is found.
        """
        if self._compiler:
            return self._compiler
            
        # On Windows prefer `gcc` (MinGW) if available because clang may
        # be configured to use MSVC headers which aren't available.
        import platform
        pref = list(self.COMPILER_PREFERENCE)
        if platform.system() == 'Windows' and shutil.which('gcc'):
            # Move gcc to front if present
            pref = ['gcc'] + [c for c in pref if c != 'gcc']

        for compiler in pref:
            path = shutil.which(compiler)
            if path:
                self._compiler = compiler
                logger.info(f"Using compiler: {compiler} ({path})")
                return compiler
                
        raise CompilerError(
            "No C compiler found. Please install clang or gcc.\n"
            "  Windows: Install LLVM/Clang or MinGW-w64\n"
            "  Linux: sudo apt install clang or sudo apt install gcc\n"
            "  macOS: xcode-select --install"
        )
    
    def _get_optimization_flags(self, level: OptimizationLevel) -> List[str]:
        """Get compiler flags for optimization level."""
        if level == OptimizationLevel.DEBUG:
            return ['-O0', '-g']
        elif level == OptimizationLevel.RELEASE:
            return ['-O2']
        else:  # FAST
            return ['-O3']
    
    def _get_platform_flags(self) -> List[str]:
        """Get platform-specific compiler flags."""
        import platform
        flags = []
        
        if platform.system() == 'Windows':
            # Windows-specific flags
            flags.extend(['-D_CRT_SECURE_NO_WARNINGS'])
        else:
            # On Unix-like systems, produce position-independent executables by
            # default (modern distros enable PIE). Ensure codegen and linking
            # are compatible by requesting PIE for compilation where needed.
            flags.extend(['-fPIE'])
        
        return flags
    
    def _get_executable_extension(self) -> str:
        """Get the appropriate executable extension for the platform."""
        import platform
        return '.exe' if platform.system() == 'Windows' else ''
    
    def _compile_runtime(self, build_dir: Path) -> Path:
        """
        Compile the runtime library to an object file.
        
        Args:
            build_dir: Directory to place the compiled object file.
            
        Returns:
            Path to the compiled runtime object file.
        """
        # Check cache first
        if self._cached_runtime_obj and self._cached_runtime_obj.exists():
            return self._cached_runtime_obj
            
        runtime_c = self._runtime_dir / "runtime.c"
        if not runtime_c.exists():
            raise CompilerError(f"Runtime source not found: {runtime_c}")
            
        runtime_obj = build_dir / "runtime.o"
        compiler = self._find_compiler()
        
        cmd = [
            compiler,
            '-c',           # Compile only, don't link
            '-O2',          # Runtime should always be optimized
            str(runtime_c),
            '-o', str(runtime_obj),
        ]
        cmd.extend(self._get_platform_flags())
        
        logger.debug(f"Compiling runtime: {' '.join(cmd)}")
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
        )
        
        if result.returncode != 0:
            raise CompilerError(
                f"Failed to compile runtime library",
                stderr=result.stderr,
                returncode=result.returncode,
            )
        
        self._cached_runtime_obj = runtime_obj
        return runtime_obj
    
    def compile(
        self,
        ir_code: str,
        output_path: str | Path,
        optimization: OptimizationLevel = OptimizationLevel.DEBUG,
        keep_intermediates: bool = False,
    ) -> CompilationResult:
        """
        Compile LLVM IR to a native executable.
        
        Args:
            ir_code: LLVM IR code as a string
            output_path: Path for the output executable (extension added automatically)
            optimization: Optimization level
            keep_intermediates: If True, keep intermediate .ll and .o files
            
        Returns:
            CompilationResult with paths to generated files
            
        Raises:
            CompilerError: If compilation fails
        """
        output_path = Path(output_path)
        output_dir = output_path.parent
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Ensure proper executable extension
        exe_path = output_path.with_suffix(self._get_executable_extension())
        if output_path.suffix == self._get_executable_extension():
            exe_path = output_path
        elif output_path.suffix == '':
            exe_path = Path(str(output_path) + self._get_executable_extension())
        
        # Setup build directory
        if self._build_dir:
            build_dir = self._build_dir
            build_dir.mkdir(parents=True, exist_ok=True)
            cleanup_build = False
        else:
            build_dir = Path(tempfile.mkdtemp(prefix='4gl_build_'))
            cleanup_build = not keep_intermediates
        
        try:
            # Write IR to file
            ir_path = output_dir / f"{output_path.stem}.ll" if keep_intermediates else build_dir / "program.ll"
            ir_path.write_text(ir_code, encoding='utf-8')
            
            # Compile runtime
            runtime_obj = self._compile_runtime(build_dir)
            
            # Compile and link
            compiler = self._find_compiler()

            # If using gcc (which doesn't accept LLVM IR directly), use `llc`
            # to lower IR to an object file, then link with gcc.
            if compiler in ('gcc', 'cc'):
                llc = shutil.which('llc')
                clang_path = shutil.which('clang')

                if llc:
                    obj_path = build_dir / 'program.o'
                    # Request PIC objects from llc so they can be linked into
                    # a PIE executable without relocation errors.
                    llc_cmd = [llc, '-filetype=obj', '-relocation-model=pic', str(ir_path), '-o', str(obj_path)]
                    logger.info(f"Running llc: {' '.join(llc_cmd)}")
                    llc_res = subprocess.run(llc_cmd, capture_output=True, text=True)
                    if llc_res.returncode != 0:
                        raise CompilerError(
                            "Failed to lower IR to object with llc",
                            stderr=llc_res.stderr,
                            returncode=llc_res.returncode,
                        )

                    cmd = [
                        compiler,
                        str(obj_path),
                        str(runtime_obj),
                        '-o', str(exe_path),
                    ]
                elif clang_path:
                    logger.info('`llc` not found; falling back to clang for IR consumption')
                    compiler = 'clang'
                    cmd = [
                        compiler,
                        str(ir_path),
                        str(runtime_obj),
                        '-o', str(exe_path),
                    ]
                else:
                    raise CompilerError(
                        "`llc` (LLVM static compiler) not found. Install LLVM tools or use clang."
                    )
            else:
                # Many compilers (clang) can accept LLVM IR directly
                cmd = [
                    compiler,
                    str(ir_path),
                    str(runtime_obj),
                    '-o', str(exe_path),
                ]

            cmd.extend(self._get_optimization_flags(optimization))
            cmd.extend(self._get_platform_flags())

            logger.info(f"Compiling: {' '.join(cmd)}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
            )
            
            warnings = []
            if result.stderr:
                # Parse warnings from stderr
                for line in result.stderr.strip().split('\n'):
                    if line and 'warning' in line.lower():
                        warnings.append(line)
            
            if result.returncode != 0:
                raise CompilerError(
                    f"Compilation failed",
                    stderr=result.stderr,
                    returncode=result.returncode,
                )
            
            return CompilationResult(
                executable_path=exe_path,
                ir_path=ir_path if keep_intermediates else None,
                runtime_path=runtime_obj if keep_intermediates else None,
                compiler_used=compiler,
                optimization_level=optimization,
                warnings=warnings,
            )
            
        finally:
            if cleanup_build and build_dir.exists():
                shutil.rmtree(build_dir, ignore_errors=True)
    
    def compile_ir_file(
        self,
        ir_file: str | Path,
        output_path: Optional[str | Path] = None,
        optimization: OptimizationLevel = OptimizationLevel.DEBUG,
    ) -> CompilationResult:
        """
        Compile an existing LLVM IR file to executable.
        
        Args:
            ir_file: Path to the .ll file
            output_path: Output path (defaults to same location as IR file)
            optimization: Optimization level
            
        Returns:
            CompilationResult
        """
        ir_file = Path(ir_file)
        if not ir_file.exists():
            raise CompilerError(f"IR file not found: {ir_file}")
            
        ir_code = ir_file.read_text(encoding='utf-8')
        
        if output_path is None:
            output_path = ir_file.with_suffix('')
            
        return self.compile(
            ir_code=ir_code,
            output_path=output_path,
            optimization=optimization,
            keep_intermediates=True,
        )
    
    @classmethod
    def is_available(cls) -> bool:
        """Check if a C compiler is available on the system."""
        for compiler in cls.COMPILER_PREFERENCE:
            if shutil.which(compiler):
                return True
        return False
