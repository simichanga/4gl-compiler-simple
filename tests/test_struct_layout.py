import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.pipeline import compile_source
import re


def test_struct_layout_malloc_size():
    src = '''
    RECORD MyRec
      a INTEGER
      b CHAR(3)
    END RECORD

    DEFINE s MyRec

    MAIN
        CALL noop()
    END MAIN

    FUNCTION noop()
    END FUNCTION
    '''
    res = compile_source(src)
    assert res.success
    ir = res.ir_text

    # Since module-level variables are static, there should be no malloc *call*
    assert re.search(r'call\s+i8\*\s+@"?malloc"?', ir) is None
    # Global for `s` should exist
    assert ('@s' in ir) or ('@"s"' in ir)
