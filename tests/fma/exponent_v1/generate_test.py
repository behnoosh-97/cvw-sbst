
"""Generate candidate exponent patterns for the FMA exponent adder."""

import struct
from pathlib import Path


EXPONENT_MASK = 0xff
BIAS = 127


# Construct a positive normal IEEE 754 operand.
def make_float_bits(exponent):
    assert 1 <= exponent <= 254
    return exponent << 23


# Convert IEEE 754 bits to a decimal value.
def bits_to_float(bits):
    return struct.unpack(">f", struct.pack(">I", bits))[0]


# Store unique exponent patterns and their descriptions.
patterns = {}


def add_pattern(name, exponent):
    assert 1 <= exponent <= 254

    if exponent not in patterns:
        patterns[exponent] = []

    patterns[exponent].append(name)


# Basic exponent patterns.
add_pattern("Minimum normal", 1)
add_pattern("Bias", 127)
add_pattern("Bias + 1", 128)
add_pattern("Maximum normal", 254)


# Alternating exponent patterns.
add_pattern("Alternating A", 0x55)
add_pattern("Alternating B", 0xaa)


# Walking-one patterns.
for i in range(8):
    exponent = 1 << i
    add_pattern(f"Walking one - bit {i}", exponent)


# Walking-zero patterns.
for i in range(8):
    exponent = EXPONENT_MASK ^ (1 << i)
    add_pattern(f"Walking zero - bit {i}", exponent)


# Bias boundary patterns.
for exponent in [126, 127, 128, 129]:
    add_pattern("Bias boundary", exponent)


# Verify exponent patterns.
assert len(patterns) == 20

combined_ones = 0
combined_zeros = 0

for exponent in patterns:
    combined_ones |= exponent
    combined_zeros |= EXPONENT_MASK ^ exponent

assert combined_ones == EXPONENT_MASK
assert combined_zeros == EXPONENT_MASK


# Generate human-readable documentation.
lines = [
    "FMA EXPONENT CANDIDATE PATTERNS",
    "=" * 50,
]

for i, (exponent, names) in enumerate(patterns.items(), 1):

    bits = make_float_bits(exponent)
    value = bits_to_float(bits)

    lines.extend([
        "",
        f"Pattern {i}: {' / '.join(names)}",
        f"Exponent binary:   {exponent:08b}",
        f"Biased exponent:   {exponent}",
        f"Actual exponent:   {exponent - BIAS}",
        f"IEEE 754:          0x{bits:08x}",
        f"Decimal:           {value:.10e}",
        f"Number of 1s:      {exponent.bit_count()}",
    ])


# Add statistics.
lines.extend([
    "",
    "=" * 50,
    "Original candidate entries: 26",
    f"Unique exponent patterns: {len(patterns)}",
    f"Duplicates removed: {26 - len(patterns)}",
    "All exponents represent normal operands.",
    "Every exponent bit takes both 0 and 1.",
    "All verification checks passed.",
])


# Save candidate patterns.
output_file = Path(__file__).resolve().parent / "patterns.txt"

output_file.write_text("\n".join(lines) + "\n")


print(f"Generated: {output_file.name}")
print(f"Total unique patterns: {len(patterns)}")
print("All verification checks passed.")



# ==================================================
# SECTION 2: Generate exponent test vectors
# ==================================================

vectors = {}


def add_vector(description, xe, ye):

    assert 0 <= xe <= 254
    assert 0 <= ye <= 254

    key = (xe, ye)

    if key not in vectors:
        vectors[key] = []

    vectors[key].append(description)


# --------------------------------------------------
# Group A: Individual exponent input patterns
# --------------------------------------------------

for exponent in patterns:

    add_vector(
        "A: Variable Xe, fixed Ye",
        exponent, BIAS
    )

    add_vector(
        "A: Fixed Xe, variable Ye",
        BIAS, exponent
    )


# --------------------------------------------------
# Group B: Carry-oriented exponent pairs
# --------------------------------------------------

carry_pairs = [
    (15, 113),
    (31, 97),
    (63, 65),
    (127, 129),
    (191, 65),
    (254, 2),
]

for xe, ye in carry_pairs:

    add_vector("B: Carry propagation", xe, ye)
    add_vector("B: Carry propagation - swapped", ye, xe)


# --------------------------------------------------
# Group C: Bias subtraction boundaries
# --------------------------------------------------

boundary_pairs = [
    (63, 63),
    (63, 64),
    (64, 64),
    (64, 65),
]

for xe, ye in boundary_pairs:

    add_vector("C: Bias boundary", xe, ye)

    if xe != ye:
        add_vector("C: Bias boundary - swapped", ye, xe)


# --------------------------------------------------
# Group D: Extended exponent bits
# --------------------------------------------------

extended_pairs = [
    (1, 1),
    (1, 125),
    (191, 191),
    (192, 191),
    (254, 254),
]

for xe, ye in extended_pairs:

    add_vector("D: Extended exponent", xe, ye)

    if xe != ye:
        add_vector("D: Extended exponent - swapped", ye, xe)


# --------------------------------------------------
# Group E: Zero-detection logic
# --------------------------------------------------

add_vector("E: Neither operand zero", 128, 129)
add_vector("E: X is zero", 0, 129)
add_vector("E: Y is zero", 128, 0)
add_vector("E: Both operands zero", 0, 0)


# --------------------------------------------------
# Construct operand bits, including positive zero
# --------------------------------------------------

