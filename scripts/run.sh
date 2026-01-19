#!/bin/bash
# Compile and run a 4GL program
# Usage: ./run.sh <input.4gl>

set -e

INPUT_FILE="$1"

if [ -z "$INPUT_FILE" ]; then
    echo "Usage: $0 <input.4gl>"
    echo "Example: $0 test_cases/output.4gl"
    exit 1
fi

# Get basename for output directory
BASENAME=$(basename "$INPUT_FILE" .4gl)
OUTPUT_DIR="/app/output/$BASENAME"
EXECUTABLE="$OUTPUT_DIR/$BASENAME"

# Compile if executable doesn't exist or source is newer
if [ ! -f "$EXECUTABLE" ] || [ "$INPUT_FILE" -nt "$EXECUTABLE" ]; then
    echo "Compiling $INPUT_FILE..."
    /app/scripts/compile.sh "$INPUT_FILE" "$BASENAME"
    echo ""
fi

echo "=== Running $BASENAME ==="
echo ""
"$EXECUTABLE"
echo ""
echo "=== Program finished ==="
