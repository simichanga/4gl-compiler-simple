# 4GL Compiler

A modern, modular compiler for Informix 4GL, built with Python and LLVM.

## Architecture

The compiler follows a clean, multi-pass architecture with clear separation of concerns:

```
+--------------+    +--------------+    +--------------+    +--------------+    +--------------+
|    Lexer     | -> |    Parser    | -> |  Semantic    | -> |   CodeGen    | -> |    Output    |
|   (tokens)   |    |    (AST)     |    |  (symbols)   |    |   (LLVM IR)  |    |  (obj/exe)   |
+--------------+    +--------------+    +--------------+    +--------------+    +--------------+
```

### Modules

#### `src/types/` - Type System
- **primitives.py**: Base types (INTEGER, SMALLINT, FLOAT, CHAR, STRING, DATE, VOID)
- **compound.py**: Array and Record types with layout computation
- **coercion.py**: Type compatibility and implicit conversion rules
- **registry.py**: Type registration and lookup
- **layout.py**: Memory layout computation for compound types

#### `src/semantic/` - Semantic Analysis
- **symbols.py**: Symbol classes (VariableSymbol, FunctionSymbol, ParameterSymbol)
- **scope.py**: Lexical scoping with scope stack and context manager
- **analyzer.py**: Two-pass semantic analyzer (declaration collection, validation)

#### `src/backend/llvm/` - LLVM Code Generation
- **type_mapper.py**: Maps semantic types to LLVM IR types
- **runtime.py**: Runtime function declarations (printf, malloc, display_*, etc.)
- **backend.py**: LLVM module setup and safe terminator operations

#### `src/pipeline.py` - Compilation Pipeline
- Orchestrates all compilation stages
- Stage-by-stage error collection with diagnostics
- Supports stopping at any stage (--semantic-only)

### Core Files
- **src/lexer/**: Lexer with token definitions
- **src/parser/**: Recursive descent parser producing AST
- **src/codegen/**: Original code generator (being refactored)
- **src/main.py**: CLI entry point

## Usage

### Basic Compilation

```bash
# Compile to LLVM IR
python -m src.main program.4gl --compile

# Compile with verbose output
python -m src.main program.4gl --compile -v
```

### Analysis Only

```bash
# Semantic analysis only (shows symbol table and type info)
python -m src.main program.4gl --semantic-only -v

# Use new pipeline (experimental)
python -m src.main program.4gl --use-pipeline --compile -v
```

### Dump Intermediate Representations

```bash
# Dump tokens to JSON
python -m src.main program.4gl --dump-tokens

# Dump AST to JSON
python -m src.main program.4gl --dump-ast

# Dump both
python -m src.main program.4gl --dump-all
```

### Build Options

```bash
# Standalone IR (includes runtime implementations)
python -m src.main program.4gl --compile --standalone

# Specify output file
python -m src.main program.4gl --compile -o output.ll

# Specify output directory
python -m src.main program.4gl --compile -d build/
```

### Error Handling

```bash
# Fail on warnings
python -m src.main program.4gl --compile --fail-on-warning

# Fail on errors
python -m src.main program.4gl --compile --fail-on-error

# Set minimum severity for reporting
python -m src.main program.4gl --compile --min-severity WARNING
```

## Testing

```bash
# Run all tests
python -m pytest tests/ -v

# Run specific test modules
python -m pytest tests/test_types.py -v
python -m pytest tests/test_semantic.py -v
python -m pytest tests/test_pipeline.py -v
python -m pytest tests/test_backend_llvm.py -v
```

## Example Program

```4gl
FUNCTION add(x INTEGER, y INTEGER)
    DEFINE result INTEGER
    LET result = x + y
    RETURN result
END FUNCTION

MAIN
    DEFINE i INTEGER
    DEFINE j INTEGER
    
    LET i = 10
    LET j = 5
    
    DISPLAY "Sum: ", add(i, j)
END MAIN
```

## Project Structure

```
src/
|-- lexer/           # Lexical analysis
|   |-- lexer.py     # Tokenizer
|   +-- tokens.py    # Token definitions
|-- parser/          # Syntax analysis
|   |-- parser.py    # Recursive descent parser
|   +-- ast_nodes.py # AST node definitions
|-- types/           # Type system
|   |-- primitives.py
|   |-- compound.py
|   |-- coercion.py
|   |-- registry.py
|   +-- layout.py
|-- semantic/        # Semantic analysis
|   |-- symbols.py
|   |-- scope.py
|   +-- analyzer.py
|-- backend/         # Code generation backends
|   +-- llvm/
|       |-- type_mapper.py
|       |-- runtime.py
|       +-- backend.py
|-- codegen/         # Legacy code generator
|   +-- codegen.py
|-- pipeline.py      # Compilation orchestration
|-- main.py          # CLI entry point
|-- diagnostics.py   # Error/warning reporting
+-- logging_config.py
tests/
|-- test_types.py
|-- test_semantic.py
|-- test_pipeline.py
|-- test_backend_llvm.py
+-- ...
```

## Requirements

- Python 3.10+
- llvmlite

## License

MIT
