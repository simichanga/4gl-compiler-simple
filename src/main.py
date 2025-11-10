# src/main.py
"""
Informix 4GL Compiler - Main Entry Point

A scalable and maintainable compiler implementation for Informix 4GL language.
Provides command-line interface, file processing, and compilation pipeline.
"""

import argparse
import sys
import os
from pathlib import Path
from typing import Optional, List, Dict, Any

# Add src directory to Python path for module imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lexer.lexer import Lexer
from lexer.tokens import Token
from parser.parser import Parser
from parser.ast_nodes import Program


class Compiler:
    """Main compiler class that orchestrates the compilation process."""
    
    def __init__(self):
        self.lexer: Optional[Lexer] = None
        self.parser: Optional[Parser] = None
        self.ast: Optional[Program] = None
        
    def compile(self, source_code: str) -> Dict[str, Any]:
        """
        Compile 4GL source code through the full pipeline.
        
        Args:
            source_code: The 4GL source code to compile
            
        Returns:
            Dictionary containing compilation results (tokens, AST, errors)
        """
        result = {
            'tokens': [],
            'ast': None,
            'errors': [],
            'success': False
        }
        
        try:
            # Phase 1: Lexical Analysis
            result['tokens'] = self.lexical_analysis(source_code)
            
            # Phase 2: Syntax Analysis
            result['ast'] = self.syntax_analysis(result['tokens'])
            
            result['success'] = True
            
        except Exception as e:
            result['errors'].append(f"Compilation error: {str(e)}")
            
        return result
    
    def lexical_analysis(self, source_code: str) -> List[Token]:
        """Perform lexical analysis on source code."""
        self.lexer = Lexer(source_code)
        tokens = self.lexer.tokenize()
        return tokens
    
    def syntax_analysis(self, tokens: List[Token]) -> Program:
        """Perform syntax analysis on tokens to generate AST."""
        self.parser = Parser(tokens)
        self.ast = self.parser.parse()
        return self.ast
    
    def print_tokens(self, tokens: List[Token]) -> None:
        """Pretty print tokens for debugging."""
        print("\n" + "="*50)
        print("TOKENS")
        print("="*50)
        for i, token in enumerate(tokens):
            print(f"{i:3d}: {token}")
    
    def print_ast(self, ast: Program, indent: int = 0) -> None:
        """Pretty print AST for debugging."""
        prefix = "  " * indent
        
        if indent == 0:
            print("\n" + "="*50)
            print("ABSTRACT SYNTAX TREE")
            print("="*50)
        
        if isinstance(ast, Program):
            print(f"{prefix}Program (line {ast.line}, col {ast.column}):")
            print(f"{prefix}  Definitions: {len(ast.definitions)}")
            for definition in ast.definitions:
                self.print_ast(definition, indent + 2)
            
            if ast.main:
                print(f"{prefix}  Main Block:")
                self.print_ast(ast.main, indent + 2)
                
        elif hasattr(ast, '__dataclass_fields__'):
            # Handle dataclass objects
            class_name = ast.__class__.__name__
            print(f"{prefix}{class_name} (line {ast.line}, col {ast.column}):")
            
            for field in ast.__dataclass_fields__:
                if field not in ['line', 'column']:
                    value = getattr(ast, field)
                    if isinstance(value, list):
                        print(f"{prefix}  {field}: [{len(value)} items]")
                        for item in value:
                            self.print_ast(item, indent + 3)
                    elif hasattr(value, '__dataclass_fields__'):
                        print(f"{prefix}  {field}:")
                        self.print_ast(value, indent + 3)
                    else:
                        print(f"{prefix}  {field}: {value}")
        
        else:
            print(f"{prefix}{ast}")


