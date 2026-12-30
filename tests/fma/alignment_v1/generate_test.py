
import struct
import csv
from itertools import product
from collections import Counter
from pathlib import Path


# ==================================================
# 1. Configuration
# ==================================================

OUTPUT_DIR = Path(__file__).resolve().parent

NE = 8
NF = 23
BIAS = 127
FMALEN = 75

ACNT_WIDTH = NE + 2
ACNT_MASK = (1 << ACNT_WIDTH) - 1

SHIFT_WIDTH = FMALEN + NF
KILL_Z_LIMIT = 3 * NF + 5


# ==================================================
# 2. Helper functions
# ==================================================

def float_to_bits(value):

    return struct.unpack(
        ">I", struct.pack(">f", value)
    )[0]


def make_float(exp, fraction=0, sign=0):

    assert 1 <= exp <= 254
    assert 0 <= fraction < (1 << NF)

    return (
        (sign << 31)
        | (exp << NF)
        | fraction
    )


def unpack(bits):

    sign = (bits >> 31) & 1
    exp = (bits >> NF) & 0xff

    fraction = bits & ((1 << NF) - 1)

    zero = exp == 0 and fraction == 0

    assert zero or 1 <= exp <= 254

    mantissa = (
        0 if zero
        else (1 << NF) | fraction
    )

    return sign, exp, mantissa, zero


ZERO = float_to_bits(0.0)
ONE = float_to_bits(1.0)


# ==================================================
# 3. Alignment behavioral model
# ==================================================

def alignment_model(x, y, z):

    _, xe, _, xzero = unpack(x)
    _, ye, _, yzero = unpack(y)
    _, ze, zm, zzero = unpack(z)

    raw_count = (
        xe + ye - BIAS + NF + 3 - ze
    ) & ACNT_MASK

    if raw_count & (1 << (ACNT_WIDTH - 1)):

        acnt = raw_count - (1 << ACNT_WIDTH)

    else:

        acnt = raw_count

    kill_prod = int(
        (acnt < 0 and not zzero)
        or xzero
        or yzero
    )

    kill_z = int(acnt > KILL_Z_LIMIT)

    zm_preshifted = zm << (FMALEN - 1)

    if kill_prod:

        shifted = zm << (2 * NF + 2)

        sticky = int(
            not (xzero or yzero)
        )

        branch = "KillProd"

    elif kill_z:

        shifted = 0

        sticky = int(not zzero)

        branch = "KillZ"

    else:

        shifted = zm_preshifted >> raw_count

        sticky = int(
            (shifted & ((1 << NF) - 1)) != 0
        )

        branch = "Normal"

    shifted &= (1 << SHIFT_WIDTH) - 1

    am = shifted >> NF

    return {
        "ACnt": acnt,
        "KillProd": kill_prod,
        "KillZ": kill_z,
        "Am": am,
        "ASticky": sticky,
        "Branch": branch
    }


# ==================================================
# 4. Vector collection
# ==================================================

vectors = {}


def add_vector(
    group,
    x,
    y,
    z,
    operation="fmadd.s",
    rounding="rne"
):

    key = (x, y, z, operation, rounding)

    if key in vectors:

        vectors[key]["Groups"].add(group)

        return

    vector = {
        "Groups": {group},
        "X": x,
        "Y": y,
        "Z": z,
        "Operation": operation,
        "Rounding": rounding
    }

    vector.update(
        alignment_model(x, y, z)
    )

    vectors[key] = vector


def add_count(
    group,
    count,
    fraction=0,
    operation="fmadd.s",
    rounding="rne"
):

    ze = 153 - count

    z = make_float(ze, fraction)

    assert alignment_model(
        ONE, ONE, z
    )["ACnt"] == count

    add_vector(
        group,
        ONE,
        ONE,
        z,
        operation,
        rounding
    )


# ==================================================
# 5. Group A: alignment boundaries
# ==================================================

boundary_counts = [
    -2, -1, 0, 1, 2,
    72, 73, 74, 75, 76
]

