# src/types/registry.py
"""
Type registry for managing named types.

Provides lookup and registration of named types (records, aliases).
"""

from typing import Dict, Optional

from src.types.base import Type
from src.types.primitives import (
    VoidType,
    IntegerType,
    SmallIntType,
    FloatType,
    CharType,
    DateType,
    StringType,
)
from src.types.primitives import (
    SmallFloatType,
    DecimalType,
    MoneyType,
    VarCharType,
    TextType,
)


class TypeRegistry:
    """
    Registry for built-in and user-defined types.

    Provides:
    - Access to singleton primitive types
    - Registration and lookup of named types (records)
    - Factory methods for creating types from 4GL type names
    """

    def __init__(self):
        # Cache for primitive singletons
        self._void = VoidType()
        self._integer = IntegerType()
        self._smallint = SmallIntType()
        self._float = FloatType()
        self._smallfloat = SmallFloatType()
        self._text = TextType()
        self._date = DateType()
        self._string = StringType()

        # Named types (records, aliases)
        self._named_types: Dict[str, Type] = {}

        # CHAR type cache (keyed by size)
        self._char_types: Dict[int, CharType] = {}

    # Primitive type accessors (singletons)
    @property
    def void(self) -> VoidType:
        return self._void

    @property
    def integer(self) -> IntegerType:
        return self._integer

    @property
    def smallint(self) -> SmallIntType:
        return self._smallint

    @property
    def float(self) -> FloatType:
        return self._float

    @property
    def smallfloat(self) -> SmallFloatType:
        return self._smallfloat

    @property
    def date(self) -> DateType:
        return self._date

    @property
    def string(self) -> StringType:
        return self._string

    @property
    def text(self) -> TextType:
        return self._text

    def char(self, size: int) -> CharType:
        """
        Get or create a CHAR type of the specified size.

        Caches types for reuse.
        """
        if size not in self._char_types:
            self._char_types[size] = CharType(size)
        return self._char_types[size]

    def from_name(self, name: str, size: Optional[int] = None) -> Type:
        """
        Resolve a 4GL type name to a Type object.

        Args:
            name: Type name (e.g., "INTEGER", "CHAR", "MyRecord")
            size: Optional size for CHAR types

        Returns:
            The resolved Type

        Raises:
            ValueError: If the type name is unknown
        """
        upper_name = name.upper()

        # Built-in types
        if upper_name == "VOID":
            return self._void
        if upper_name == "INTEGER":
            return self._integer
        if upper_name == "SMALLINT":
            return self._smallint
        if upper_name == "FLOAT":
            return self._float
        if upper_name == "SMALLFLOAT" or upper_name == "REAL":
            return self._smallfloat
        if upper_name in ("DEC", "DECIMAL", "NUMERIC"):
            # size parameter may be precision or precision,scale tuple encoded as int pairs
            # The parser currently passes a single int for size for CHAR; for decimal we expect
            # a tuple encoded as (precision<<32)|scale when provided. If size is None, use default 16,0
            if isinstance(size, tuple):
                p, s = size
            else:
                p, s = (16, 0) if size is None else (int(size), 0)
            return DecimalType(p, s)
        if upper_name == "MONEY":
            if isinstance(size, tuple):
                p, s = size
            else:
                # MONEY(p) or MONEY defaults to 16,2
                p = int(size) if size is not None else 16
                s = 2
            return MoneyType(p, s)
        if upper_name == "VARCHAR":
            # size passed as int
            l = int(size) if isinstance(size, int) else (int(size) if size is not None else 255)
            return VarCharType(l)
        if upper_name == "TEXT":
            return self._text
        if upper_name == "NCHAR":
            # NCHAR is locale-sensitive, map to CHAR for type system
            return self.char(size or 1)
        if upper_name == "NVARCHAR":
            # NVARCHAR maps to VARCHAR
            l = int(size) if isinstance(size, int) else (int(size) if size is not None else 255)
            return VarCharType(l)
        if upper_name == "DATE":
            return self._date
        if upper_name == "STRING":
            return self._string
        if upper_name == "CHAR":
            return self.char(size or 1)

        # Check named types (case-insensitive)
        if upper_name in self._named_types:
            return self._named_types[upper_name]

        raise ValueError(f"Unknown type: {name}")

    def register(self, name: str, typ: Type) -> None:
        """
        Register a named type (e.g., a record type).

        Args:
            name: The type name (case-insensitive)
            typ: The type to register

        Raises:
            ValueError: If a type with this name already exists
        """
        upper_name = name.upper()
        if upper_name in self._named_types:
            raise ValueError(f"Type already registered: {name}")
        self._named_types[upper_name] = typ

    def lookup(self, name: str) -> Optional[Type]:
        """
        Look up a named type.

        Args:
            name: The type name (case-insensitive)

        Returns:
            The type, or None if not found
        """
        return self._named_types.get(name.upper())

    def has_type(self, name: str) -> bool:
        """Return True if a named type is registered."""
        return name.upper() in self._named_types

    def clear_user_types(self) -> None:
        """Clear all user-defined types (for testing or recompilation)."""
        self._named_types.clear()
