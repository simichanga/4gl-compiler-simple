# src/types/layout.py
"""
Memory layout computation utilities.

Provides functions for computing sizes, alignments, and offsets
for complex types and aggregate layouts.
"""

from dataclasses import dataclass
from typing import List, Optional, Tuple

from src.types.base import Type, TypeKind


@dataclass(frozen=True)
class LayoutInfo:
    """
    Layout information for a type.

    Attributes:
        size: Total size in bytes
        alignment: Alignment requirement in bytes
        field_offsets: For records, list of (field_name, offset) tuples
    """

    size: int
    alignment: int
    field_offsets: Tuple[Tuple[str, int], ...] = ()

    def to_dict(self) -> dict:
        return {
            "size": self.size,
            "alignment": self.alignment,
            "field_offsets": list(self.field_offsets),
        }


def compute_layout(typ: Type) -> Optional[LayoutInfo]:
    """
    Compute the memory layout for a type.

    Returns None if the type is unsized (e.g., void).

    For primitive types, returns simple size/alignment.
    For arrays, returns element_size * length.
    For records, computes field offsets with padding.

    Args:
        typ: The type to compute layout for

    Returns:
        LayoutInfo with size, alignment, and field offsets (for records)
    """
    if typ.is_void():
        return None

    size = typ.size_bytes
    if size is None:
        return None

    alignment = typ.alignment

    # For records, extract field offsets
    field_offsets: Tuple[Tuple[str, int], ...] = ()
    if typ.kind == TypeKind.RECORD:
        from src.types.compound import RecordType

        if isinstance(typ, RecordType):
            # Trigger layout computation
            _ = typ.size_bytes
            field_offsets = tuple((f.name, f.offset) for f in typ.fields)

    return LayoutInfo(size=size, alignment=alignment, field_offsets=field_offsets)


def align_up(value: int, alignment: int) -> int:
    """
    Round a value up to the nearest multiple of alignment.

    Args:
        value: The value to align
        alignment: The alignment (must be > 0)

    Returns:
        The aligned value
    """
    if alignment <= 0:
        raise ValueError("Alignment must be positive")
    return ((value + alignment - 1) // alignment) * alignment


def compute_array_layout(
    element_type: Type, length: int
) -> Tuple[int, int, List[int]]:
    """
    Compute layout for an array type.

    Returns (total_size, alignment, element_offsets).

    Args:
        element_type: The element type
        length: Number of elements

    Returns:
        Tuple of (total_size, alignment, list of element offsets)
    """
    elem_size = element_type.size_bytes
    if elem_size is None:
        raise ValueError("Cannot compute layout for array of unsized type")

    alignment = element_type.alignment
    # Elements are densely packed (no inter-element padding beyond alignment)
    # Each element starts at an aligned offset
    stride = align_up(elem_size, alignment)
    offsets = [i * stride for i in range(length)]
    total_size = stride * length if length > 0 else 0

    return total_size, alignment, offsets


def compute_struct_layout(
    field_types: List[Tuple[str, Type]]
) -> Tuple[int, int, List[Tuple[str, int]]]:
    """
    Compute C-like struct layout for a list of fields.

    Returns (total_size, alignment, field_offsets).

    Args:
        field_types: List of (field_name, field_type) tuples

    Returns:
        Tuple of (total_size, alignment, list of (name, offset) tuples)
    """
    if not field_types:
        return 0, 1, []

    offset = 0
    max_align = 1
    offsets: List[Tuple[str, int]] = []

    for name, ftype in field_types:
        field_size = ftype.size_bytes
        field_align = ftype.alignment

        if field_size is None:
            raise ValueError(f"Cannot compute layout for unsized field: {name}")

        # Align to field alignment
        offset = align_up(offset, field_align)
        offsets.append((name, offset))
        offset += field_size
        max_align = max(max_align, field_align)

    # Pad to struct alignment
    total_size = align_up(offset, max_align)
    return total_size, max_align, offsets
