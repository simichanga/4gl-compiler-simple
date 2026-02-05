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


class SmallFloatType(Type):
    """
    32-bit floating point type (single precision).

    Corresponds to 4GL SMALLFLOAT / REAL.
    """

    _instance: Optional["SmallFloatType"] = None

    def __new__(cls) -> "SmallFloatType":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def kind(self) -> TypeKind:
        return TypeKind.SMALLFLOAT

    @property
    def size_bytes(self) -> int:
        return 4

    @property
    def alignment(self) -> int:
        return 4

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SmallFloatType)

    def __hash__(self) -> int:
        return hash(TypeKind.SMALLFLOAT)

    def __repr__(self) -> str:
        return "SMALLFLOAT"


class CharType(Type):
    """
    Fixed-size character array type.

    Corresponds to 4GL CHAR(n). Stored as a fixed-size byte array.
    """

    def __init__(self, size: int):
        if size < 1:
            raise ValueError("CHAR size must be at least 1")
        # 4GL CHAR limit
        if size > 32767:
            raise ValueError("CHAR size must be <= 32767")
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


class VarCharType(Type):
    """
    Variable-length character type with declared maximum length.

    In program memory, VARCHAR occupies declared_length + 1 bytes
    (to store end-of-data marker), but semantically behaves as dynamic
    length up to the declared maximum (<=255).
    """

    def __init__(self, max_length: int):
        if max_length < 1 or max_length > 255:
            raise ValueError("VARCHAR length must be between 1 and 255")
        self._max_length = max_length

    @property
    def kind(self) -> TypeKind:
        return TypeKind.VARCHAR

    @property
    def size_bytes(self) -> int:
        return self._max_length + 1

    @property
    def max_length(self) -> int:
        return self._max_length

    @property
    def alignment(self) -> int:
        return 1

    def __eq__(self, other: object) -> bool:
        return isinstance(other, VarCharType) and self._max_length == other._max_length

    def __hash__(self) -> int:
        return hash((TypeKind.VARCHAR, self._max_length))

    def __repr__(self) -> str:
        return f"VARCHAR({self._max_length})"


class TextType(Type):
    """
    Large text type. Represented as pointer-like dynamic storage in the runtime.
    """

    _instance: Optional["TextType"] = None

    def __new__(cls) -> "TextType":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def kind(self) -> TypeKind:
        return TypeKind.TEXT

    @property
    def size_bytes(self) -> Optional[int]:
        return None

    @property
    def alignment(self) -> int:
        return 8

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TextType)

    def __hash__(self) -> int:
        return hash(TypeKind.TEXT)

    def __repr__(self) -> str:
        return "TEXT"


class DecimalType(Type):
    """
    Fixed-point decimal type with precision and scale.

    Precision is total digits, scale is digits after the decimal point.
    """

    def __init__(self, precision: int = 16, scale: int = 0):
        if precision < 1:
            raise ValueError("Decimal precision must be >= 1")
        if scale < 0 or scale > precision:
            raise ValueError("Invalid decimal scale")
        self._precision = precision
        self._scale = scale

    @property
    def kind(self) -> TypeKind:
        return TypeKind.DECIMAL

    @property
    def size_bytes(self) -> int:
        # Conservative storage: use 16 bytes for decimal storage by default
        return 16

    @property
    def precision(self) -> int:
        return self._precision

    @property
    def scale(self) -> int:
        return self._scale

    @property
    def alignment(self) -> int:
        return 8

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, DecimalType)
            and self._precision == other._precision
            and self._scale == other._scale
        )

    def __hash__(self) -> int:
        return hash((TypeKind.DECIMAL, self._precision, self._scale))

    def __repr__(self) -> str:
        return f"DECIMAL({self._precision},{self._scale})"


class MoneyType(DecimalType):
    """
    Money type - storage identical to Decimal but indicates currency formatting.
    Defaults to DECIMAL(16,2) when no precision/scale provided.
    """

    def __init__(self, precision: int = 16, scale: int = 2):
        super().__init__(precision, scale)

    @property
    def kind(self) -> TypeKind:
        return TypeKind.MONEY

    def __repr__(self) -> str:
        return f"MONEY({self._precision},{self._scale})"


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
