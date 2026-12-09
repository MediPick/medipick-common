"""Unit tests for canonical public order number generation (`MP-XXXXXXXXXX`)."""
from medipick_core.utils.order_number import (
    CROCKFORD_BASE32,
    ORDER_NUMBER_PATTERN,
    generate_order_number,
)


def test_generate_order_number_format_and_alphabet():
    generated = {generate_order_number() for _ in range(200)}
    assert len(generated) == 200
    for code in generated:
        assert code.startswith("MP-")
        assert len(code) == 13
        assert ORDER_NUMBER_PATTERN.match(code)
        body = code[3:]
        assert all(ch in CROCKFORD_BASE32 for ch in body)
        for forbidden in ("I", "L", "O", "U"):
            assert forbidden not in body
