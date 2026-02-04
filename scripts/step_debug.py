import sys, os
sys.path.insert(0, os.path.abspath('src'))
from lexer.lexer import Lexer
from parser.parser import Parser
s=open('test_cases/maxi.4gl').read()
lex=Lexer(s)
toks=lex.tokenize()
p=Parser(toks)
print('Initial:', p.pos, p.current_token.type.name)
for steps in range(50):
    print(steps, p.pos, p.current_token.type.name)
    if p.current_token.type.name=='NEWLINE':
        p.advance()
        continue
    break
print('Done at', p.pos, p.current_token.type.name)
