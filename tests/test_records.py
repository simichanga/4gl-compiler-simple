# tests/test_records.py
"""
Tests for RECORD parsing and semantic registration.
"""
import sys
from pathlib import Path

# Make project root importable so `src` package can be imported
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer


def test_parse_record_def():
    src = """
RECORD MyRec
  a INTEGER
  b CHAR(10)
END RECORD

DEFINE r MyRec
"""
    src = src.strip()
    lexer = Lexer(src)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    program = parser.parse()

    # Find a RecordDef in program.definitions
    recs = [d for d in program.definitions if type(d).__name__ == 'RecordDef']
    assert len(recs) == 1
    rec = recs[0]
    assert rec.name == 'MyRec'
    assert len(rec.fields) == 2
    assert rec.fields[0].name == 'a'
    assert rec.fields[0].type_name.upper() == 'INTEGER'
    assert rec.fields[1].name == 'b'
    assert rec.fields[1].type_name.upper() == 'CHAR'


def test_semantic_register_record():
    src = """
RECORD Person
  id INTEGER
  name CHAR(20)
END RECORD

DEFINE p Person
"""
    src = src.strip()
    lexer = Lexer(src)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    program = parser.parse()

    analyzer = SemanticAnalyzer()
    result = analyzer.analyze(program)

    # Type registry should contain 'PERSON'
    assert result.types.has_type('Person') or result.types.has_type('PERSON')
