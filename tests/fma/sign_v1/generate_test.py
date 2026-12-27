
import struct
from itertools import product
from pathlib import Path


# ==================================================
# 1. Configuration
# ==================================================

OUTPUT_DIR = Path(__file__).resolve().parent

INSTRUCTIONS = {
    "fmadd.s":  0b000,
    "fmsub.s":  0b001,
    "fnmsub.s": 0b010,
    "fnmadd.s": 0b011,
    "fmul.s":   0b100,
    "fadd.s":   0b110,
    "fsub.s":   0b111,
}

X_MAGNITUDE = 2.0
Y_MAGNITUDE = 3.0
Z_MAGNITUDE = 4.0


# ==================================================
# 2. Helper functions
# ==================================================

def float_to_bits(value):
    return struct.unpack(
        ">I", struct.pack(">f", value)
    )[0]


def signed_value(magnitude, sign):
    return -magnitude if sign else magnitude


def calculate_sign_outputs(xs, ys, zs, opctrl):

    b0 = opctrl & 1
    b1 = (opctrl >> 1) & 1
    b2 = (opctrl >> 2) & 1

    # Equations from fmasign.sv
    ps = xs ^ ys ^ (b1 & (1 - b2))
    aligned_sign = zs ^ b0
    inva = aligned_sign ^ ps

    return ps, aligned_sign, inva


# ==================================================
# 3. Generate reachable test vectors
# ==================================================

vectors = []

for instruction, opctrl in INSTRUCTIONS.items():

    for xs, ys, zs in product([0, 1], repeat=3):

        # Multiplication forces Z to positive zero
        if instruction == "fmul.s" and zs != 0:
            continue

        # Addition/subtraction forces Y to positive one
        if instruction in ("fadd.s", "fsub.s") and ys != 0:
            continue

        # Internal FMA operand values
        x = signed_value(X_MAGNITUDE, xs)
        y = signed_value(Y_MAGNITUDE, ys)
        z = signed_value(Z_MAGNITUDE, zs)

        if instruction == "fmul.s":
            z = 0.0

        if instruction in ("fadd.s", "fsub.s"):
            y = 1.0

        ps, aligned_sign, inva = calculate_sign_outputs(
            xs, ys, zs, opctrl
        )

        # Expected mathematical result
        effective_product = (-1 if ps else 1) * abs(x * y)
        effective_addend = (-1 if aligned_sign else 1) * abs(z)

        result = effective_product + effective_addend

        vectors.append({
            "instruction": instruction,
            "opctrl": opctrl,
            "xs": xs,
            "ys": ys,
            "zs": zs,
            "x": x,
            "y": y,
            "z": z,
            "ps": ps,
            "as": aligned_sign,
            "inva": inva,
            "result": result,
        })


# ==================================================
# 4. Verification
# ==================================================

assert len(vectors) == 44

unique_inputs = {
    (v["opctrl"], v["xs"], v["ys"], v["zs"])
    for v in vectors
}

assert len(unique_inputs) == 44

for instruction in INSTRUCTIONS:

    count = sum(
        v["instruction"] == instruction
        for v in vectors
    )

    expected_count = (
        8 if instruction.startswith(
            ("fmadd", "fmsub", "fnmadd", "fnmsub")
        ) else 4
    )

    assert count == expected_count

# Verify both logic values occur on every signal
for signal in ("xs", "ys", "zs", "ps", "as", "inva"):
    assert {v[signal] for v in vectors} == {0, 1}

# Verify all four effective sign combinations
output_pairs = {
    (v["ps"], v["as"])
    for v in vectors
}

assert output_pairs == {
    (0, 0), (0, 1), (1, 0), (1, 1)
}

# Independently verify the arithmetic results
for v in vectors:

    x, y, z = v["x"], v["y"], v["z"]

    expected = {
        "fmadd.s":  x * y + z,
        "fmsub.s":  x * y - z,
        "fnmsub.s": -(x * y) + z,
        "fnmadd.s": -(x * y) - z,
        "fmul.s":   x * y,
        "fadd.s":   x + z,
        "fsub.s":   x - z,
    }[v["instruction"]]

    assert v["result"] == expected


# ==================================================
# 5. Generate vectors.txt
# ==================================================

lines = [
    "FMA SIGN SELF-TEST - VERSION 1",
    "=" * 60,
    "",
    f"Total test vectors: {len(vectors)}",
    "",
]

for i, v in enumerate(vectors, start=1):

    lines.extend([
        f"Vector {i}: {v['instruction']}",
        "-" * 50,
        f"OpCtrl = {v['opctrl']:03b}",
        "",
        f"X = {v['x']:+g} (0x{float_to_bits(v['x']):08x})",
        f"Y = {v['y']:+g} (0x{float_to_bits(v['y']):08x})",
        f"Z = {v['z']:+g} (0x{float_to_bits(v['z']):08x})",
        "",
        f"Xs   = {v['xs']}",
        f"Ys   = {v['ys']}",
        f"Zs   = {v['zs']}",
        "",
        f"Ps   = {v['ps']}",
        f"As   = {v['as']}",
        f"InvA = {v['inva']}",
        "",
        f"Expected result = {v['result']:+g}",
        f"Result bits = 0x{float_to_bits(v['result']):08x}",
        "",
    ])