for count in boundary_counts:

    add_count(
        "A_boundary",
        count
    )


# ==================================================
# 6. Group B: shifter control
# ==================================================

shifter_counts = [
    0, 1, 2, 3, 4, 5,
    7, 8, 9,
    15, 16, 17,
    31, 32, 33,
    63, 64, 65
]

for count in shifter_counts:

    add_count(
        "B_shifter",
        count
    )


# ==================================================
# 7. Group C: significand patterns
# ==================================================

patterns = [
    0x000000,
    0x7fffff,
    0x555555,
    0x2aaaaa,
    0x000001,
    0x400000
]

for count in [0, 8, 16, 32, 52, 74]:

    for fraction in patterns:

        add_count(
            "C_patterns",
            count,
            fraction
        )


# ==================================================
# 8. Group D: sticky-bit generation
# ==================================================

for count in [51, 52, 53, 73, 74, 75]:

    for fraction in [0, 1]:

        add_count(
            "D_sticky",
            count,
            fraction
        )


# ==================================================
# 9. Group E: zero operands
# ==================================================

for x, y, z in product(
    [ZERO, ONE],
    repeat=3
):

    add_vector(
        "E_zero",
        x, y, z
    )


# ==================================================
# 10. Group F: rounding and propagation
# ==================================================

for count in [52, 74]:

    for rounding in ["rne", "rup"]:

        add_count(
            "F_rounding",
            count,
            operation="fmadd.s",
            rounding=rounding
        )

    for rounding in ["rne", "rdn"]:

        add_count(
            "F_rounding",
            count,
            operation="fnmadd.s",
            rounding=rounding
        )


# ==================================================
# 11. Group G: rounding ties
# ==================================================

tie_x = make_float(127, 3)
tie_y = float_to_bits(1.5)

for count in [52, 74]:

    z = make_float(153 - count)

    for operation in ["fmadd.s", "fmsub.s"]:

        for rounding in ["rne", "rmm"]:

            add_vector(
                "G_tie",
                tie_x,
                tie_y,
                z,
                operation,
                rounding
            )


# ==================================================
# 12. Verification
# ==================================================

def model_at(count, fraction=0):

    return alignment_model(
        ONE,
        ONE,
        make_float(153 - count, fraction)
    )


# Verify branch boundaries

assert model_at(-1)["Branch"] == "KillProd"

assert model_at(0)["Branch"] == "Normal"

assert model_at(74)["Branch"] == "Normal"

assert model_at(75)["Branch"] == "KillZ"


# Verify sticky-bit generation

assert model_at(51, 1)["ASticky"] == 0

assert model_at(52, 0)["ASticky"] == 0

assert model_at(52, 1)["ASticky"] == 1

assert model_at(74, 0)["ASticky"] == 0

assert model_at(75, 0)["ASticky"] == 1


# Verify zero operand behavior

assert alignment_model(
    ZERO, ONE, ONE
)["KillProd"] == 1

assert alignment_model(
    ZERO, ONE, ONE
)["ASticky"] == 0


# Verify total number of unique vectors

assert len(vectors) == 84


# ==================================================
# 13. Generate vectors.txt
# ==================================================

fields = [
    "ID",
    "Groups",
    "X",
    "Y",
    "Z",
    "Operation",
    "Rounding",
    "ACnt",
    "KillProd",
    "KillZ",
    "Am",
    "ASticky",
    "Branch"
]

with open(
    OUTPUT_DIR / "vectors.txt",
    "w"
) as f:

    writer = csv.DictWriter(
        f,
        fieldnames=fields,
        delimiter="\t"
    )

    writer.writeheader()

    for index, vector in enumerate(
        vectors.values(), 1
    ):

        row = dict(vector)

        row["ID"] = index

        row["Groups"] = ",".join(
            sorted(vector["Groups"])
        )

        for operand in ["X", "Y", "Z"]:

            row[operand] = (
                f"0x{vector[operand]:08x}"
            )

        row["Am"] = f"0x{vector['Am']:019x}"

        writer.writerow(row)


