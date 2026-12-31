from pathlib import Path
from collections import Counter
import re

# ============================================================
# PART 1: UNIFIED FMA VECTOR GENERATION
# ============================================================

ROOT = Path(__file__).resolve().parent
FMA_DIR = ROOT.parent

SOURCE_TESTS = {
    "directed_v1": 56,
    "multiplier_v1": 108,
    "exponent_v1": 66,
    "sign_v1": 44,
    "alignment_v1": 84,
    "adder_v1": 83,
    "lza_v1": 131,
}

BINARY_OPS = {
    "fadd.s",
    "fsub.s",
    "fmul.s",
}

FUSED_OPS = {
    "fmadd.s",
    "fmsub.s",
    "fnmadd.s",
    "fnmsub.s",
}

ALL_OPS = BINARY_OPS | FUSED_OPS

ROUNDING_MODES = {
    "rne",
    "rtz",
    "rdn",
    "rup",
    "rmm",
}


# ============================================================
# 1. EXTRACT VECTORS FROM ORIGINAL ASSEMBLY
# ============================================================

def extract_vectors(test_name):

    path = FMA_DIR / test_name / f"{test_name}.S"

    source = path.read_text()

    # Remove assembly comments.

    source = re.sub(
        r"/\*.*?\*/",
        "",
        source,
        flags=re.DOTALL
    )

    integer_regs = {}
    float_regs = {}
    vectors = []

    for line_number, raw_line in enumerate(
        source.splitlines(), start=1
    ):

        line = raw_line.strip()

        if not line:
            continue

        if line == '#include "sbst.inc"':
            continue

        parts = line.replace(",", " ").split()

        op = parts[0]
        args = parts[1:]

        # Standard test wrapper.

        if line in {
            "SBST_BEGIN",
            "SBST_SIG_INIT",
            "SBST_FPU_BEGIN",
            "SBST_FPU_END",
            "SBST_END",
            "ret",
        }:
            continue

        # Track integer register values.

        if op == "li":

            assert len(args) == 2

            reg, value = args

            assert reg in {"a1", "a2", "a3"}

            integer_regs[reg] = (
                int(value, 0) & 0xFFFFFFFF
            )

            continue

        # Track floating-point register values.

        if op == "fmv.w.x":

            assert len(args) == 2

            dst, src = args

            assert dst in {"fa1", "fa2", "fa3"}

            float_regs[dst] = integer_regs[src]

            continue

        # Extract arithmetic operations.

        if op in ALL_OPS:

            registers = ["fa4", "fa1", "fa2"]

            if op in FUSED_OPS:
                registers.append("fa3")

            n = len(registers)

            assert args[:n] == registers

            assert len(args) in {n, n + 1}

            # Normalize dynamic rounding to RNE.
            # SBST_FPU_BEGIN initializes fcsr to zero.

            rounding = "rne"

            if len(args) == n + 1:

                rounding = args[-1]

                if rounding == "dyn":
                    rounding = "rne"

            assert rounding in ROUNDING_MODES

            x = float_regs["fa1"]
            y = float_regs["fa2"]

            if op in FUSED_OPS:
                z = float_regs["fa3"]
            else:
                z = None

            vectors.append({
                "operation": op,
                "x": x,
                "y": y,
                "z": z,
                "rounding": rounding,
                "sources": [
                    f"{test_name}:{len(vectors) + 1}"
                ],
            })

            continue

        # Original observation instructions.
        # These will be regenerated uniformly in Part 2.

        if op == "fmv.x.w":

            assert args == ["a4", "fa4"]

            continue

        if op == "SBST_SIG":

            assert args == ["a4"]

            continue

        if op == "fsflags":

            assert args == ["zero"]

            continue

        if op == "frflags":

            assert args == ["a4"]

            continue

        # Reject any unexpected instruction.

        raise ValueError(
            f"{test_name}:{line_number}: "
            f"Unsupported instruction: {line}"
        )

    return vectors


# ============================================================
# 2. IMPORT ALL ORIGINAL VECTORS
# ============================================================

all_vectors = []

print("=" * 65)
print("FMA COMBINED SELF-TEST - VERSION 1")
print("=" * 65)

print("\nSOURCE VECTOR IMPORT")
print("-" * 65)

for test_name, expected_count in SOURCE_TESTS.items():

    extracted = extract_vectors(test_name)

    actual_count = len(extracted)

    assert actual_count == expected_count, (
        f"{test_name}: expected {expected_count}, "
        f"found {actual_count}"
    )

    all_vectors.extend(extracted)

    print(
        f"{test_name:20s}: "
        f"{actual_count:3d} vectors [OK]"
    )

assert len(all_vectors) == 572

print("-" * 65)
print(f"Total imported vectors: {len(all_vectors)}")


# ============================================================
# 3. REMOVE DUPLICATE VECTORS
# ============================================================

def vector_key(vector):

    return (
        vector["operation"],
        vector["x"],
        vector["y"],
        vector["z"],
        vector["rounding"],
    )


unique_map = {}

