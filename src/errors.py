# src/errors.py
"""
Custom exception classes for the compiler.
"""

class CompilerError(Exception):
    """Base class for all compiler errors."""
    
    def __init__(self, message: str, line: int = None, column: int = None):
        self.message = message
        self.line = line
        self.column = column
        super().__init__(self.format_message())
    
    def format_message(self) -> str:
        """Format error message with position information."""
        if self.line is not None:
            if self.column is not None:
                return f"Line {self.line}, Column {self.column}: {self.message}"
            return f"Line {self.line}: {self.message}"
        return self.message


class LexerError(CompilerError):
    """Lexical analysis errors."""
    pass


class ParserError(CompilerError):
    """Syntax analysis errors."""
    pass


class SemanticError(CompilerError):
    """Semantic analysis errors."""
    pass