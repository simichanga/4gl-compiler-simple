from src.pipeline import compile_source
s='''MAIN
    DEFINE x INTEGER
    LET x = 5
    IF x > 3 THEN
        DISPLAY "big"
    ELSE
        DISPLAY "small"
    END IF
END MAIN
'''
r=compile_source(s)
print('success=', r.success)
print({k.name:v.success for k,v in r.stages.items()})
print('errors:', [(e.severity,e.message) for e in r.all_errors])
print('diagnostics:', r.diagnostics)
