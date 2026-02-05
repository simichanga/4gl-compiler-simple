import sys, os
sys.path.insert(0, os.path.abspath('.'))
from src.pipeline import CompilationPipeline, PipelineStage

src = (
    "RECORD R\n"
    "  a INTEGER\n"
    "END RECORD\n"
    "FUNCTION f()\n"
    "DEFINE arr ARRAY[2] OF R\n"
    "LET arr[1].a = 3\n"
    "RETURN arr[1]\n"
    "END FUNCTION\n"
)

p = CompilationPipeline()
r = p.compile(src, stop_after=PipelineStage.SEMANTIC)
print('success', r.success)
for stage, sr in r.stages.items():
    print(stage.name, 'success=', sr.success, 'errors=', [e.message for e in sr.errors], 'warnings=', [w.message for w in sr.warnings])

if r.stages.get(PipelineStage.SEMANTIC):
    print('semantic errors:', [e.message for e in r.stages[PipelineStage.SEMANTIC].errors])
    print('semantic warnings:', [w.message for w in r.stages[PipelineStage.SEMANTIC].warnings])
