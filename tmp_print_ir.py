from src.pipeline import compile_source
src='''DEFINE DYNAMIC buf CHAR(16)

MAIN
    LET buf = "hello"
END MAIN
'''
res = compile_source(src)
print(res.ir_text)
