# src/runtime/build.py
import subprocess
import sys
from pathlib import Path

class RuntimeBuilder:
    def __init__(self):
        self.build_dir = Path(__file__).parent / "build"
        self.build_dir.mkdir(exist_ok=True)
        
    def compile_runtime(self) -> Path:
        """Compile runtime library with minimal flags."""
        runtime_c = Path(__file__).parent / "runtime.c"
        output_file = self.build_dir / "runtime.o"
        
        if not runtime_c.exists():
            raise FileNotFoundError(f"Runtime source not found: {runtime_c}")
        
        # Simple GCC command - remove problematic Windows flags
        cmd = ['gcc', '-c', str(runtime_c), '-o', str(output_file)]
        
        print(f"Compiling runtime...")
        print(f"Command: {' '.join(cmd)}")
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            if result.stderr:
                print(f"Compiler warnings: {result.stderr}")
            
            print(f"Runtime compiled: {output_file}")
            return output_file
            
        except subprocess.CalledProcessError as e:
            print(f"Compilation failed:")
            print(f"Error: {e.stderr}")
            raise RuntimeError(f"Failed to compile runtime")

if __name__ == "__main__":
    builder = RuntimeBuilder()
    builder.compile_runtime()