output_file = OUTPUT_DIR / "vectors.txt"

output_file.write_text("\n".join(lines) + "\n")


# ==================================================
# 6. Summary
# ==================================================

print("FMA SIGN TEST GENERATION")
print("=" * 40)

for instruction in INSTRUCTIONS:

    count = sum(
        v["instruction"] == instruction
        for v in vectors
    )

    print(f"{instruction:12s}: {count} vectors")

print()
print(f"Total vectors: {len(vectors)}")
print(f"Unique input combinations: {len(unique_inputs)}")
print(f"Effective sign combinations: {len(output_pairs)}")
print(f"Generated: {output_file.name}")
print("All verification checks passed.")



# ==================================================
# 7. Generate RISC-V assembly
# ==================================================

FUSED_INSTRUCTIONS = {
    "fmadd.s",
    "fmsub.s",
    "fnmsub.s",
    "fnmadd.s",
}

assembly = [
    "/* FMA sign self-test - Version 1 */",
    "/* Generated by generate_test.py */",
    '#include "sbst.inc"',
    "",
    "SBST_BEGIN",
    "    SBST_SIG_INIT",
    "    SBST_FPU_BEGIN",
]

for i, v in enumerate(vectors, start=1):

    instruction = v["instruction"]

    x = v["x"]
    y = v["y"]
    z = v["z"]

    assembly.extend([
        "",
        f"    /* Vector {i}: {instruction} */",
        f"    /* OpCtrl = {v['opctrl']:03b} */",
        f"    /* X = {x:+g}, Y = {y:+g}, Z = {z:+g} */",
        f"    /* Xs = {v['xs']}, Ys = {v['ys']}, Zs = {v['zs']} */",
        f"    /* Ps = {v['ps']}, As = {v['as']}, InvA = {v['inva']} */",
        f"    /* Expected result = {v['result']:+g} */",
    ])

    bits_x = float_to_bits(x)

    # ----------------------------------------------
    # Group A: Fused operations
    # ----------------------------------------------

    if instruction in FUSED_INSTRUCTIONS:

        bits_y = float_to_bits(y)
        bits_z = float_to_bits(z)

        assembly.extend([
            f"    li       a1, 0x{bits_x:08x}",
            f"    li       a2, 0x{bits_y:08x}",
            f"    li       a3, 0x{bits_z:08x}",
            "    fmv.w.x  fa1, a1",
            "    fmv.w.x  fa2, a2",
            "    fmv.w.x  fa3, a3",
            f"    {instruction:9s}fa4, fa1, fa2, fa3",
        ])

    # ----------------------------------------------
    # Group B: Multiplication
    # ----------------------------------------------

    elif instruction == "fmul.s":

        bits_y = float_to_bits(y)

        assembly.extend([
            f"    li       a1, 0x{bits_x:08x}",
            f"    li       a2, 0x{bits_y:08x}",
            "    fmv.w.x  fa1, a1",
            "    fmv.w.x  fa2, a2",
            "    fmul.s   fa4, fa1, fa2",
        ])

    # ----------------------------------------------
    # Group C: Addition and subtraction
    # ----------------------------------------------

    elif instruction in ("fadd.s", "fsub.s"):

        # Internal Z comes from the second register
        bits_z = float_to_bits(z)

        assembly.extend([
            f"    li       a1, 0x{bits_x:08x}",
            f"    li       a2, 0x{bits_z:08x}",
            "    fmv.w.x  fa1, a1",
            "    fmv.w.x  fa2, a2",
            f"    {instruction:9s}fa4, fa1, fa2",
        ])

    else:
        raise ValueError(f"Unknown instruction: {instruction}")

    # Collect arithmetic result into signature
    assembly.extend([
        "    fmv.x.w  a4, fa4",
        "    SBST_SIG a4",
    ])


# Finish the self-test
assembly.extend([
    "",
    "    SBST_FPU_END",
    "    ret",
    "SBST_END",
])


# ==================================================
# 8. Verify generated assembly
# ==================================================

instruction_counts = {
    instruction: 0
    for instruction in INSTRUCTIONS
}

for line in assembly:

    tokens = line.strip().split()

    if tokens and tokens[0] in instruction_counts:
        instruction_counts[tokens[0]] += 1

arithmetic_count = sum(instruction_counts.values())

signature_count = sum(
    line.strip() == "SBST_SIG a4"
    for line in assembly
)

assert arithmetic_count == len(vectors)
assert signature_count == len(vectors)

for instruction, count in instruction_counts.items():

    expected_count = sum(
        v["instruction"] == instruction
        for v in vectors
    )

    assert count == expected_count


# ==================================================
# 9. Save assembly file
# ==================================================

assembly_file = OUTPUT_DIR / "sign_v1.S"

assembly_file.write_text(
    "\n".join(assembly) + "\n"
)

print()
print("ASSEMBLY GENERATION COMPLETE")
print("=" * 40)

for instruction, count in instruction_counts.items():
    print(f"{instruction:12s}: {count}")

print()
print(f"Generated: {assembly_file.name}")
print(f"Assembly lines: {len(assembly)}")
print(f"Arithmetic instructions: {arithmetic_count}")
print(f"Signature updates: {signature_count}")
print("All assembly verification checks passed.")
