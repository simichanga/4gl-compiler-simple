# src/types/base.py
"""
Base type definitions for the 4GL type system.

Provides the abstract Type base class and TypeKind enumeration.
"""

from abc import ABC, abstractmethod
from enum import Enum, auto
from typing import Optional


class TypeKind(Enum):
    """Enumeration of type categories."""

    VOID = auto()
    INTEGER = auto()
    SMALLINT = auto()
    FLOAT = auto()
    SMALLFLOAT = auto()
    DECIMAL = auto()
    MONEY = auto()
    CHAR = auto()
    DATE = auto()
    STRING = auto()  # Dynamic string (pointer)
    VARCHAR = auto()
    TEXT = auto()
    ARRAY = auto()
    RECORD = auto()


class Type(ABC):
    """
    Abstract base class for all types in the 4GL type system.

    Types are immutable and hashable. Subclasses must implement:
    - kind: TypeKind property
    - size_bytes: size in bytes (or None if unsized/dynamic)
    - alignment: alignment requirement in bytes
    - __eq__ and __hash__ for structural equality
    - __repr__ for debugging
    """

    @property
    @abstractmethod
    def kind(self) -> TypeKind:
        """Return the kind of this type."""
        ...

    @property
    @abstractmethod
    def size_bytes(self) -> Optional[int]:
        """
        Return the size of this type in bytes.

        Returns None for dynamically-sized or unsized types (e.g., void).
        """
        ...

    @property
    @abstractmethod
    def alignment(self) -> int:
        """
        Return the alignment requirement in bytes.

        Typically 1, 2, 4, or 8 depending on the type.
        """
        ...

    @abstractmethod
    def __eq__(self, other: object) -> bool:
        """Structural equality check."""
        ...

    @abstractmethod
    def __hash__(self) -> int:
        """Hash for use in sets and dict keys."""
        ...

    @abstractmethod
    def __repr__(self) -> str:
        """Debug representation."""
        ...

    def is_primitive(self) -> bool:
        """Return True if this is a primitive (non-compound) type."""
        return self.kind not in (TypeKind.ARRAY, TypeKind.RECORD)

    def is_numeric(self) -> bool:
        """Return True if this type supports arithmetic operations."""
        return self.kind in (
            TypeKind.INTEGER,
            TypeKind.SMALLINT,
            TypeKind.FLOAT,
            TypeKind.SMALLFLOAT,
            TypeKind.DECIMAL,
        )

    def is_integral(self) -> bool:
        """Return True if this is an integer type."""
        return self.kind in (TypeKind.INTEGER, TypeKind.SMALLINT)

    def is_aggregate(self) -> bool:
        """Return True if this is an aggregate (array or record)."""
        return self.kind in (TypeKind.ARRAY, TypeKind.RECORD)

    def is_void(self) -> bool:
        """Return True if this is the void type."""
        return self.kind == TypeKind.VOID

    def can_coerce_to(self, target: "Type") -> bool:
        """
        Return True if this type can be implicitly coerced to target.

        Override in subclasses for type-specific coercion rules.
        """
        # Same type is always compatible
        if self == target:
            return True
        # Numeric widening: SMALLINT -> INTEGER -> FLOAT
        if self.is_numeric() and target.is_numeric():
            order = [
                TypeKind.SMALLINT,
                TypeKind.INTEGER,
                TypeKind.DECIMAL,
                TypeKind.SMALLFLOAT,
                TypeKind.FLOAT,
            ]
            try:
                return order.index(self.kind) <= order.index(target.kind)
            except ValueError:
                return False
        return False

    def to_dict(self) -> dict:
        """
        Convert type to a JSON-serializable dictionary.

        Useful for diagnostics and tooling.
        """
        return {"kind": self.kind.name}