def operand_bits(exponent):

    if exponent == 0:
        return 0x00000000

    return make_float_bits(exponent)


# --------------------------------------------------
# Calculate expected internal product exponent
# --------------------------------------------------

def calculate_pe(xe, ye):

    if xe == 0 or ye == 0:
        return 0

    return xe + ye - BIAS


# --------------------------------------------------
# Verify vectors
# --------------------------------------------------

assert len(vectors) == 66

zero_combinations = {
    (int(xe == 0), int(ye == 0))
    for xe, ye in vectors
}

assert zero_combinations == {
    (0, 0),
    (0, 1),
    (1, 0),
    (1, 1),
}

pe_values = [
    calculate_pe(xe, ye)
    for xe, ye in vectors
]

assert min(pe_values) == -125
assert max(pe_values) == 381

combined_pe_ones = 0
combined_pe_zeros = 0

for pe in pe_values:

    pe_bits = pe & 0x3ff

    combined_pe_ones |= pe_bits
    combined_pe_zeros |= 0x3ff ^ pe_bits

assert combined_pe_ones == 0x3ff
assert combined_pe_zeros == 0x3ff


# --------------------------------------------------
# Generate vector documentation
# --------------------------------------------------

vector_lines = [
    "FMA EXPONENT TEST VECTORS",
    "=" * 60,
]

for i, ((xe, ye), descriptions) in enumerate(
    vectors.items(), 1
):

    bits_x = operand_bits(xe)
    bits_y = operand_bits(ye)

    xzero = int(xe == 0)
    yzero = int(ye == 0)
    pzero = xzero | yzero

    pe = calculate_pe(xe, ye)
    pe_bits = pe & 0x3ff

    vector_lines.extend([
        "",
        f"Vector {i}: {' / '.join(descriptions)}",
        f"Xe:       {xe:3d} ({xe:08b})",
        f"Ye:       {ye:3d} ({ye:08b})",
        f"X IEEE:   0x{bits_x:08x}",
        f"Y IEEE:   0x{bits_y:08x}",
        f"X value:  {bits_to_float(bits_x):.10e}",
        f"Y value:  {bits_to_float(bits_y):.10e}",
        f"XZero:    {xzero}",
        f"YZero:    {yzero}",
        f"PZero:    {pzero}",
        f"Pe:       {pe}",
        f"Pe bits:  {pe_bits:010b}",
    ])


# --------------------------------------------------
# Add statistics
# --------------------------------------------------

vector_lines.extend([
    "",
    "=" * 60,
    f"Total unique vectors: {len(vectors)}",
    f"Minimum Pe: {min(pe_values)}",
    f"Maximum Pe: {max(pe_values)}",
    "All four zero-flag combinations included.",
    "Every expected Pe bit takes both 0 and 1.",
    "All vector verification checks passed.",
])


# --------------------------------------------------
# Save vectors
# --------------------------------------------------

vector_file = (
    Path(__file__).resolve().parent / "vectors.txt"
)

vector_file.write_text(
    "\n".join(vector_lines) + "\n"
)

print(f"Generated: {vector_file.name}")
print(f"Total vectors: {len(vectors)}")
print(f"Minimum Pe: {min(pe_values)}")
print(f"Maximum Pe: {max(pe_values)}")
print("All vector verification checks passed.")




# ==================================================
# SECTION 3: Generate RISC-V assembly
# ==================================================

assembly = [
    "/* FMA exponent self-test - Version 1 */",
    "/* Generated by generate_test.py */",
    '#include "sbst.inc"',
    "",
    "SBST_BEGIN",
    "    SBST_SIG_INIT",
    "    SBST_FPU_BEGIN",
]


# Generate assembly for every unique operand pair.

for i, ((xe, ye), descriptions) in enumerate(
    vectors.items(), 1
):

    bits_x = operand_bits(xe)
    bits_y = operand_bits(ye)

    pe = calculate_pe(xe, ye)

    description = " / ".join(descriptions)

    assembly.extend([
        "",
        f"    /* Vector {i}: {description} */",
        f"    /* Xe = {xe}, Ye = {ye}, Pe = {pe} */",
        f"    li       a1, 0x{bits_x:08x}",
        f"    li       a2, 0x{bits_y:08x}",
        "    fmv.w.x  fa1, a1",
        "    fmv.w.x  fa2, a2",
        "    fmul.s   fa4, fa1, fa2",
        "    fmv.x.w  a4, fa4",
        "    SBST_SIG a4",
    ])


# Finish the self-test.

assembly.extend([
    "",
    "    SBST_FPU_END",
    "    ret",
    "SBST_END",
])


# --------------------------------------------------
# Verify generated assembly
# --------------------------------------------------

multiplication_count = sum(
    line.strip().startswith("fmul.s ")
    for line in assembly
)

signature_count = sum(
    line.strip() == "SBST_SIG a4"
    for line in assembly
)

assert multiplication_count == len(vectors)
assert signature_count == len(vectors)


# --------------------------------------------------
# Save assembly file
# --------------------------------------------------

assembly_file = (
    Path(__file__).resolve().parent / "exponent_v1.S"
)

assembly_file.write_text(
    "\n".join(assembly) + "\n"
)


# Print generation statistics.

print(f"Generated: {assembly_file.name}")
print(f"Assembly lines: {len(assembly)}")
print(f"Multiplication instructions: {multiplication_count}")
print(f"Signature updates: {signature_count}")
print("All assembly verification checks passed.")