for vector in all_vectors:

    key = vector_key(vector)

    if key in unique_map:

        unique_map[key]["sources"].extend(
            vector["sources"]
        )

    else:

        unique_map[key] = {
            **vector,
            "sources": vector["sources"].copy(),
        }


unique_vectors = list(unique_map.values())

removed_count = (
    len(all_vectors) - len(unique_vectors)
)

reduction = (
    100 * removed_count / len(all_vectors)
)


# ============================================================
# 4. VALIDATE THE UNIFIED VECTOR SET
# ============================================================

original_keys = {
    vector_key(v) for v in all_vectors
}

unique_keys = {
    vector_key(v) for v in unique_vectors
}

assert original_keys == unique_keys

assert len(unique_keys) == len(unique_vectors)

assert sum(
    len(v["sources"])
    for v in unique_vectors
) == 572

for vector in unique_vectors:

    assert vector["operation"] in ALL_OPS

    assert vector["rounding"] in ROUNDING_MODES

    assert 0 <= vector["x"] <= 0xFFFFFFFF

    assert 0 <= vector["y"] <= 0xFFFFFFFF

    if vector["operation"] in FUSED_OPS:

        assert vector["z"] is not None

        assert 0 <= vector["z"] <= 0xFFFFFFFF

    else:

        assert vector["z"] is None


# ============================================================
# 5. DUPLICATE REMOVAL SUMMARY
# ============================================================

print("\nDUPLICATE REMOVAL SUMMARY")
print("-" * 65)

print(f"Original vectors : {len(all_vectors)}")
print(f"Unique vectors   : {len(unique_vectors)}")
print(f"Removed vectors  : {removed_count}")
print(f"Reduction        : {reduction:.2f}%")


# ============================================================
# 6. INSTRUCTION DISTRIBUTION
# ============================================================

original_ops = Counter(
    v["operation"] for v in all_vectors
)

unique_ops = Counter(
    v["operation"] for v in unique_vectors
)

print("\nINSTRUCTION DISTRIBUTION")
print("-" * 65)

print(
    f"{'Operation':12s}"
    f"{'Original':>12s}"
    f"{'Unique':>12s}"
    f"{'Removed':>12s}"
)

for op in sorted(ALL_OPS):

    print(
        f"{op:12s}"
        f"{original_ops[op]:12d}"
        f"{unique_ops[op]:12d}"
        f"{original_ops[op] - unique_ops[op]:12d}"
    )


# ============================================================
# 7. ROUNDING MODE DISTRIBUTION
# ============================================================

rounding_counts = Counter(
    v["rounding"] for v in unique_vectors
)

print("\nROUNDING MODE DISTRIBUTION")
print("-" * 65)

for mode, count in sorted(rounding_counts.items()):

    print(f"{mode:12s}: {count}")


# ============================================================
# 8. WRITE UNIFIED VECTOR FILE
# ============================================================

def hex32(value):

    if value is None:
        return "-"

    return f"0x{value:08x}"


vectors_path = ROOT / "vectors.txt"

with vectors_path.open("w") as file:

    file.write(
        "ID\tOperation\tX\tY\tZ\t"
        "Rounding\tSources\n"
    )

    for index, vector in enumerate(
        unique_vectors, start=1
    ):

        row = [
            str(index),
            vector["operation"],
            hex32(vector["x"]),
            hex32(vector["y"]),
            hex32(vector["z"]),
            vector["rounding"],
            ",".join(vector["sources"]),
        ]

        file.write("\t".join(row) + "\n")


# ============================================================
# 9. DISPLAY MERGED VECTOR EXAMPLES
# ============================================================

print("\nEXAMPLES OF MERGED VECTORS")
print("-" * 65)

merged_vectors = [
    v for v in unique_vectors
    if len(v["sources"]) > 1
]

for vector in merged_vectors[:10]:

    print(
        f"{vector['operation']} "
        f"{hex32(vector['x'])}, "
        f"{hex32(vector['y'])}, "
        f"{hex32(vector['z'])}, "
        f"{vector['rounding']}"
    )

    print(
        "Sources: "
        + ", ".join(vector["sources"])
    )


# ============================================================
# 10. FINAL SUMMARY
# ============================================================

print("\nUNIFIED OBSERVATION METHOD")
print("-" * 65)

print("Rounding       : Explicit per vector")
print("Flag reset     : Before every operation")
print("Result check   : Every operation")
print("Flag check     : Every operation")

print(
    f"Signature updates: "
    f"{2 * len(unique_vectors)}"
)

print("\n" + "=" * 65)
print("All vector consistency checks passed.")
print("Generated: vectors.txt")
print("PART 1 COMPLETE")
print("=" * 65)

# ============================================================
# PART 2: UNIFIED ASSEMBLY GENERATION
# ============================================================

ASM_PATH = ROOT / "combined_v1.S"

asm_lines = []

# ============================================================
# 1. ASSEMBLY HEADER
# ============================================================

asm_lines.extend([
    "/* Combined FMA self-test - Version 1 */",
    "/* Generated by generate_test.py */",
    "/* Original vectors: 572 */",
    f"/* Unique vectors: {len(unique_vectors)} */",
    f"/* Removed duplicates: {removed_count} */",
    "",
    '#include "sbst.inc"',
    "",
    "SBST_BEGIN",
    "    SBST_SIG_INIT",
    "    SBST_FPU_BEGIN",
    "",
])


