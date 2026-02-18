#!/usr/bin/env python3
"""
Simple test script to verify record functionality in the 4GL compiler.
This test is designed to work around import issues.
"""

import sys
import os

# Add the parent directory to the path so we can import the modules
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

def test_record_parsing():
    """Test parsing of record definitions."""
    print("Testing record parsing...")
    
    # Import modules after adjusting path
    from src.lexer.lexer import Lexer
    from src.parser.parser import Parser
    from src.semantic.analyzer import SemanticAnalyzer
    from src.types.registry import TypeRegistry
    
    code = """
    DEFINE person RECORD
        name CHAR(20),
        age INTEGER
    END RECORD
    
    MAIN
    END MAIN
    """
    
    lexer = Lexer(code)
    tokens = lexer.tokenize()
    
    # Print tokens for debugging
    print("Tokens:")
    for i, token in enumerate(tokens[:20]):  # Just first 20 tokens
        print(f"  {i}: {token}")
        if token.type.name == 'EOF':
            break
    
    parser = Parser(tokens)
    ast = parser.parse()
    
    print("\nAST parsed successfully")
    print(f"Definitions count: {len(ast.definitions)}")
    
    if ast.definitions:
        record_def = ast.definitions[0]
        print(f"Record name: {record_def.name}")
        print(f"Is record: {record_def.is_record}")
        print(f"Fields count: {len(record_def.fields)}")
        
        for field in record_def.fields:
            print(f"  Field: {field.name} ({field.type_name})")
    
    # Now test semantic analysis
    print("\nRunning semantic analysis...")
    analyzer = SemanticAnalyzer(TypeRegistry())
    result = analyzer.analyze(ast)
    
    if result.has_errors:
        print("Errors found:")
        for error in result.errors:
            print(f"  {error}")
        return False
    else:
        print("Semantic analysis completed without errors")
    
    return True


if __name__ == "__main__":
    try:
        success = test_record_parsing()
        if success:
            print("\n✓ Record functionality test passed!")
        else:
            print("\n✗ Record functionality test failed!")
    except Exception as e:
        print(f"\n✗ Error during test: {e}")
        import traceback
        traceback.print_exc()