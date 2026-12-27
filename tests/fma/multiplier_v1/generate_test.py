
"""Generate candidate significand patterns for the FMA multiplier."""

import struct
from pathlib import Path


FRACTION_MASK = 0x7fffff


# Construct a normal IEEE 754 single-precision operand.
def make_float_bits(fraction, exponent=127, sign=0):
    assert 0 <= fraction <= FRACTION_MASK
    assert 1 <= exponent <= 254
    assert sign in (0, 1)

    return (
        (sign << 31)
        | (exponent << 23)
        | fraction
    )


# Convert IEEE 754 bits to a decimal value.
def bits_to_float(bits):
    return struct.unpack(">f", struct.pack(">I", bits))[0]


# Extract the 24-bit significand of a normal number.
def get_significand(bits):
    fraction = bits & FRACTION_MASK
    return (1 << 23) | fraction


# Basic fraction patterns.
patterns = [
    ("All zeros",     0x000000),
    ("All ones",      0x7fffff),
    ("Alternating A", 0x2aaaaa),
    ("Alternating B", 0x555555),
]


# Walking-one patterns.
for i in range(23):
    fraction = 1 << i
    patterns.append((f"Walking one - bit {i}", fraction))


# Walking-zero patterns.
for i in range(23):
    fraction = FRACTION_MASK ^ (1 << i)
    patterns.append((f"Walking zero - bit {i}", fraction))


# Verify the generated patterns.
assert len(patterns) == 50
assert len(set(f for _, f in patterns)) == 50

combined_ones = 0
combined_zeros = 0

for name, fraction in patterns:
    combined_ones |= fraction
    combined_zeros |= FRACTION_MASK ^ fraction

assert combined_ones == FRACTION_MASK
assert combined_zeros == FRACTION_MASK


# Generate human-readable pattern documentation.
lines = [
    "FMA MULTIPLIER CANDIDATE PATTERNS",
    "=" * 50,
]

for i, (name, fraction) in enumerate(patterns, 1):

    bits = make_float_bits(fraction)
    value = bits_to_float(bits)
    significand = get_significand(bits)

    lines.extend([
        "",
        f"Pattern {i}: {name}",
        f"Fraction:    {fraction:023b}",
        f"Significand: {significand:024b}",
        f"IEEE 754:    0x{bits:08x}",
        f"Decimal:     {value:.10f}",
        f"Number of 1s: {significand.bit_count()}",
    ])


# Add statistics.
lines.extend([
    "",
    "=" * 50,
    "Basic patterns: 4",
    "Walking-one patterns: 23",
    "Walking-zero patterns: 23",
    f"Total patterns: {len(patterns)}",
    "All patterns are unique.",
    "Every fraction bit takes both 0 and 1.",
    "All verification checks passed.",
])


# Save the candidate patterns.
output_file = Path(__file__).resolve().parent / "patterns.txt"

output_file.write_text("\n".join(lines) + "\n")


print(f"Generated: {output_file.name}")
print(f"Total patterns: {len(patterns)}")
print("All verification checks passed.")


# ==========================================
# Select multiplier operand pairs
# ==========================================

vectors = []

basic_patterns = patterns[:4]
walking_ones = patterns[4:27]
walking_zeros = patterns[27:50]

all_ones = FRACTION_MASK


# Group 1: Basic combinations.
for name_a, fraction_a in basic_patterns:
    for name_b, fraction_b in basic_patterns:
        vectors.append((
            f"{name_a} x {name_b}",
            fraction_a,
            fraction_b
        ))


# Groups 2 and 3: Walking-one combinations.
for name, fraction in walking_ones:

    vectors.append((
        f"{name} x All ones",
        fraction,
        all_ones
    ))

    vectors.append((
        f"All ones x {name}",
        all_ones,
        fraction
    ))


# Groups 4 and 5: Walking-zero combinations.
for name, fraction in walking_zeros:

    vectors.append((
        f"{name} x All ones",
        fraction,
        all_ones
    ))

    vectors.append((
        f"All ones x {name}",
        all_ones,
        fraction
    ))


# Verify selected operand pairs.
assert len(vectors) == 108

unique_pairs = {
    (fraction_a, fraction_b)
    for _, fraction_a, fraction_b in vectors
}

assert len(unique_pairs) == len(vectors)


# Generate vector documentation.
vector_lines = [
    "FMA MULTIPLIER TEST VECTORS",
    "=" * 50,
]

for i, (description, fraction_a, fraction_b) in enumerate(vectors, 1):

    bits_a = make_float_bits(fraction_a)
    bits_b = make_float_bits(fraction_b)

    vector_lines.extend([
        "",
        f"Vector {i}: {description}",
        f"A: 0x{bits_a:08x}",
        f"B: 0x{bits_b:08x}",
        f"A significand: {get_significand(bits_a):024b}",
        f"B significand: {get_significand(bits_b):024b}",
        f"A decimal: {bits_to_float(bits_a):.10f}",
        f"B decimal: {bits_to_float(bits_b):.10f}",
    ])


# Add vector statistics.
vector_lines.extend([
    "",
    "=" * 50,
    "Basic combinations: 16",
    "Walking-one combinations: 46",
    "Walking-zero combinations: 46",
    f"Total vectors: {len(vectors)}",
    "All ordered operand pairs are unique.",
    "All verification checks passed.",
])


# Save the selected vectors.
vectors_file = Path(__file__).resolve().parent / "vectors.txt"

vectors_file.write_text("\n".join(vector_lines) + "\n")

print(f"Generated: {vectors_file.name}")
print(f"Total vectors: {len(vectors)}")
print("All vector verification checks passed.")


# ==========================================
# Generate multiplier assembly test
# ==========================================

assembly = [
    "/* FMA multiplier self-test - Version 1 */",
    "/* Generated by generate_test.py */",
    '#include "sbst.inc"',
    "",
    "SBST_BEGIN",
    "    SBST_SIG_INIT",
    "    SBST_FPU_BEGIN",
]


# Generate one multiplication per selected vector.
for i, (description, fraction_a, fraction_b) in enumerate(vectors, 1):

    bits_a = make_float_bits(fraction_a)
    bits_b = make_float_bits(fraction_b)

    assembly.extend([
        "",
        f"    /* Vector {i}: {description} */",

        # Load operand bit patterns.
        f"    li       a1, 0x{bits_a:08x}",
        f"    li       a2, 0x{bits_b:08x}",

        # Transfer operands to floating-point registers.
        "    fmv.w.x  fa1, a1",
        "    fmv.w.x  fa2, a2",

        # Multiply the operands.
        "    fmul.s   fa4, fa1, fa2",

        # Transfer the result and update the signature.
        "    fmv.x.w  a4, fa4",
        "    SBST_SIG a4",
    ])


# Restore processor state and return.
assembly.extend([
    "",
    "    SBST_FPU_END",
    "    ret",
    "SBST_END",
])


# Verify arithmetic instructions and signature updates.
assert sum(
    line.strip().startswith("fmul.s ")
    for line in assembly
) == len(vectors)

assert sum(
    line.strip() == "SBST_SIG a4"
    for line in assembly
) == len(vectors)


# Save the assembly file.
assembly_file = Path(__file__).resolve().parent / "multiplier_v1.S"

assembly_file.write_text("\n".join(assembly) + "\n")


# Print assembly statistics.
print(f"Generated: {assembly_file.name}")
print(f"Assembly lines: {len(assembly)}")
print(f"Multiplication instructions: {len(vectors)}")
print(f"Signature updates: {len(vectors)}")
print("All assembly verification checks passed.")

