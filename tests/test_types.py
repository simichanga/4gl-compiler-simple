# tests/test_types.py
"""
Unit tests for the types module.

Tests type creation, equality, layout computation, and registry.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from src.types import (
    Type,
    TypeKind,
    VoidType,
    IntegerType,
    SmallIntType,
    FloatType,
    CharType,
    DateType,
    StringType,
    ArrayType,
    RecordType,
    RecordField,
    TypeRegistry,
    LayoutInfo,
    compute_layout,
)
from src.types.layout import align_up, compute_struct_layout


class TestPrimitiveTypes:
    """Tests for primitive types."""

    def test_void_singleton(self):
        v1 = VoidType()
        v2 = VoidType()
        assert v1 is v2
        assert v1.kind == TypeKind.VOID
        assert v1.size_bytes is None
        assert v1.is_void()
        assert not v1.is_numeric()

    def test_integer_singleton(self):
        i1 = IntegerType()
        i2 = IntegerType()
        assert i1 is i2
        assert i1.kind == TypeKind.INTEGER
        assert i1.size_bytes == 4
        assert i1.alignment == 4
        assert i1.is_integral()
        assert i1.is_numeric()

    def test_smallint_singleton(self):
        s1 = SmallIntType()
        s2 = SmallIntType()
        assert s1 is s2
        assert s1.kind == TypeKind.SMALLINT
        assert s1.size_bytes == 2
        assert s1.alignment == 2
        assert s1.is_integral()

    def test_float_singleton(self):
        f1 = FloatType()
        f2 = FloatType()
        assert f1 is f2
        assert f1.kind == TypeKind.FLOAT
        assert f1.size_bytes == 8
        assert f1.alignment == 8
        assert f1.is_numeric()
        assert not f1.is_integral()

    def test_char_type(self):
        c10 = CharType(10)
        assert c10.kind == TypeKind.CHAR
        assert c10.size_bytes == 10
        assert c10.char_length == 10
        assert c10.alignment == 1
        assert not c10.is_numeric()

    def test_char_equality(self):
        c10a = CharType(10)
        c10b = CharType(10)
        c20 = CharType(20)
        assert c10a == c10b
        assert c10a != c20
        assert hash(c10a) == hash(c10b)

    def test_char_invalid_size(self):
        with pytest.raises(ValueError):
            CharType(0)
        with pytest.raises(ValueError):
            CharType(-1)

    def test_date_singleton(self):
        d1 = DateType()
        d2 = DateType()
        assert d1 is d2
        assert d1.kind == TypeKind.DATE
        assert d1.size_bytes == 8

    def test_string_singleton(self):
        s1 = StringType()
        s2 = StringType()
        assert s1 is s2
        assert s1.kind == TypeKind.STRING
        assert s1.size_bytes == 8  # Pointer size


class TestCoercion:
    """Tests for type coercion rules."""

    def test_same_type_coercion(self):
        i = IntegerType()
        assert i.can_coerce_to(i)

    def test_numeric_widening(self):
        s = SmallIntType()
        i = IntegerType()
        f = FloatType()
        # SMALLINT -> INTEGER -> FLOAT
        assert s.can_coerce_to(i)
        assert s.can_coerce_to(f)
        assert i.can_coerce_to(f)
        # No narrowing
        assert not i.can_coerce_to(s)
        assert not f.can_coerce_to(i)

    def test_char_no_numeric_coercion(self):
        c = CharType(10)
        i = IntegerType()
        assert not c.can_coerce_to(i)
        assert not i.can_coerce_to(c)


class TestArrayType:
    """Tests for array types."""

    def test_array_creation(self):
        elem = IntegerType()
        arr = ArrayType(elem, 10)
        assert arr.kind == TypeKind.ARRAY
        assert arr.element_type is elem
        assert arr.length == 10
        assert arr.is_aggregate()

    def test_array_size(self):
        elem = IntegerType()  # 4 bytes
        arr = ArrayType(elem, 10)
        assert arr.size_bytes == 40
        assert arr.alignment == 4

    def test_array_equality(self):
        i = IntegerType()
        arr1 = ArrayType(i, 10)
        arr2 = ArrayType(i, 10)
        arr3 = ArrayType(i, 20)
        assert arr1 == arr2
        assert arr1 != arr3
        assert hash(arr1) == hash(arr2)

    def test_array_invalid_length(self):
        with pytest.raises(ValueError):
            ArrayType(IntegerType(), 0)

    def test_nested_array(self):
        i = IntegerType()
        inner = ArrayType(i, 5)  # 20 bytes
        outer = ArrayType(inner, 3)  # 60 bytes
        assert outer.size_bytes == 60
        assert outer.element_type == inner


class TestRecordType:
    """Tests for record types."""

    def test_record_creation(self):
        fields = [
            RecordField("elem1", CharType(10)),
            RecordField("elem2", IntegerType()),
        ]
        rec = RecordType("lv_rec", fields)
        assert rec.kind == TypeKind.RECORD
        assert rec.name == "lv_rec"
        assert len(rec.fields) == 2
        assert rec.is_aggregate()

    def test_record_field_lookup(self):
        fields = [
            RecordField("elem1", CharType(10)),
            RecordField("elem2", IntegerType()),
        ]
        rec = RecordType(None, fields)
        f = rec.get_field("ELEM1")  # Case-insensitive
        assert f is not None
        assert f.name == "elem1"
        assert rec.has_field("elem2")
        assert not rec.has_field("nonexistent")

    def test_record_layout(self):
        # CHAR(10) = 10 bytes, align 1
        # INTEGER = 4 bytes, align 4
        # Layout: [10 bytes CHAR] [2 bytes pad] [4 bytes INT] = 16 bytes
        fields = [
            RecordField("c", CharType(10)),
            RecordField("i", IntegerType()),
        ]
        rec = RecordType(None, fields)
        assert rec.alignment == 4
        assert rec.size_bytes == 16  # 10 + 2 pad + 4
        # Check field offsets
        assert rec.get_field("c").offset == 0
        assert rec.get_field("i").offset == 12

    def test_record_equality(self):
        f1 = [RecordField("a", IntegerType()), RecordField("b", FloatType())]
        f2 = [RecordField("a", IntegerType()), RecordField("b", FloatType())]
        f3 = [RecordField("a", IntegerType()), RecordField("c", FloatType())]
        r1 = RecordType(None, f1)
        r2 = RecordType(None, f2)
        r3 = RecordType(None, f3)
        assert r1 == r2
        assert r1 != r3

    def test_nested_record(self):
        inner_fields = [RecordField("x", IntegerType())]
        inner = RecordType("inner", inner_fields)
        outer_fields = [
            RecordField("sub", inner),
            RecordField("y", FloatType()),
        ]
        outer = RecordType("outer", outer_fields)
        # inner: 4 bytes, align 4
        # outer: [4 bytes inner] [4 pad] [8 bytes float] = 16 bytes
        assert outer.size_bytes == 16
        assert outer.get_field("sub").field_type == inner

    def test_array_of_records(self):
        fields = [RecordField("x", IntegerType()), RecordField("y", IntegerType())]
        rec = RecordType(None, fields)  # 8 bytes, align 4
        arr = ArrayType(rec, 20)
        assert arr.size_bytes == 160
        assert arr.alignment == 4


class TestTypeRegistry:
    """Tests for type registry."""

    def test_builtin_types(self):
        reg = TypeRegistry()
        assert reg.integer == IntegerType()
        assert reg.float == FloatType()
        assert reg.void == VoidType()

    def test_char_caching(self):
        reg = TypeRegistry()
        c1 = reg.char(10)
        c2 = reg.char(10)
        assert c1 is c2

    def test_from_name(self):
        reg = TypeRegistry()
        assert reg.from_name("INTEGER") == IntegerType()
        assert reg.from_name("integer") == IntegerType()
        assert reg.from_name("CHAR", 20) == CharType(20)

    def test_register_named_type(self):
        reg = TypeRegistry()
        rec = RecordType("MyRec", [RecordField("a", IntegerType())])
        reg.register("MyRec", rec)
        assert reg.lookup("myrec") == rec
        assert reg.has_type("MYREC")

    def test_register_duplicate_fails(self):
        reg = TypeRegistry()
        rec = RecordType("MyRec", [RecordField("a", IntegerType())])
        reg.register("MyRec", rec)
        with pytest.raises(ValueError):
            reg.register("myrec", rec)

    def test_unknown_type_raises(self):
        reg = TypeRegistry()
        with pytest.raises(ValueError):
            reg.from_name("UNKNOWN")


class TestLayout:
    """Tests for layout utilities."""

    def test_align_up(self):
        assert align_up(0, 4) == 0
        assert align_up(1, 4) == 4
        assert align_up(4, 4) == 4
        assert align_up(5, 4) == 8
        assert align_up(7, 8) == 8

    def test_compute_layout_primitive(self):
        i = IntegerType()
        layout = compute_layout(i)
        assert layout is not None
        assert layout.size == 4
        assert layout.alignment == 4
        assert layout.field_offsets == ()

    def test_compute_layout_void(self):
        v = VoidType()
        layout = compute_layout(v)
        assert layout is None

    def test_compute_layout_record(self):
        fields = [
            RecordField("a", SmallIntType()),  # 2 bytes
            RecordField("b", IntegerType()),  # 4 bytes
        ]
        rec = RecordType(None, fields)
        layout = compute_layout(rec)
        assert layout is not None
        assert layout.size == 8  # 2 + 2 pad + 4
        assert layout.alignment == 4
        assert ("a", 0) in layout.field_offsets
        assert ("b", 4) in layout.field_offsets

    def test_compute_struct_layout(self):
        fields = [
            ("a", SmallIntType()),
            ("b", IntegerType()),
            ("c", CharType(3)),
        ]
        size, align, offsets = compute_struct_layout(fields)
        # Layout: [2 a] [2 pad] [4 b] [3 c] [1 pad] = 12 bytes, align 4
        assert size == 12
        assert align == 4
        assert offsets == [("a", 0), ("b", 4), ("c", 8)]
