#!/usr/bin/env python3
"""
tools/manual_build.py

Convenience script to compile a 4GL source file to LLVM IR using the
new pipeline, lower the IR to an object with `llc`, link with the C
runtime, and run the result interactively using a PTY so stdin is a
real terminal.

Best-practices applied:
- Use the pipeline entrypoint to produce IR (keeps front-end logic)
- Use `llc -relocation-model=pic` to produce PIC objects suitable for PIE
- Compile the runtime with `-fPIC` to allow linking into modern PIE systems
- Prefer `clang` if available to accept IR directly; otherwise use `llc` + `gcc`
- Run the final executable attached to a PTY for correct TTY semantics

Usage:
  python tools/manual_build.py test_cases/ctof.4gl --outdir output/ctof --run

This script is designed for Unix-like systems (WSL, Linux, macOS).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
import os


def find_exe(names):
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def compile_runtime(build_dir: Path) -> Path:
    runtime_c = Path(__file__).parent.parent / 'src' / 'runtime' / 'runtime.c'
    out = build_dir / 'runtime.o'
    build_dir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, 'src/runtime/build.py']
    # Prefer to compile with PIC explicitly to avoid PIE linking issues
    # The helper build.py compiles without flags, so call gcc directly for PIC
    gcc = find_exe(['gcc', 'clang'])
    if not gcc:
        raise SystemExit('No C compiler (gcc/clang) found on PATH')

    cmd = [gcc, '-c', str(runtime_c), '-fPIC', '-o', str(out)]
    print('Compiling runtime:', ' '.join(cmd))
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stdout)
        print(res.stderr, file=sys.stderr)
        raise SystemExit('Failed to compile runtime')
    return out


def write_ir(source: Path, out_ir: Path):
    # Import pipeline module by file location so this script works when
    # `src` is not an importable package (no __init__.py).
    import importlib.util

    repo_root = Path(__file__).resolve().parent.parent
    pipeline_path = repo_root / 'src' / 'pipeline.py'
    if not pipeline_path.exists():
        raise SystemExit(f'Pipeline module not found at {pipeline_path}')

    # Load as 'src.pipeline' so internal imports and dataclass module
    # references resolve correctly.
    mod_name = 'src.pipeline'
    spec = importlib.util.spec_from_file_location(mod_name, str(pipeline_path))
    pipeline = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    # Register in sys.modules before execution to ensure correct module
    # identity for dataclasses and nested imports.
    sys.modules[mod_name] = pipeline
    spec.loader.exec_module(pipeline)

    print(f'Compiling {source} to IR -> {out_ir}')
    # pipeline.compile_file should accept Path or str for file_path/output_path
    try:
        result = pipeline.compile_file(Path(source), output_path=Path(out_ir))
    except Exception as e:
        # Show traceback context for debugging
        import traceback
        print('Pipeline raised an exception:')
        traceback.print_exc()
        raise SystemExit('Pipeline execution failed')

    # If pipeline reported errors, print them for user visibility
    try:
        if not result.success:
            print('Pipeline reported errors:')
            # Print per-stage diagnostics if available
            try:
                for stage, sr in result.stages.items():
                    if sr and getattr(sr, 'errors', None):
                        print(f'  Stage {stage.name}:')
                        for err in sr.errors:
                            print(f'    - {getattr(err, "severity", "ERROR")}: {getattr(err, "message", str(err))}')
            except Exception:
                pass
            # Also print aggregated errors
            try:
                for err in result.all_errors:
                    print(f'  - {getattr(err, "severity", "ERROR")}: {getattr(err, "message", str(err))}')
            except Exception:
                pass

    except Exception:
        pass

    ir_path = None
    if hasattr(result, 'output_ir_path') and result.output_ir_path:
        ir_path = Path(result.output_ir_path)
    elif hasattr(result, 'ir_text') and result.ir_text:
        out_ir.write_text(result.ir_text)
        ir_path = out_ir
    else:
        raise SystemExit('Pipeline failed to produce IR')
    return ir_path


def lower_and_link(ir_path: Path, runtime_obj: Path, out_exe: Path, keep_intermediates: bool = False):
    llc = find_exe(['llc'])
    clang = find_exe(['clang'])
    gcc = find_exe(['gcc'])

    obj_path = ir_path.with_suffix('.o')

    if llc:
        # Lower IR to PIC object
        cmd = [llc, '-filetype=obj', '-relocation-model=pic', str(ir_path), '-o', str(obj_path)]
        print('Running llc:', ' '.join(cmd))
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(res.stdout)
            print(res.stderr, file=sys.stderr)
            raise SystemExit('llc failed')

        # Link with runtime
        linker = gcc or clang
        if not linker:
            raise SystemExit('No linker (gcc/clang) found')
        cmd = [linker, str(obj_path), str(runtime_obj), '-o', str(out_exe)]
        print('Linking:', ' '.join(cmd))
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(res.stdout)
            print(res.stderr, file=sys.stderr)
            raise SystemExit('Link failed')
        return out_exe

    # If llc not available but clang exists, clang can ingest IR directly
    if clang:
        cmd = [clang, str(ir_path), str(runtime_obj), '-o', str(out_exe)]
        print('Linking with clang:', ' '.join(cmd))
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(res.stdout)
            print(res.stderr, file=sys.stderr)
            raise SystemExit('clang link failed')
        return out_exe

    raise SystemExit('No llc or clang found; cannot lower IR')


def run_interactive(exe_path: Path, argv=None):
    argv = argv or [str(exe_path)]
    # On POSIX use pty to spawn interactive process so stdin is a TTY
    if os.name != 'nt':
        import pty
        print('Running interactively with PTY:', ' '.join(argv))
        try:
            pty.spawn(argv)
        except Exception as e:
            raise
    else:
        # On Windows fallback to subprocess (may not provide PTY semantics)
        subprocess.run(argv)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('source', help='4GL source file')
    p.add_argument('--outdir', default=None, help='Output directory for IR and intermediates')
    p.add_argument('--run', action='store_true', help='Run the produced executable attached to a PTY')
    p.add_argument('--keep', action='store_true', help='Keep intermediates')
    args = p.parse_args()

    source = Path(args.source)
    if not source.exists():
        raise SystemExit(f'Source file not found: {source}')

    outdir = Path(args.outdir) if args.outdir else Path('output') / source.stem
    outdir.mkdir(parents=True, exist_ok=True)

    ir_path = outdir / 'output.ll'
    exe_path = outdir / source.stem

    # 1) produce IR
    produced_ir = write_ir(source, ir_path)
    print('IR produced at:', produced_ir)

    # 2) compile runtime
    runtime_obj = compile_runtime(outdir)
    print('Runtime object at:', runtime_obj)

    # 3) lower & link
    exe = lower_and_link(produced_ir, runtime_obj, exe_path, keep_intermediates=args.keep)
    print('Executable produced:', exe)

    # 4) run interactively if requested
    if args.run:
        run_interactive(exe)


if __name__ == '__main__':
    main()
