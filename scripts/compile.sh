#!/bin/bash
# Full compilation pipeline: .4gl -> LLVM IR -> Executable
# Usage: ./compile.sh <input.4gl> [output_name]

set -e

INPUT_FILE="$1"
OUTPUT_NAME="${2:-output}"
OUTPUT_DIR="/app/output"

if [ -z "$INPUT_FILE" ]; then
    echo "Usage: $0 <input.4gl> [output_name]"
    echo "Example: $0 test_cases/output.4gl myprogram"
    exit 1
fi

if [ ! -f "$INPUT_FILE" ]; then
    echo "Error: Input file '$INPUT_FILE' not found"
    exit 1
fi

# Get the basename without extension for output naming
BASENAME=$(basename "$INPUT_FILE" .4gl)
WORK_DIR="$OUTPUT_DIR/$BASENAME"

echo "=== 4GL Compilation Pipeline ==="
echo "Input: $INPUT_FILE"
echo "Output directory: $WORK_DIR"
echo ""

# Create output directory
mkdir -p "$WORK_DIR"

# Step 1: Generate LLVM IR from 4GL source
echo "[1/4] Generating LLVM IR..."
python /app/src/main.py "$INPUT_FILE" --compile --output-file "$WORK_DIR/$BASENAME.ll" --verbose

# Step 2: Compile runtime library
echo ""
echo "[2/4] Compiling runtime library..."
clang -c -O2 /app/src/runtime/runtime.c -o "$WORK_DIR/runtime.o"

# Step 3: Compile LLVM IR to object file
echo ""
echo "[3/4] Compiling LLVM IR to object file..."
clang -c -O2 "$WORK_DIR/$BASENAME.ll" -o "$WORK_DIR/$BASENAME.o"

# Step 4: Link everything into executable
echo ""
echo "[4/4] Linking executable..."
clang -O2 "$WORK_DIR/$BASENAME.o" "$WORK_DIR/runtime.o" -o "$WORK_DIR/$OUTPUT_NAME"

echo ""
echo "=== Compilation Complete ==="
echo "Executable: $WORK_DIR/$OUTPUT_NAME"
echo ""

# Show file sizes
echo "Generated files:"
ls -lh "$WORK_DIR/"

echo ""
echo "To run the program: $WORK_DIR/$OUTPUT_NAME"
