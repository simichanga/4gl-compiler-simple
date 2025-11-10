# src/config.py
"""
Compiler configuration settings.
"""

class CompilerConfig:
    """Compiler configuration settings."""
    
    # Lexer settings
    MAX_IDENTIFIER_LENGTH = 128
    MAX_STRING_LENGTH = 4096
    
    # Parser settings
    MAX_RECURSION_DEPTH = 1000
    
    # Output settings
    DEFAULT_OUTPUT_FORMAT = "json"
    SUPPORTED_OUTPUT_FORMATS = ["json", "xml", "yaml"]
    
    # Optimization settings
    ENABLE_OPTIMIZATIONS = True
    OPTIMIZATION_LEVEL = 1
    
    @classmethod
    def get_defaults(cls) -> dict:
        """Get default configuration as dictionary."""
        return {
            key: value for key, value in cls.__dict__.items()
            if not key.startswith('_') and not callable(value)
        }