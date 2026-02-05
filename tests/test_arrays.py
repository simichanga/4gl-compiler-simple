import sys
from pathlib import Path
import re

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.codegen.codegen import CodeGenerator


def _make_program_with_array(name: str, length: int, elem_type: str = 'INTEGER', define_global=False, define_local=False, write_index=None):
    parts = []
    if define_global:
        parts.append(f"DEFINE g_{name} ARRAY[{length}] OF {elem_type}")
    if define_local:
        parts.append("MAIN")
        parts.append(f"  DEFINE l_{name} ARRAY[{length}] OF {elem_type}")
        # Optional write to an index
        if write_index is not None:
            parts.append(f"  LET l_{name}[{write_index}] = 123")
        parts.append("END MAIN")
    return "\n".join(parts)


def test_parse_array_declaration():
    src = "DEFINE arr ARRAY[10] OF INTEGER"
    lexer = Lexer(src)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    program = parser.parse()

    # Find VariableDecl in program.definitions
    decls = [d for d in program.definitions if getattr(d, 'name', '') == 'arr']
    assert decls, "arr declaration not parsed"
    decl = decls[0]
    assert getattr(decl, 'is_array', False) is True
    assert decl.lower_bound == 1
    assert decl.upper_bound == 10


def test_codegen_global_array():
    src = _make_program_with_array('arr', 8, define_global=True, define_local=False)
    lexer = Lexer(src)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    program = parser.parse()

    cg = CodeGenerator(module_name='test_array_glob')
    module = cg.generate_code(program)

    gv = module.get_global('g_arr')
    assert gv is not None
    # Pointee should be an ArrayType
    ptype = gv.type.pointee
    assert getattr(ptype, '__class__', None).__name__ == 'ArrayType' or getattr(ptype, 'element', None) is not None


def test_codegen_local_array_alloc_and_bounds_check_present():
    # Create a program where we write out of bounds to trigger bounds-check IR
    src = _make_program_with_array('arr', 5, define_global=False, define_local=True, write_index=6)
    lexer = Lexer(src)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    program = parser.parse()

    cg = CodeGenerator(module_name='test_array_local')
    module = cg.generate_code(program)
    ir_text = str(module)

    # Local alloca for l_arr should exist as an array type
    m = re.search(r'%"?l_arr"?\s*=\s*alloca\s+([^\n]+)', ir_text)
    assert m, "No alloca for l_arr found in IR"
    alloca_type_text = m.group(1)
    assert '[5 x' in alloca_type_text or 'ArrayType' in alloca_type_text

    # Bounds-check should emit the diagnostic string and call to exit
    assert 'Array index out of bounds' in ir_text
    # Accept different IR name quoting styles for exit
    assert ('@"exit"' in ir_text) or ('call void @exit' in ir_text) or ('call void @"exit"' in ir_text)
