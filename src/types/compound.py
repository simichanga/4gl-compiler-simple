# src/types/compound.py
"""
Compound type definitions: ArrayType and RecordType.

These types support nesting and are used for structured data.
"""

from dataclasses import dataclass
from typing import List, Optional, Tuple

from src.types.base import Type, TypeKind


class ArrayType(Type):
    """
    Fixed-size array type.

    Corresponds to 4GL ARRAY[n] OF element_type.
    """

    def __init__(self, element_type: Type, length: int):
        if length < 1:
            raise ValueError("Array length must be at least 1")
        self._element_type = element_type
        self._length = length

    @property
    def kind(self) -> TypeKind:
        return TypeKind.ARRAY

    @property
    def element_type(self) -> Type:
        """Return the element type of the array."""
        return self._element_type

    @property
    def length(self) -> int:
        """Return the declared length of the array."""
        return self._length

    @property
    def size_bytes(self) -> Optional[int]:
        elem_size = self._element_type.size_bytes
        if elem_size is None:
            return None
        return elem_size * self._length

    @property
    def alignment(self) -> int:
        return self._element_type.alignment

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, ArrayType)
            and self._element_type == other._element_type
            and self._length == other._length
        )

    def __hash__(self) -> int:
        return hash((TypeKind.ARRAY, self._element_type, self._length))

    def __repr__(self) -> str:
        return f"ARRAY[{self._length}] OF {self._element_type!r}"

    def to_dict(self) -> dict:
        return {
            "kind": self.kind.name,
            "element_type": self._element_type.to_dict(),
            "length": self._length,
        }


@dataclass(frozen=True)
class RecordField:
    """
    A single field within a record type.

    Attributes:
        name: Field name (case-insensitive in 4GL, stored as-is)
        field_type: The type of this field
        offset: Byte offset within the record (computed by layout)
    """

    name: str
    field_type: Type
    offset: int = 0  # Set during layout computation

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "type": self.field_type.to_dict(),
            "offset": self.offset,
        }


class RecordType(Type):
    """
    Record (struct) type with named fields.

    Corresponds to 4GL RECORD ... END RECORD.

    Fields are accessed by name. Layout (offsets, padding) is computed
    lazily or by calling compute_layout().
    """

    def __init__(self, name: Optional[str], fields: List[RecordField]):
        """
        Create a record type.

        Args:
            name: Optional record type name (for named record types)
            fields: List of RecordField definitions in declaration order
        """
        self._name = name
        self._fields = tuple(fields)  # Immutable
        self._field_map = {f.name.upper(): f for f in fields}
        self._computed_size: Optional[int] = None
        self._computed_alignment: Optional[int] = None

    @property
    def kind(self) -> TypeKind:
        return TypeKind.RECORD

    @property
    def name(self) -> Optional[str]:
        """Return the record type name, or None if anonymous."""
        return self._name

    @property
    def fields(self) -> Tuple[RecordField, ...]:
        """Return the fields in declaration order."""
        return self._fields

    def get_field(self, name: str) -> Optional[RecordField]:
        """
        Look up a field by name (case-insensitive).

        Returns None if not found.
        """
        return self._field_map.get(name.upper())

    def has_field(self, name: str) -> bool:
        """Return True if the record has a field with the given name."""
        return name.upper() in self._field_map

    @property
    def size_bytes(self) -> Optional[int]:
        if self._computed_size is None:
            self._compute_layout()
        return self._computed_size

    @property
    def alignment(self) -> int:
        if self._computed_alignment is None:
            self._compute_layout()
        return self._computed_alignment or 1

    def _compute_layout(self) -> None:
        """
        Compute field offsets, total size, and alignment.

        Uses C-like struct layout rules:
        - Each field is aligned to its alignment requirement
        - Total size is padded to the struct's alignment
        """
        if not self._fields:
            self._computed_size = 0
            self._computed_alignment = 1
            return

        offset = 0
        max_align = 1
        new_fields = []

        for field in self._fields:
            field_align = field.field_type.alignment
            field_size = field.field_type.size_bytes

            if field_size is None:
                # Unsized field (e.g., contains void) - record is unsized
                self._computed_size = None
                self._computed_alignment = max_align
                return

            # Align offset to field alignment
            if offset % field_align != 0:
                offset += field_align - (offset % field_align)

            # Create new field with computed offset
            new_fields.append(
                RecordField(name=field.name, field_type=field.field_type, offset=offset)
            )

            offset += field_size
            max_align = max(max_align, field_align)

        # Pad total size to struct alignment
        if offset % max_align != 0:
            offset += max_align - (offset % max_align)

        # Update fields with computed offsets
        self._fields = tuple(new_fields)
        self._field_map = {f.name.upper(): f for f in new_fields}
        self._computed_size = offset
        self._computed_alignment = max_align

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, RecordType):
            return False
        # Structural equality: same fields in same order with same types
        if len(self._fields) != len(other._fields):
            return False
        for f1, f2 in zip(self._fields, other._fields):
            if f1.name.upper() != f2.name.upper():
                return False
            if f1.field_type != f2.field_type:
                return False
        return True

    def __hash__(self) -> int:
        return hash(
            (
                TypeKind.RECORD,
                tuple((f.name.upper(), f.field_type) for f in self._fields),
            )
        )

    def __repr__(self) -> str:
        name_part = f" {self._name}" if self._name else ""
        fields_repr = ", ".join(f"{f.name}: {f.field_type!r}" for f in self._fields)
        return f"RECORD{name_part} {{ {fields_repr} }}"

    def to_dict(self) -> dict:
        return {
            "kind": self.kind.name,
            "name": self._name,
            "fields": [f.to_dict() for f in self._fields],
            "size_bytes": self.size_bytes,
            "alignment": self.alignment,
        }
