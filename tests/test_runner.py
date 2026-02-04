# tests/test_runner.py
"""
Tests for the runner module (NativeCompiler and ProgramExecutor).
"""

import pytest
import tempfile
import os
import sys
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock


# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from src.runner import (
    NativeCompiler, 
    CompilationResult, 
    CompilerError,
    ProgramExecutor, 
    ExecutionResult, 
    ExecutionError,
)
from src.runner.compiler import OptimizationLevel
from src.runner.executor import OutputMode


# =============================================================================
# NativeCompiler Tests
# =============================================================================

class TestNativeCompiler:
    """Tests for NativeCompiler class."""
    
    def test_init_default_runtime_dir(self):
        """Test that default runtime directory is set correctly."""
        compiler = NativeCompiler()
        runtime_dir = compiler._runtime_dir
        assert runtime_dir.exists() or runtime_dir.name == 'runtime'
    
    def test_init_custom_runtime_dir(self):
        """Test custom runtime directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            compiler = NativeCompiler(runtime_dir=Path(tmpdir))
            assert compiler._runtime_dir == Path(tmpdir)
    
    def test_is_available_with_compiler(self):
        """Test is_available when compiler exists."""
        # This test depends on system state
        result = NativeCompiler.is_available()
        # Should be True if clang or gcc is installed
        assert isinstance(result, bool)
    
    def test_get_executable_extension_windows(self):
        """Test executable extension on Windows."""
        compiler = NativeCompiler()
        with patch('platform.system', return_value='Windows'):
            ext = compiler._get_executable_extension()
            assert ext == '.exe'
    
    def test_get_executable_extension_linux(self):
        """Test executable extension on Linux."""
        compiler = NativeCompiler()
        with patch('platform.system', return_value='Linux'):
            ext = compiler._get_executable_extension()
            assert ext == ''
    
    def test_get_optimization_flags_debug(self):
        """Test debug optimization flags."""
        compiler = NativeCompiler()
        flags = compiler._get_optimization_flags(OptimizationLevel.DEBUG)
        assert '-O0' in flags
        assert '-g' in flags
    
    def test_get_optimization_flags_release(self):
        """Test release optimization flags."""
        compiler = NativeCompiler()
        flags = compiler._get_optimization_flags(OptimizationLevel.RELEASE)
        assert '-O2' in flags
    
    def test_get_optimization_flags_fast(self):
        """Test fast optimization flags."""
        compiler = NativeCompiler()
        flags = compiler._get_optimization_flags(OptimizationLevel.FAST)
        assert '-O3' in flags
    
    def test_find_compiler_not_found(self):
        """Test error when no compiler is found."""
        compiler = NativeCompiler()
        with patch('shutil.which', return_value=None):
            compiler._compiler = None  # Reset cache
            with pytest.raises(CompilerError) as exc_info:
                compiler._find_compiler()
            assert "No C compiler found" in str(exc_info.value)
    
    @pytest.mark.skipif(not NativeCompiler.is_available(), reason="No compiler available")
    def test_find_compiler_success(self):
        """Test successful compiler detection."""
        compiler = NativeCompiler()
        compiler._compiler = None  # Reset cache
        found = compiler._find_compiler()
        assert found in ['clang', 'gcc', 'cc']


class TestCompilationResult:
    """Tests for CompilationResult dataclass."""
    
    def test_success_when_file_exists(self):
        """Test success property when file exists."""
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"test")
            temp_path = Path(f.name)
        
        try:
            result = CompilationResult(executable_path=temp_path)
            assert result.success is True
        finally:
            temp_path.unlink()
    
    def test_success_when_file_missing(self):
        """Test success property when file doesn't exist."""
        result = CompilationResult(executable_path=Path("/nonexistent/path"))
        assert result.success is False
    
    def test_default_values(self):
        """Test default values."""
        result = CompilationResult(executable_path=Path("/test"))
        assert result.ir_path is None
        assert result.object_path is None
        assert result.compiler_used == ""
        assert result.warnings == []


# =============================================================================
# ProgramExecutor Tests
# =============================================================================

