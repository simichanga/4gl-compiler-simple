from src.pipeline import CompilationPipeline, PipelineStage

source='''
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

p = CompilationPipeline()
res = p.compile(source)
print('pipeline success=', res.success)
for stage, sr in res.stages.items():
    print(stage, '->', 'success' if sr.success else 'FAIL')
    for err in sr.errors:
        print(' ERR:', err.severity, err.message, err.metadata)
    for w in sr.warnings:
        print(' WARN:', w.severity, w.message)

print('all_errors:', [(e.severity,e.message,e.metadata) for e in res.all_errors])
