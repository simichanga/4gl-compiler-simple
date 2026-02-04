# src/runner/executor.py
"""
Program executor for compiled 4GL programs.

Handles running native executables with proper I/O handling,
timeout support, and cross-platform compatibility.
"""

from __future__ import annotations

import os
import subprocess
import sys
import signal
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, List, Dict, IO, Any
from enum import Enum
import time

from src.logging_config import get_logger

logger = get_logger(__name__)


class ExecutionError(Exception):
    """Raised when program execution fails."""
    
    def __init__(
        self, 
        message: str, 
        returncode: int = -1,
        stdout: str = "",
        stderr: str = "",
    ):
        super().__init__(message)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class OutputMode(Enum):
    """How to handle program output."""
    CAPTURE = "capture"      # Capture to strings
    STREAM = "stream"        # Stream to console in real-time
    BOTH = "both"           # Capture and stream


@dataclass
class ExecutionResult:
    """Result of program execution."""
    
    returncode: int
    stdout: str = ""
    stderr: str = ""
    duration_seconds: float = 0.0
    timed_out: bool = False
    signal_name: Optional[str] = None
    
    @property
    def success(self) -> bool:
        """Check if program exited successfully (returncode 0)."""
        return self.returncode == 0
    
    @property
    def output(self) -> str:
        """Get combined stdout and stderr."""
        parts = []
        if self.stdout:
            parts.append(self.stdout)
        if self.stderr:
            parts.append(f"[stderr]\n{self.stderr}")
        return '\n'.join(parts)