# ============================================================
# 2. GENERATE EACH TEST VECTOR
# ============================================================

for index, vector in enumerate(
    unique_vectors, start=1
):

    op = vector["operation"]

    x = vector["x"]
    y = vector["y"]
    z = vector["z"]

    rounding = vector["rounding"]

    sources = ", ".join(vector["sources"])

    # Vector documentation.

    asm_lines.append(
        f"    /* Vector {index}: {op} */"
    )

    asm_lines.append(
        f"    /* Sources: {sources} */"
    )

    asm_lines.append(
        f"    /* X = {hex32(x)} */"
    )

    asm_lines.append(
        f"    /* Y = {hex32(y)} */"
    )

    if z is not None:

        asm_lines.append(
            f"    /* Z = {hex32(z)} */"
        )

    asm_lines.append(
        f"    /* Rounding = {rounding} */"
    )

    # Load X and Y operands.

    asm_lines.append(
        f"    li       a1, {hex32(x)}"
    )

    asm_lines.append(
        f"    li       a2, {hex32(y)}"
    )

    # Load Z only for fused operations.

    if op in FUSED_OPS:

        asm_lines.append(
            f"    li       a3, {hex32(z)}"
        )

    # Transfer operands to FP registers.

    asm_lines.append(
        "    fmv.w.x  fa1, a1"
    )

    asm_lines.append(
        "    fmv.w.x  fa2, a2"
    )

    if op in FUSED_OPS:

        asm_lines.append(
            "    fmv.w.x  fa3, a3"
        )

    # Clear previous exception flags.

    asm_lines.append(
        "    fsflags  zero"
    )

    # Execute the floating-point instruction.

    if op in FUSED_OPS:

        asm_lines.append(
            f"    {op:<9}fa4, fa1, fa2, "
            f"fa3, {rounding}"
        )

    else:

        asm_lines.append(
            f"    {op:<9}fa4, fa1, fa2, "
            f"{rounding}"
        )

    # Observe the arithmetic result.

    asm_lines.extend([
        "    fmv.x.w  a4, fa4",
        "    SBST_SIG a4",
    ])

    # Observe floating-point exception flags.

    asm_lines.extend([
        "    frflags  a4",
        "    SBST_SIG a4",
        "",
    ])


# ============================================================
# 3. ASSEMBLY FOOTER
# ============================================================

asm_lines.extend([
    "    SBST_FPU_END",
    "    ret",
    "",
    "SBST_END",
    "",
])


# ============================================================
# 4. VALIDATE GENERATED ASSEMBLY
# ============================================================

generated_ops = Counter()

signature_updates = 0
flag_resets = 0
flag_reads = 0
operand_loads = 0
operand_transfers = 0

for line in asm_lines:

    parts = line.strip().split()

    if not parts:
        continue

    instruction = parts[0]

    if instruction in ALL_OPS:
        generated_ops[instruction] += 1

    elif instruction == "SBST_SIG":
        signature_updates += 1

    elif instruction == "fsflags":
        flag_resets += 1

    elif instruction == "frflags":
        flag_reads += 1

    elif instruction == "li":
        operand_loads += 1

    elif instruction == "fmv.w.x":
        operand_transfers += 1


binary_count = sum(
    v["operation"] in BINARY_OPS
    for v in unique_vectors
)

fused_count = sum(
    v["operation"] in FUSED_OPS
    for v in unique_vectors
)

expected_loads = (
    2 * binary_count
    + 3 * fused_count
)

assert generated_ops == unique_ops

assert sum(generated_ops.values()) == 509

assert signature_updates == 1018

assert flag_resets == 509

assert flag_reads == 509

assert operand_loads == expected_loads

assert operand_transfers == expected_loads

assert binary_count + fused_count == 509


# ============================================================
# 5. WRITE ASSEMBLY FILE
# ============================================================

ASM_PATH.write_text(
    "\n".join(asm_lines)
)


# ============================================================
# 6. DISPLAY FINAL SUMMARY
# ============================================================

print("\n" + "=" * 65)
print("ASSEMBLY GENERATION SUMMARY")
print("=" * 65)

print(f"Binary operations    : {binary_count}")
print(f"Fused operations     : {fused_count}")

print(
    f"Total FP operations  : "
    f"{sum(generated_ops.values())}"
)

print(f"Operand loads        : {operand_loads}")
print(f"Operand transfers    : {operand_transfers}")
print(f"Flag resets          : {flag_resets}")
print(f"Flag reads           : {flag_reads}")
print(f"Signature updates    : {signature_updates}")

print("\nGENERATED INSTRUCTIONS")
print("-" * 65)

for op, count in sorted(generated_ops.items()):

    print(f"{op:12s}: {count}")

print("\n" + "=" * 65)
print("All assembly consistency checks passed.")
print("Generated: combined_v1.S")
print("PART 2 COMPLETE")
print("=" * 65)
