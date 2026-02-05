import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.pipeline import compile_source


def test_struct_layout_malloc_size():
    src = '''
    RECORD MyRec
      a INTEGER
      b CHAR(3)
    END RECORD

    DEFINE DYNAMIC s MyRec

    MAIN
        CALL noop()
    END MAIN

    FUNCTION noop()
    END FUNCTION
    '''
    res = compile_source(src)
    assert res.success
    ir = res.ir_text

    # Expected size calculation: INTEGER=4, CHAR(3)=3, struct alignment=max(4,1)=4
    # Offsets: a@0(4), b@4(3) -> total 7 -> padded to 8
    expected_size = 8

    # Look for malloc called with expected_size in the generated IR
    # e.g., call i8* @malloc(i64 8)
    assert f'malloc' in ir
    assert f' i64 {expected_size}' in ir or f'i64 {expected_size}' in ir
