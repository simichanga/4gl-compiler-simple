import sys, os
sys.path.insert(0, os.path.abspath('.'))
from src.pipeline import CompilationPipeline, PipelineStage

src = (
    "FUNCTION f()\n"
    "DEFINE s CHAR(10)\n"
    "LET s = \"hi\"\n"
    "RETURN s\n"
    "END FUNCTION\n"
)

p = CompilationPipeline()
r = p.compile(src, stop_after=PipelineStage.SEMANTIC)
print('success', r.success)
print('all_warnings count', len(r.all_warnings))
for w in r.all_warnings:
    print('-', w.message)
print('stage warnings:')
for stage, sr in r.stages.items():
    if sr.warnings:
        print(stage.name, [w.message for w in sr.warnings])

# Inspect AST return expression and symbol info
try:
    prog = r.ast
    func = next((d for d in prog.definitions if getattr(d, 'name', '') == 'f'), None)
    if func:
        print('func.locals:', getattr(func, 'locals', None))
        print('func.definitions:', getattr(func, 'definitions', None))
        print('func.body items:', [type(s).__name__ for s in func.body])
        ret = next((s for s in func.body if s.__class__.__name__ == 'ReturnStatement'), None)
        print('Return node type:', type(ret))
        expr = getattr(ret, 'expression', None)
        print('Return expression:', expr, 'type:', type(expr))
        if expr and hasattr(expr, 'name'):
            sym = r.symbols.lookup(expr.name)
            print('Symbol lookup for', expr.name, '->', sym)
            if sym:
                print('Symbol declared_type:', getattr(sym, 'declared_type', None))
                print('is_global:', getattr(sym, 'is_global', None))
except Exception as e:
    print('AST inspect error:', e)