class ProgramExecutor:
    """
    Executes compiled 4GL programs.
    
    Features:
    - Cross-platform execution (Windows/Linux/macOS)
    - Timeout support
    - Output capturing or streaming
    - Environment variable control
    - Working directory control
    
    Example:
        executor = ProgramExecutor()
        result = executor.run("output/myprogram")
        print(f"Exit code: {result.returncode}")
        print(f"Output: {result.stdout}")
    """
    
    DEFAULT_TIMEOUT = 30.0  # seconds
    
    def __init__(
        self,
        default_timeout: Optional[float] = None,
        default_output_mode: OutputMode = OutputMode.CAPTURE,
    ):
        """
        Initialize the executor.
        
        Args:
            default_timeout: Default timeout in seconds (None = no timeout)
            default_output_mode: Default mode for handling output
        """
        self.default_timeout = default_timeout
        self.default_output_mode = default_output_mode
    
    @staticmethod
    def _get_executable_path(path: str | Path) -> Path:
        """
        Resolve the executable path, adding .exe on Windows if needed.
        """
        path = Path(path)
        
        if path.exists():
            return path
            
        # On Windows, try adding .exe extension
        if sys.platform == 'win32':
            exe_path = path.with_suffix('.exe')
            if exe_path.exists():
                return exe_path
        
        # Try in current directory without extension
        if path.suffix == '' and sys.platform != 'win32':
            if path.exists():
                return path
                
        raise ExecutionError(f"Executable not found: {path}")
    
    @staticmethod
    def _get_signal_name(signum: int) -> Optional[str]:
        """Get human-readable signal name."""
        if sys.platform == 'win32':
            return None
        try:
            return signal.Signals(signum).name
        except (ValueError, AttributeError):
            return f"signal {signum}"
    
    def run(
        self,
        executable: str | Path,
        args: Optional[List[str]] = None,
        stdin_data: Optional[str] = None,
        timeout: Optional[float] = None,
        env: Optional[Dict[str, str]] = None,
        cwd: Optional[str | Path] = None,
        output_mode: Optional[OutputMode] = None,
    ) -> ExecutionResult:
        """
        Run a compiled program.
        
        Args:
            executable: Path to the executable
            args: Command line arguments to pass
            stdin_data: Data to send to stdin
            timeout: Timeout in seconds (None = use default, 0 = no timeout)
            env: Environment variables (merged with current env)
            cwd: Working directory
            output_mode: How to handle output
            
        Returns:
            ExecutionResult with exit code and output
            
        Raises:
            ExecutionError: If executable not found or execution fails critically
        """
        exe_path = self._get_executable_path(executable)
        output_mode = output_mode or self.default_output_mode
        
        # Build command
        cmd = [str(exe_path)]
        if args:
            cmd.extend(args)
        
        # Build environment
        run_env = os.environ.copy()
        if env:
            run_env.update(env)
        
        # Resolve timeout
        if timeout is None:
            timeout = self.default_timeout
        elif timeout == 0:
            timeout = None
        
        logger.info(f"Executing: {' '.join(cmd)}")
        start_time = time.perf_counter()
        
        try:
            if output_mode == OutputMode.STREAM:
                result = self._run_streaming(cmd, stdin_data, timeout, run_env, cwd)
            elif output_mode == OutputMode.BOTH:
                result = self._run_both(cmd, stdin_data, timeout, run_env, cwd)
            else:  # CAPTURE
                result = self._run_captured(cmd, stdin_data, timeout, run_env, cwd)
                
            result.duration_seconds = time.perf_counter() - start_time
            
            # Check for signals (Unix)
            if result.returncode < 0:
                result.signal_name = self._get_signal_name(-result.returncode)
            
            return result
            
        except subprocess.TimeoutExpired as e:
            duration = time.perf_counter() - start_time
            return ExecutionResult(
                returncode=-1,
                stdout=e.stdout.decode('utf-8', errors='replace') if e.stdout else "",
                stderr=e.stderr.decode('utf-8', errors='replace') if e.stderr else "",
                duration_seconds=duration,
                timed_out=True,
            )
        except OSError as e:
            raise ExecutionError(
                f"Failed to execute {exe_path}: {e}",
                returncode=-1,
            )
    
    def _run_captured(
        self,
        cmd: List[str],
        stdin_data: Optional[str],
        timeout: Optional[float],
        env: Dict[str, str],
        cwd: Optional[str | Path],
    ) -> ExecutionResult:
        """Run with output captured to strings."""
        result = subprocess.run(
            cmd,
            input=stdin_data,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            cwd=cwd,
        )
        
        return ExecutionResult(
            returncode=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )
    
    def _run_streaming(
        self,
        cmd: List[str],
        stdin_data: Optional[str],
        timeout: Optional[float],
        env: Dict[str, str],
        cwd: Optional[str | Path],
    ) -> ExecutionResult:
        """Run with output streamed to console."""
        stdin_pipe = subprocess.PIPE if stdin_data else None
        
        process = subprocess.Popen(
            cmd,
            stdin=stdin_pipe,
            stdout=None,  # Inherit (stream to console)
            stderr=None,  # Inherit (stream to console)
            text=True,
            env=env,
            cwd=cwd,
        )
        
        try:
            if stdin_data:
                process.communicate(input=stdin_data, timeout=timeout)
            else:
                process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            return ExecutionResult(
                returncode=-1,
                timed_out=True,
            )
        
        return ExecutionResult(returncode=process.returncode)
    
    def _run_both(
        self,
        cmd: List[str],
        stdin_data: Optional[str],
        timeout: Optional[float],
        env: Dict[str, str],
        cwd: Optional[str | Path],
    ) -> ExecutionResult:
        """Run with output both captured and streamed."""
        import io
        import threading
        
        stdout_buffer = io.StringIO()
        stderr_buffer = io.StringIO()
        
        def stream_output(pipe: IO, buffer: io.StringIO, output: IO):
            """Read from pipe, write to buffer and output."""
            try:
                for line in iter(pipe.readline, ''):
                    buffer.write(line)
                    output.write(line)
                    output.flush()
            except Exception:
                pass
            finally:
                pipe.close()
        
        process = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE if stdin_data else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
            cwd=cwd,
        )
        
        # Start output threads
        stdout_thread = threading.Thread(
            target=stream_output,
            args=(process.stdout, stdout_buffer, sys.stdout),
        )
        stderr_thread = threading.Thread(
            target=stream_output,
            args=(process.stderr, stderr_buffer, sys.stderr),
        )
        
        stdout_thread.start()
        stderr_thread.start()
        
        try:
            if stdin_data:
                process.stdin.write(stdin_data)
                process.stdin.close()
            
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            stdout_thread.join(timeout=1)
            stderr_thread.join(timeout=1)
            return ExecutionResult(
                returncode=-1,
                stdout=stdout_buffer.getvalue(),
                stderr=stderr_buffer.getvalue(),
                timed_out=True,
            )
        
        stdout_thread.join()
        stderr_thread.join()
        
        return ExecutionResult(
            returncode=process.returncode,
            stdout=stdout_buffer.getvalue(),
            stderr=stderr_buffer.getvalue(),
        )
    
    def run_and_check(
        self,
        executable: str | Path,
        args: Optional[List[str]] = None,
        **kwargs,
    ) -> ExecutionResult:
        """
        Run and raise ExecutionError if the program fails.
        
        Same as run() but raises ExecutionError on non-zero exit.
        """
        result = self.run(executable, args, **kwargs)
        
        if not result.success:
            msg = f"Program exited with code {result.returncode}"
            if result.timed_out:
                msg = "Program timed out"
            elif result.signal_name:
                msg = f"Program killed by {result.signal_name}"
            
            raise ExecutionError(
                msg,
                returncode=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        
        return result


def run_compiled_program(
    executable: str | Path,
    timeout: Optional[float] = None,
    stream_output: bool = True,
) -> int:
    """
    Convenience function to run a compiled program.
    
    Args:
        executable: Path to the executable
        timeout: Timeout in seconds
        stream_output: If True, stream output to console
        
    Returns:
        Exit code of the program
    """
    executor = ProgramExecutor(default_timeout=timeout)
    mode = OutputMode.STREAM if stream_output else OutputMode.CAPTURE
    result = executor.run(executable, output_mode=mode)
    return result.returncode
