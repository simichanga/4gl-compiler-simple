#!/usr/bin/env python3
"""
tools/run4gl.py

Convenient runner for the 4GL compiler.

Usage examples:
  python tools/run4gl.py list
  python tools/run4gl.py ir test_cases/basic_program.4gl
  python tools/run4gl.py compile test_cases/basic_program.4gl
  python tools/run4gl.py run test_cases/basic_program.4gl
  python tools/run4gl.py interactive

This script calls into `src` code (Compiler / CompilationEngine) so it should
be run from the repository root (or add the repo `src` to PYTHONPATH).
"""
from __future__ import annotations

import argparse
import glob
import os
import subprocess
import sys
from pathlib import Path
from typing import List


def ensure_src_on_path() -> None:
    # Add repo `src` to sys.path so imports work when running from repo root
    repo_root = Path(__file__).resolve().parents[1]
    src_path = str((repo_root / 'src').resolve())
    if src_path not in sys.path:
        sys.path.insert(0, src_path)


def list_cases() -> List[Path]:
    p = Path('test_cases')
    return sorted(p.glob('*.4gl')) if p.exists() else []


def emit_ir(source: Path, standalone: bool = False) -> Path:
    ensure_src_on_path()
    from main import Compiler

    compiler = Compiler()
    src_text = source.read_text(encoding='utf-8')
    ir_text = compiler.compile_to_ir(src_text, standalone=standalone)

    out_dir = Path('output') / source.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / 'output.ll'
    out_file.write_text(ir_text, encoding='utf-8')
    print(f"Wrote LLVM IR to: {out_file}")
    return out_file


def compile_executable(source: Path, output_name: str | None = None) -> Path:
    ensure_src_on_path()
    from main import Compiler
    from codegen.codegen import CompilationEngine

    compiler = Compiler()
    src_text = source.read_text(encoding='utf-8')
    ir_text = compiler.compile_to_ir(src_text, standalone=False)

    out_dir = Path('output') / source.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    exe_name = output_name or source.stem
    exe_path = out_dir / exe_name

    engine = CompilationEngine()
    try:
        engine.compile_to_executable(ir_text, str(exe_path), build_type='debug')
        print(f"Built executable: {exe_path}")
    except Exception as e:
        print(f"Failed to build executable: {e}")
        # Fallback: write IR for debugging
        ir_file = exe_path.with_suffix('.ll')
        ir_file.write_text(ir_text, encoding='utf-8')
        print(f"Saved IR as fallback: {ir_file}")
    return exe_path


def run_executable(source: Path) -> int:
    out_dir = Path('output') / source.stem
    exe = out_dir / source.stem

    # On Windows, executable might be .exe
    if not exe.exists() and (exe.with_suffix('.exe')).exists():
        exe = exe.with_suffix('.exe')

    if not exe.exists():
        print("Executable not found — attempting to build first.")
        compile_executable(source)

    if not exe.exists():
        print("No executable available. You can run with Docker: 'docker-compose run --rm run <file>'")
        return 1

    print(f"Running: {exe}")
    try:
        result = subprocess.run([str(exe)], check=False)
        return result.returncode
    except Exception as e:
        print(f"Failed to run executable: {e}")
        return 1


def interactive_menu() -> None:
    cases = list_cases()
    if not cases:
        print("No .4gl files found in test_cases/")
        return

    print("Available .4gl test cases:")
    for i, c in enumerate(cases, 1):
        print(f"  {i}. {c}")

    try:
        sel = int(input("Select file [number]: ")) - 1
    except Exception:
        print("Invalid selection")
        return

    if sel < 0 or sel >= len(cases):
        print("Selection out of range")
        return

    source = cases[sel]
    print(f"Selected: {source}")
    print("Actions: 1) Emit IR  2) Compile executable  3) Run executable  4) Cancel")
    action = input("Choose action [1-4]: ").strip()
    if action == '1':
        emit_ir(source)
    elif action == '2':
        compile_executable(source)
    elif action == '3':
        rc = run_executable(source)
        print(f"Process exited with code {rc}")
    else:
        print("Cancelled")


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='run4gl', description='Convenient runner for 4GL compiler')
    sub = parser.add_subparsers(dest='cmd')

    sub.add_parser('list', help='List .4gl test cases')

    p_ir = sub.add_parser('ir', help='Emit LLVM IR for a source file')
    p_ir.add_argument('source', type=str)
    p_ir.add_argument('--standalone', action='store_true')

    p_compile = sub.add_parser('compile', help='Compile source to executable')
    p_compile.add_argument('source', type=str)
    p_compile.add_argument('--name', type=str, help='Output executable name (optional)')

    p_run = sub.add_parser('run', help='Run compiled executable (builds first if needed)')
    p_run.add_argument('source', type=str)

    sub.add_parser('interactive', help='Interactive menu')

    args = parser.parse_args(argv)

    if args.cmd == 'list':
        for p in list_cases():
            print(p)
        return 0

    if args.cmd == 'ir':
        src = Path(args.source)
        if not src.exists():
            print(f"Source not found: {src}")
            return 1
        emit_ir(src, standalone=args.standalone)
        return 0

    if args.cmd == 'compile':
        src = Path(args.source)
        if not src.exists():
            print(f"Source not found: {src}")
            return 1
        compile_executable(src, output_name=args.name)
        return 0

    if args.cmd == 'run':
        src = Path(args.source)
        if not src.exists():
            print(f"Source not found: {src}")
            return 1
        return run_executable(src)

    # Default: interactive
    interactive_menu()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