# ==================================================
# 14. Print results
# ==================================================

groups = Counter()
branches = Counter()
sticky_values = Counter()

for vector in vectors.values():

    groups.update(vector["Groups"])

    branches[vector["Branch"]] += 1

    sticky_values[vector["ASticky"]] += 1


print("FMA ALIGNMENT TEST GENERATION")
print("=" * 40)

print("\nTest groups:")

for group, count in sorted(groups.items()):

    print(f"{group:20s}: {count} vectors")


print(f"\nTotal unique vectors: {len(vectors)}")


print("\nModeled RTL branches:")

for branch, count in sorted(branches.items()):

    print(f"{branch:20s}: {count}")


print("\nSticky-bit combinations:")

for value, count in sorted(sticky_values.items()):

    print(f"ASticky = {value}: {count}")


print("\nGenerated: vectors.txt")

print("All verification checks passed.")



# ==================================================
# 15. Assembly generation
# ==================================================

assembly = [
    "/* FMA alignment self-test - Version 1 */",
    "/* Generated by generate_test.py */",
    "",
    '#include "sbst.inc"',
    "",
    "SBST_BEGIN",
    "    SBST_SIG_INIT",
    "    SBST_FPU_BEGIN",
    ""
]


for index, vector in enumerate(
    vectors.values(), 1
):

    x = vector["X"]
    y = vector["Y"]
    z = vector["Z"]

    operation = vector["Operation"]
    rounding = vector["Rounding"]

    acnt = vector["ACnt"]
    kill_prod = vector["KillProd"]
    kill_z = vector["KillZ"]
    sticky = vector["ASticky"]

    groups_text = ", ".join(
        sorted(vector["Groups"])
    )

    assembly.extend([

        f"    /* Vector {index}: {groups_text} */",

        f"    /* ACnt = {acnt} */",
        f"    /* KillProd = {kill_prod} */",
        f"    /* KillZ = {kill_z} */",
        f"    /* ASticky = {sticky} */",

        f"    li       a1, 0x{x:08x}",
        f"    li       a2, 0x{y:08x}",
        f"    li       a3, 0x{z:08x}",

        "    fmv.w.x  fa1, a1",
        "    fmv.w.x  fa2, a2",
        "    fmv.w.x  fa3, a3",

        "    fsflags  zero",

        f"    {operation}  fa4, fa1, fa2, fa3, {rounding}",

        "    fmv.x.w  a4, fa4",
        "    SBST_SIG a4",

        "    frflags  a4",
        "    SBST_SIG a4",

        ""
    ])


# ==================================================
# 16. End of test routine
# ==================================================

assembly.extend([
    "    SBST_FPU_END",
    "    ret",
    "SBST_END",
    ""
])


# ==================================================
# 17. Write assembly file
# ==================================================

assembly_path = OUTPUT_DIR / "alignment_v1.S"

assembly_path.write_text(
    "\n".join(assembly)
)


# ==================================================
# 18. Verify assembly generation
# ==================================================

instruction_counts = Counter(
    vector["Operation"]
    for vector in vectors.values()
)

total_instructions = sum(
    instruction_counts.values()
)

signature_updates = sum(
    line.strip() == "SBST_SIG a4"
    for line in assembly
)

flag_reads = sum(
    line.strip() == "frflags  a4"
    for line in assembly
)

assert total_instructions == 84

assert signature_updates == 168

assert flag_reads == 84


# ==================================================
# 19. Print assembly summary
# ==================================================

print("\nFMA ALIGNMENT ASSEMBLY GENERATION")
print("=" * 40)

for operation, count in sorted(
    instruction_counts.items()
):

    print(f"{operation:12s}: {count} instructions")

print(f"\nTotal FMA instructions: {total_instructions}")

print(f"Signature updates: {signature_updates}")

print(f"Exception flag reads: {flag_reads}")

print("\nGenerated: alignment_v1.S")

print("All assembly verification checks passed.")

