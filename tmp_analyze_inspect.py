import sys, os
sys.path.insert(0, os.path.abspath('.'))
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer

src = (
    "FUNCTION f()\n"
    "DEFINE s CHAR(10)\n"
    "LET s = \"hi\"\n"
    "RETURN s\n"
    "END FUNCTION\n"
)

from src.lexer.lexer import Lexer
lexer = Lexer(src)
tokens = lexer.tokenize()
parser = Parser(tokens)
ast = parser.parse()

analyzer = SemanticAnalyzer()
res = analyzer.analyze(ast)
print('warnings:', res.warnings)
print('errors:', [e.message for e in res.errors])
# Inspect function locals and the return statement
prog = ast
func = next((d for d in prog.definitions if getattr(d, 'name', '') == 'f'), None)
print('func.locals', getattr(func, 'locals', None))
ret = next((s for s in func.body if s.__class__.__name__ == 'ReturnStatement'), None)
print('return expr type', type(ret.expression), getattr(ret.expression, 'name', None))

# Inspect symbol table during analysis result
symbols = res.symbols
# Attempt to find local symbol by scanning scopes
found = None
for scope, sym in symbols.global_scope.all_symbols():
    if hasattr(sym, 'name') and sym.name.upper() == 'S':
        found = sym
        break
print('found in global traversal:', found)
try:
    from src.types.primitives import CharType
    if found is not None:
        decl = getattr(found, 'declared_type', None)
        print('declared_type repr:', decl)
        print('declared_type class:', type(decl))
        print('isinstance(decl, CharType):', isinstance(decl, CharType))
        print('CharType class object:', CharType)
except Exception as e:
    print('chartype inspect error', e)

