import traceback
from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.codegen.codegen import CodeGenerator

src_text = '''
MAIN
    DEFINE x INTEGER
    LET x = 5
    IF x > 3 THEN
        DISPLAY "big"
    ELSE
        DISPLAY "small"
    END IF
END MAIN
'''

try:
    lexer = Lexer(src_text)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    ast = parser.parse()
    cg = CodeGenerator()
    module = cg.generate_code(ast)
    print('Generated module:')
    print(module)
except Exception as e:
    print('Exception during codegen:')
    traceback.print_exc()
    print('Diagnostics so far:', getattr(cg, 'diagnostics', None))