class FileProcessor:
    """Handles file operations for the compiler."""
    
    @staticmethod
    def read_file(file_path: str) -> str:
        """
        Read source code from file.
        
        Args:
            file_path: Path to the source file
            
        Returns:
            Source code as string
            
        Raises:
            FileNotFoundError: If file doesn't exist
            IOError: If file cannot be read
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Source file not found: {file_path}")
        
        with open(path, 'r', encoding='utf-8') as file:
            return file.read()
    
    @staticmethod
    def write_output(content: str, output_path: str) -> None:
        """
        Write output to file.
        
        Args:
            content: Content to write
            output_path: Path to output file
        """
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(path, 'w', encoding='utf-8') as file:
            file.write(content)


class CommandLineInterface:
    """Handles command-line argument parsing and user interaction."""
    
    def __init__(self):
        self.parser = argparse.ArgumentParser(
            description='Informix 4GL Compiler',
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="""
Examples:
  python main.py program.4gl                    # Compile a file
  python main.py program.4gl --tokens           # Show tokens
  python main.py program.4gl --ast              # Show AST
  python main.py program.4gl --output out.json  # Save output to file
  python main.py program.4gl --verbose          # Detailed output
            """
        )
        self.setup_arguments()
    
    def setup_arguments(self) -> None:
        """Setup command line arguments."""
        self.parser.add_argument(
            'source_file',
            help='Path to the 4GL source file'
        )
        
        self.parser.add_argument(
            '--tokens', '-t',
            action='store_true',
            help='Display tokens from lexical analysis'
        )
        
        self.parser.add_argument(
            '--ast', '-a',
            action='store_true',
            help='Display abstract syntax tree'
        )
        
        self.parser.add_argument(
            '--output', '-o',
            type=str,
            help='Output file path for compilation results'
        )
        
        self.parser.add_argument(
            '--verbose', '-v',
            action='store_true',
            help='Enable verbose output'
        )
        
        self.parser.add_argument(
            '--version',
            action='store_true',
            help='Show compiler version'
        )
    
    def parse_args(self) -> argparse.Namespace:
        """Parse command line arguments."""
        return self.parser.parse_args()
    
    def print_version(self) -> None:
        """Print compiler version information."""
        print("Informix 4GL Compiler v1.0.0")
        print("A scalable and maintainable compiler implementation")
    
    def print_help(self) -> None:
        """Print help information."""
        self.parser.print_help()


def main():
    """Main entry point for the compiler."""
    cli = CommandLineInterface()
    args = cli.parse_args()
    
    # Handle version flag
    if args.version:
        cli.print_version()
        return 0
    
    try:
        # Initialize compiler and file processor
        compiler = Compiler()
        file_processor = FileProcessor()
        
        # Read source file
        if args.verbose:
            print(f"Reading source file: {args.source_file}")
        
        source_code = file_processor.read_file(args.source_file)
        
        if args.verbose:
            print(f"Source code length: {len(source_code)} characters")
            print(f"Source code lines: {source_code.count(chr(10)) + 1}")
        
        # Compile the source code
        if args.verbose:
            print("Starting compilation...")
        
        result = compiler.compile(source_code)
        
        # Handle output based on arguments
        if args.tokens:
            compiler.print_tokens(result['tokens'])
        
        if args.ast and result['ast']:
            compiler.print_ast(result['ast'])
        
        # Print errors if any
        if result['errors']:
            print("\n" + "!"*50)
            print("COMPILATION ERRORS")
            print("!"*50)
            for error in result['errors']:
                print(f"ERROR: {error}")
        
        # Save output to file if specified
        if args.output and result['success']:
            # For now, save a simple report. In the future, this could be
            # JSON, bytecode, or other compilation artifacts
            output_content = f"Compilation successful for {args.source_file}\n"
            output_content += f"Tokens: {len(result['tokens'])}\n"
            output_content += f"AST generated: {result['ast'] is not None}\n"
            
            file_processor.write_output(output_content, args.output)
            
            if args.verbose:
                print(f"Output written to: {args.output}")
        
        # Return appropriate exit code
        return 0 if result['success'] else 1
        
    except FileNotFoundError as e:
        print(f"Error: {e}")
        return 1
    except Exception as e:
        print(f"Unexpected error: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)