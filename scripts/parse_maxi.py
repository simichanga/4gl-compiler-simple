import sys, os
sys.path.insert(0, os.path.abspath('src'))
from lexer.lexer import Lexer
from parser.parser import Parser

s = open('test_cases/maxi.4gl').read()
lex = Lexer(s)
toks = lex.tokenize()
print('Tokens:', [t.type.name for t in toks])
try:
    p = Parser(toks)
    ast = p.parse()
    print('AST parsed successfully')
except Exception:
    import traceback
    traceback.print_exc()
