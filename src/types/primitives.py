# src/types/primitives.py
"""
Primitive type definitions for the 4GL type system.

Defines: VoidType, IntegerType, SmallIntType, FloatType, CharType, DateType, StringType.
"""

from typing import Optional

from src.types.base import Type, TypeKind


class VoidType(Type):
    """
    The void type, representing absence of value.

    Used for functions that do not return a value.
    """

    _instance: Optional["VoidType"] = None

    def __new__(cls) -> "VoidType":
        # Singleton pattern
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def kind(self) -> TypeKind:
        return TypeKind.VOID

    @property
    def size_bytes(self) -> Optional[int]:
        return None  # Void has no size

    @property
    def alignment(self) -> int:
        return 1

    def __eq__(self, other: object) -> bool:
        return isinstance(other, VoidType)

    def __hash__(self) -> int:
        return hash(TypeKind.VOID)

    def __repr__(self) -> str:
        return "VOID"


class IntegerType(Type):
    """
    32-bit signed integer type.

    Corresponds to 4GL INTEGER.
    """

    _instance: Optional["IntegerType"] = None

    def __new__(cls) -> "IntegerType":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def kind(self) -> TypeKind:
        return TypeKind.INTEGER

    @property
    def size_bytes(self) -> int:
        return 4

    @property
    def alignment(self) -> int:
        return 4

    def __eq__(self, other: object) -> bool:
        return isinstance(other, IntegerType)

    def __hash__(self) -> int:
        return hash(TypeKind.INTEGER)

    def __repr__(self) -> str:
        return "INTEGER"


class SmallIntType(Type):
    """
    16-bit signed integer type.

    Corresponds to 4GL SMALLINT.
    """

    _instance: Optional["SmallIntType"] = None

    def __new__(cls) -> "SmallIntType":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def kind(self) -> TypeKind:
        return TypeKind.SMALLINT

    @property
    def size_bytes(self) -> int:
        return 2

    @property
    def alignment(self) -> int:
        return 2

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SmallIntType)

    def __hash__(self) -> int:
        return hash(TypeKind.SMALLINT)

    def __repr__(self) -> str:
        return "SMALLINT"


class FloatType(Type):
    """
    64-bit floating point type (double precision).

    Corresponds to 4GL FLOAT.
    """

    _instance: Optional["FloatType"] = None

    def __new__(cls) -> "FloatType":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def kind(self) -> TypeKind:
        return TypeKind.FLOAT

    @property
    def size_bytes(self) -> int:
        return 8

    @property
    def alignment(self) -> int:
        return 8

    def __eq__(self, other: object) -> bool:
        return isinstance(other, FloatType)

    def __hash__(self) -> int:
        return hash(TypeKind.FLOAT)

    def __repr__(self) -> str:
        return "FLOAT"


class CharType(Type):
    """
    Fixed-size character array type.

    Corresponds to 4GL CHAR(n). Stored as a fixed-size byte array.
    """

    def __init__(self, size: int):
        if size < 1:
            raise ValueError("CHAR size must be at least 1")
        self._size = size

    @property
    def kind(self) -> TypeKind:
        return TypeKind.CHAR

    @property
    def size_bytes(self) -> int:
        return self._size

    @property
    def char_length(self) -> int:
        """Return the declared character length."""
        return self._size

    @property
    def alignment(self) -> int:
        return 1  # Byte-aligned

    def __eq__(self, other: object) -> bool:
        return isinstance(other, CharType) and self._size == other._size

    def __hash__(self) -> int:
        return hash((TypeKind.CHAR, self._size))

    def __repr__(self) -> str:
        return f"CHAR({self._size})"

    def to_dict(self) -> dict:
        return {"kind": self.kind.name, "size": self._size}


class DateType(Type):
    """
    Date type, stored as 64-bit integer (days since epoch or similar).

    Corresponds to 4GL DATE.
    """

    _instance: Optional["DateType"] = None

    def __new__(cls) -> "DateType":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def kind(self) -> TypeKind:
        return TypeKind.DATE

    @property
    def size_bytes(self) -> int:
        return 8

    @property
    def alignment(self) -> int:
        return 8

    def __eq__(self, other: object) -> bool:
        return isinstance(other, DateType)

    def __hash__(self) -> int:
        return hash(TypeKind.DATE)

    def __repr__(self) -> str:
        return "DATE"


class StringType(Type):
    """
    Dynamic string type (pointer to null-terminated string).

    Used for string literals and dynamic string operations.
    Size is pointer-sized (8 bytes on 64-bit).
    """

    _instance: Optional["StringType"] = None

    def __new__(cls) -> "StringType":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def kind(self) -> TypeKind:
        return TypeKind.STRING

    @property
    def size_bytes(self) -> int:
        return 8  # Pointer size on 64-bit

    @property
    def alignment(self) -> int:
        return 8

    def __eq__(self, other: object) -> bool:
        return isinstance(other, StringType)

    def __hash__(self) -> int:
        return hash(TypeKind.STRING)

    def __repr__(self) -> str:
        return "STRING"