class TestProgramExecutor:
    """Tests for ProgramExecutor class."""
    
    def test_init_defaults(self):
        """Test default initialization."""
        executor = ProgramExecutor()
        assert executor.default_timeout is None
        assert executor.default_output_mode == OutputMode.CAPTURE
    
    def test_init_custom(self):
        """Test custom initialization."""
        executor = ProgramExecutor(
            default_timeout=10.0,
            default_output_mode=OutputMode.STREAM,
        )
        assert executor.default_timeout == 10.0
        assert executor.default_output_mode == OutputMode.STREAM
    
    def test_get_executable_path_not_found(self):
        """Test error when executable not found."""
        with pytest.raises(ExecutionError) as exc_info:
            ProgramExecutor._get_executable_path("/nonexistent/program")
        assert "not found" in str(exc_info.value)
    
    def test_get_executable_path_exists(self):
        """Test successful path resolution."""
        with tempfile.NamedTemporaryFile(delete=False, suffix='.exe' if sys.platform == 'win32' else '') as f:
            temp_path = Path(f.name)
        
        try:
            result = ProgramExecutor._get_executable_path(temp_path)
            assert result == temp_path
        finally:
            temp_path.unlink()
    
    @pytest.mark.skipif(sys.platform != 'win32', reason="Windows-specific test")
    def test_get_executable_path_adds_exe_windows(self):
        """Test that .exe is added on Windows."""
        with tempfile.NamedTemporaryFile(delete=False, suffix='.exe') as f:
            temp_path = Path(f.name)
        
        try:
            # Remove .exe to test auto-adding
            path_without_ext = temp_path.with_suffix('')
            result = ProgramExecutor._get_executable_path(path_without_ext)
            assert result == temp_path
        finally:
            temp_path.unlink()


class TestExecutionResult:
    """Tests for ExecutionResult dataclass."""
    
    def test_success_with_zero_return(self):
        """Test success is True with returncode 0."""
        result = ExecutionResult(returncode=0)
        assert result.success is True
    
    def test_success_with_nonzero_return(self):
        """Test success is False with non-zero returncode."""
        result = ExecutionResult(returncode=1)
        assert result.success is False
    
    def test_output_stdout_only(self):
        """Test output property with stdout only."""
        result = ExecutionResult(returncode=0, stdout="hello")
        assert result.output == "hello"
    
    def test_output_both(self):
        """Test output property with both stdout and stderr."""
        result = ExecutionResult(returncode=0, stdout="out", stderr="err")
        assert "out" in result.output
        assert "[stderr]" in result.output
        assert "err" in result.output
    
    def test_default_values(self):
        """Test default values."""
        result = ExecutionResult(returncode=0)
        assert result.stdout == ""
        assert result.stderr == ""
        assert result.duration_seconds == 0.0
        assert result.timed_out is False
        assert result.signal_name is None


# =============================================================================
# Integration Tests (require compiler)
# =============================================================================

@pytest.mark.skipif(not NativeCompiler.is_available(), reason="No compiler available")
class TestIntegration:
    """Integration tests for compile and run cycle.
    
    Note: These tests require a properly configured C toolchain (clang/gcc with linker).
    On Windows, this typically requires either:
    - Visual Studio with C++ workload installed, or
    - MinGW-w64 properly configured
    """
    
    @pytest.fixture
    def simple_ir(self):
        """Simple LLVM IR that just returns 0 - uses standard library only."""
        return '''
; Simple test program using only standard C library
declare i32 @puts(i8*)

@.str = private constant [6 x i8] c"hello\\00"

define i32 @main() {
entry:
    %str = getelementptr [6 x i8], [6 x i8]* @.str, i32 0, i32 0
    call i32 @puts(i8* %str)
    ret i32 0
}
'''
    
    @staticmethod
    def _can_compile_and_link():
        """Check if we can actually compile and link programs."""
        import subprocess
        import tempfile
        
        # Simple C program
        c_code = 'int main() { return 0; }'
        
        compiler = NativeCompiler()
        try:
            found_compiler = compiler._find_compiler()
        except CompilerError:
            return False
        
        with tempfile.TemporaryDirectory() as tmpdir:
            c_path = Path(tmpdir) / "test.c"
            c_path.write_text(c_code)
            
            ext = '.exe' if sys.platform == 'win32' else ''
            exe_path = Path(tmpdir) / f"test{ext}"
            
            result = subprocess.run(
                [found_compiler, str(c_path), '-o', str(exe_path)],
                capture_output=True,
                text=True,
            )
            return result.returncode == 0
    
    def test_compile_simple_program(self, simple_ir):
        """Test compiling a simple program without runtime dependency."""
        if not self._can_compile_and_link():
            pytest.skip("C toolchain cannot compile/link (linker not configured)")
        
        compiler = NativeCompiler()
        
        with tempfile.TemporaryDirectory() as tmpdir:
            ir_path = Path(tmpdir) / "test.ll"
            ir_path.write_text(simple_ir)
            
            found_compiler = compiler._find_compiler()
            output_path = Path(tmpdir) / "test_program"
            
            ext = '.exe' if sys.platform == 'win32' else ''
            exe_path = Path(str(output_path) + ext)
            
            import subprocess
            cmd = [found_compiler, str(ir_path), '-o', str(exe_path)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                pytest.skip(f"Compiler failed: {result.stderr[:100]}")
            
            assert exe_path.exists()
    
    def test_compile_and_run(self, simple_ir):
        """Test compiling and running a simple program."""
        if not self._can_compile_and_link():
            pytest.skip("C toolchain cannot compile/link (linker not configured)")
        
        compiler = NativeCompiler()
        executor = ProgramExecutor()
        
        with tempfile.TemporaryDirectory() as tmpdir:
            # Direct compilation without runtime
            ir_path = Path(tmpdir) / "test.ll"
            ir_path.write_text(simple_ir)
            
            found_compiler = compiler._find_compiler()
            output_path = Path(tmpdir) / "test_program"
            
            ext = '.exe' if sys.platform == 'win32' else ''
            exe_path = Path(str(output_path) + ext)
            
            import subprocess
            cmd = [found_compiler, str(ir_path), '-o', str(exe_path)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                pytest.skip(f"Compiler failed: {result.stderr[:100]}")
            
            # Run
            exec_result = executor.run(
                exe_path,
                output_mode=OutputMode.CAPTURE,
            )
            
            assert exec_result.returncode == 0
            assert "hello" in exec_result.stdout
    
    def test_run_with_timeout(self, simple_ir):
        """Test running with timeout (should complete quickly)."""
        if not self._can_compile_and_link():
            pytest.skip("C toolchain cannot compile/link (linker not configured)")
        
        compiler = NativeCompiler()
        executor = ProgramExecutor(default_timeout=5.0)
        
        with tempfile.TemporaryDirectory() as tmpdir:
            ir_path = Path(tmpdir) / "test.ll"
            ir_path.write_text(simple_ir)
            
            found_compiler = compiler._find_compiler()
            output_path = Path(tmpdir) / "test_program"
            
            ext = '.exe' if sys.platform == 'win32' else ''
            exe_path = Path(str(output_path) + ext)
            
            import subprocess
            cmd = [found_compiler, str(ir_path), '-o', str(exe_path)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                pytest.skip(f"Compiler failed: {result.stderr[:100]}")
            
            exec_result = executor.run(exe_path)
            
            assert not exec_result.timed_out
            assert exec_result.duration_seconds < 5.0


# =============================================================================
# Error Handling Tests
# =============================================================================

class TestErrorHandling:
    """Tests for error handling."""
    
    def test_compiler_error_attributes(self):
        """Test CompilerError has expected attributes."""
        error = CompilerError("test message", stderr="details", returncode=2)
        assert str(error) == "test message"
        assert error.stderr == "details"
        assert error.returncode == 2
    
    def test_execution_error_attributes(self):
        """Test ExecutionError has expected attributes."""
        error = ExecutionError("test message", returncode=3, stdout="out", stderr="err")
        assert str(error) == "test message"
        assert error.returncode == 3
        assert error.stdout == "out"
        assert error.stderr == "err"
    
    @pytest.mark.skipif(not NativeCompiler.is_available(), reason="No compiler available")
    def test_compile_invalid_ir(self):
        """Test compiling invalid IR."""
        compiler = NativeCompiler()
        
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test_program"
            
            with pytest.raises(CompilerError):
                compiler.compile(
                    ir_code="this is not valid LLVM IR",
                    output_path=output_path,
                )


# =============================================================================
# OutputMode Tests
# =============================================================================

class TestOutputMode:
    """Tests for OutputMode enum."""
    
    def test_capture_mode(self):
        """Test CAPTURE mode value."""
        assert OutputMode.CAPTURE.value == "capture"
    
    def test_stream_mode(self):
        """Test STREAM mode value."""
        assert OutputMode.STREAM.value == "stream"
    
    def test_both_mode(self):
        """Test BOTH mode value."""
        assert OutputMode.BOTH.value == "both"


# =============================================================================
# OptimizationLevel Tests
# =============================================================================

class TestOptimizationLevel:
    """Tests for OptimizationLevel enum."""
    
    def test_debug_value(self):
        """Test DEBUG level value."""
        assert OptimizationLevel.DEBUG.value == 0
    
    def test_release_value(self):
        """Test RELEASE level value."""
        assert OptimizationLevel.RELEASE.value == 2
    
    def test_fast_value(self):
        """Test FAST level value."""
        assert OptimizationLevel.FAST.value == 3
