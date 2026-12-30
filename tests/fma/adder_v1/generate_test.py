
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

PM_WIDTH = 2 * NF + 2
AM_WIDTH = 3 * NF + 6

PM_MASK = (1 << PM_WIDTH) - 1
AM_MASK = (1 << AM_WIDTH) - 1

EXP_WIDTH = NE + 2
EXP_MASK = (1 << EXP_WIDTH) - 1

KILL_Z_LIMIT = 3 * NF + 5

INSTRUCTIONS = {
    "fmadd.s":  0b000,
    "fmsub.s":  0b001,
    "fnmsub.s": 0b010,
    "fnmadd.s": 0b011
}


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
# 3. Complete behavioral model
# ==================================================

def adder_model(x, y, z, instruction):

    xs, xe, xm, xzero = unpack(x)

    ys, ye, ym, yzero = unpack(y)

    zs, ze, zm, zzero = unpack(z)

    opctrl = INSTRUCTIONS[instruction]


    # ----------------------------------------------
    # Multiplier model
    # ----------------------------------------------

    pm = (xm * ym) & PM_MASK


    # ----------------------------------------------
    # Exponent model
    # ----------------------------------------------

    pe = (xe + ye - BIAS) & EXP_MASK


    # ----------------------------------------------
    # Sign model
    # ----------------------------------------------

    ps = xs ^ ys ^ ((opctrl >> 1) & 1)

    a_sign = zs ^ (opctrl & 1)

    inv_a = ps ^ a_sign


    # ----------------------------------------------
    # Alignment model
    # ----------------------------------------------

    raw_count = (
        xe + ye - BIAS + NF + 3 - ze
    ) & EXP_MASK

    if raw_count & (1 << (EXP_WIDTH - 1)):

        acnt = raw_count - (1 << EXP_WIDTH)

    else:

        acnt = raw_count

    kill_prod = int(
        (acnt < 0 and not zzero)
        or xzero
        or yzero
    )

    kill_z = int(acnt > KILL_Z_LIMIT)

    if kill_prod:

        shifted = zm << (2 * NF + 2)

        a_sticky = int(
            not (xzero or yzero)
        )

    elif kill_z:

        shifted = 0

        a_sticky = int(not zzero)

    else:

        shifted = (
            zm << (AM_WIDTH - 1)
        ) >> raw_count

        a_sticky = int(
            (shifted & ((1 << NF) - 1)) != 0
        )

    am = (shifted >> NF) & AM_MASK


    # ----------------------------------------------
    # Addend inversion
    # ----------------------------------------------

    am_inv = (
        (~am & AM_MASK)
        if inv_a
        else am
    )


    # ----------------------------------------------
    # Product suppression
    # ----------------------------------------------

    pm_killed = 0 if kill_prod else pm


    # ----------------------------------------------
    # Carry correction logic
    # ----------------------------------------------

    correction1 = (
        (1 - a_sticky) | kill_prod
    ) & inv_a

    correction2 = (
        (1 - a_sticky) | (1 - kill_prod)
    )


    # ----------------------------------------------
    # Main addition
    # ----------------------------------------------

    full_sum = (
        (pm_killed << 2)
        + ((inv_a << AM_WIDTH) | am_inv)
        + correction1
    )

    neg_sum = (full_sum >> AM_WIDTH) & 1

    pre_sum = full_sum & AM_MASK


    # ----------------------------------------------
    # Alternative sum
    # ----------------------------------------------

    neg_pre_sum = (
        am
        + (((~pm_killed) << 2) & AM_MASK)
        + (correction2 << 2)
    ) & AM_MASK


    # ----------------------------------------------
    # Output selection
    # ----------------------------------------------

    sm = (
        neg_pre_sum
        if neg_sum
        else pre_sum
    )

    ss = neg_sum ^ ps

    se = ze if kill_prod else pe


    return {
        "Pm": pm,
        "Pe": pe,
        "Ze": ze,
        "Ps": ps,
        "InvA": inv_a,
        "ACnt": acnt,
        "Am": am,
        "ASticky": a_sticky,
        "KillProd": kill_prod,
        "KillZ": kill_z,
        "AmInv": am_inv,
        "PmKilled": pm_killed,
        "Correction1": correction1,
        "Correction2": correction2,
        "PreSum": pre_sum,
        "NegPreSum": neg_pre_sum,
        "NegSum": neg_sum,
        "Sm": sm,
        "Ss": ss,
        "Se": se
    }


# ==================================================
# 4. Vector collection
# ==================================================

vectors = {}


def add_vector(group, x, y, z, instruction):

    key = (x, y, z, instruction)

    if key in vectors:

        vectors[key]["Groups"].add(group)

        return

    vector = {
        "Groups": {group},
        "X": x,
        "Y": y,
        "Z": z,
        "Operation": instruction
    }

    vector.update(
        adder_model(x, y, z, instruction)
    )

    vectors[key] = vector


def add_float_vector(
    group, x, y, z, instruction
):

    add_vector(
        group,
        float_to_bits(x),
        float_to_bits(y),
        float_to_bits(z),
        instruction
    )


# ==================================================
# 5. Group A: addend inversion
# ==================================================

patterns = [
    0x000000,
    0x7fffff,
    0x555555,
    0x2aaaaa,
    0x000001,
    0x400000
]

for fraction in patterns:

    z = make_float(127, fraction)

    for instruction in [
        "fmadd.s",
        "fmsub.s"
    ]:

        add_vector(
            "A_inversion",
            ONE,
            ONE,
            z,
            instruction
        )


# ==================================================
# 6. Group B: product suppression
# ==================================================

suppression_cases = [
    (2.0, 3.0, 4.0),
    (2.0, 3.0, 2**30),
    (0.0, 3.0, 4.0),
    (2.0, 0.0, 4.0)
]

for x, y, z in suppression_cases:

    for instruction in [
        "fmadd.s",
        "fmsub.s"
    ]:

        add_float_vector(
            "B_suppression",
            x, y, z,
            instruction
        )


# ==================================================
# 7. Group C: carry correction
# ==================================================

correction_cases = [
    (1.0, 1.0, 1.0),
    (0.0, 1.0, 1.0),
    (1.0, 1.0, 2**-49),
    (1.0, 1.0, 2**30)
]

for x, y, z in correction_cases:

    for instruction in [
        "fmadd.s",
        "fmsub.s"
    ]:

        add_float_vector(
            "C_correction",
            x, y, z,
            instruction
        )


# ==================================================
# 8. Group D: carry and borrow propagation
# ==================================================

carry_lengths = [
    1, 2, 4, 8,
    12, 16, 20, 23
]

ulp = 2**-23

for k in carry_lengths:

    # Carry propagation candidate

    x = 1.0 + (2**k - 1) * ulp

    add_float_vector(
        "D_carry_borrow",
        x,
        1.0,
        ulp,
        "fmadd.s"
    )

    # Borrow propagation candidate

    x = 1.0 + 2**k * ulp

    add_float_vector(
        "D_carry_borrow",
        x,
        1.0,
        ulp,
        "fmsub.s"
    )


# ==================================================
# 9. Group E: sum selection
# ==================================================

for z in [4.0, 8.0]:

    for instruction in INSTRUCTIONS:

        add_float_vector(
            "E_sum_selection",
            2.0,
            3.0,
            z,
            instruction
        )


# ==================================================
# 10. Group F: exact and near cancellation
# ==================================================

cancellation_products = [
    (1.0, 1.0),
    (2.0, 3.0),
    (1.5, 1.5)
]

for x, y in cancellation_products:

    product_bits = float_to_bits(x * y)

    for offset in [-2, -1, 0, 1, 2]:

        z = product_bits + offset

        for instruction in [
            "fmsub.s",
            "fnmsub.s"
        ]:

            add_vector(
                "F_cancellation",
                float_to_bits(x),
                float_to_bits(y),
                z,
                instruction
            )


# ==================================================
# 11. Group G: result sign
# ==================================================

for z in [4.0, 8.0]:

    for instruction in [
        "fmsub.s",
        "fnmsub.s"
    ]:

        add_float_vector(
            "G_result_sign",
            2.0,
            3.0,
            z,
            instruction
        )


# ==================================================
# 12. Group H: exponent selection
# ==================================================

alignment_counts = [
    -16, -2, -1,
    0, 1, 16,
    74, 75
]

for count in alignment_counts:

    ze = 153 - count

    z = make_float(ze)

    assert adder_model(
        ONE, ONE, z, "fmadd.s"
    )["ACnt"] == count

    add_vector(
        "H_exponent",
        ONE,
        ONE,
        z,
        "fmadd.s"
    )


# ==================================================
# 13. Behavioral model verification
# ==================================================

def model_float(x, y, z, instruction):

    return adder_model(
        float_to_bits(x),
        float_to_bits(y),
        float_to_bits(z),
        instruction
    )


# Verify addition and subtraction selection

assert model_float(
    2.0, 3.0, 4.0, "fmadd.s"
)["NegSum"] == 0

assert model_float(
    2.0, 3.0, 4.0, "fmsub.s"
)["NegSum"] == 0

assert model_float(
    2.0, 3.0, 8.0, "fmsub.s"
)["NegSum"] == 1


# Verify exact cancellation

assert model_float(
    1.0, 1.0, 1.0, "fmsub.s"
)["Sm"] == 0

assert model_float(
    2.0, 3.0, 6.0, "fmsub.s"
)["Sm"] == 0

assert model_float(
    1.5, 1.5, 2.25, "fmsub.s"
)["Sm"] == 0


# Verify product suppression

assert model_float(
    2.0, 3.0, 2**30, "fmadd.s"
)["PmKilled"] == 0

assert model_float(
    2.0, 3.0, 4.0, "fmadd.s"
)["PmKilled"] != 0


# Verify carry correction

assert model_float(
    1.0, 1.0, 1.0, "fmsub.s"
)["Correction1"] == 1

assert model_float(
    1.0, 1.0, 2**-49, "fmsub.s"
)["Correction1"] == 0

assert model_float(
    1.0, 1.0, 2**30, "fmsub.s"
)["Correction2"] == 0


# Verify both values of control signals

for signal in [
    "InvA",
    "KillProd",
    "ASticky",
    "Correction1",
    "Correction2",
    "NegSum",
    "Ss"
]:

    observed = {
        vector[signal]
        for vector in vectors.values()
    }

    assert observed == {0, 1}, signal


# Verify all eight correction input combinations

control_combinations = {
    (
        vector["ASticky"],
        vector["KillProd"],
        vector["InvA"]
    )
    for vector in vectors.values()
}

assert control_combinations == set(
    product([0, 1], repeat=3)
)


# Verify all four result sign combinations

sign_combinations = {
    (
        vector["NegSum"],
        vector["Ps"]
    )
    for vector in vectors.values()
}

assert sign_combinations == set(
    product([0, 1], repeat=2)
)


# Verify zero and nonzero sum magnitudes

assert any(
    vector["Sm"] == 0
    for vector in vectors.values()
)

assert any(
    vector["Sm"] != 0
    for vector in vectors.values()
)


# Verify exponent selection

for vector in vectors.values():

    expected = (
        vector["Ze"]
        if vector["KillProd"]
        else vector["Pe"]
    )

    assert vector["Se"] == expected


# ==================================================
# 14. Generate vectors.txt
# ==================================================

fields = [
    "ID",
    "Groups",
    "X",
    "Y",
    "Z",
    "Operation",
    "Pm",
    "Pe",
    "Ze",
    "Ps",
    "InvA",
    "ACnt",
    "Am",
    "ASticky",
    "KillProd",
    "KillZ",
    "AmInv",
    "PmKilled",
    "Correction1",
    "Correction2",
    "PreSum",
    "NegPreSum",
    "NegSum",
    "Sm",
    "Ss",
    "Se"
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

        for signal in ["Pm", "PmKilled"]:

            row[signal] = (
                f"0x{vector[signal]:012x}"
            )

        for signal in [
            "Am",
            "AmInv",
            "PreSum",
            "NegPreSum",
            "Sm"
        ]:

            row[signal] = (
                f"0x{vector[signal]:019x}"
            )

        writer.writerow(row)


# ==================================================
# 15. Print results
# ==================================================

groups = Counter()
instructions = Counter()

for vector in vectors.values():

    groups.update(vector["Groups"])

    instructions[vector["Operation"]] += 1


print("FMA ADDER TEST GENERATION")
print("=" * 40)

print("\nTest groups:")

for group, count in sorted(groups.items()):

    print(f"{group:22s}: {count} vectors")


print(
    f"\nTotal candidate vectors: {sum(groups.values())}"
)

print(
    f"Total unique vectors: {len(vectors)}"
)


print("\nInstruction distribution:")

for instruction, count in sorted(
    instructions.items()
):

    print(f"{instruction:12s}: {count} vectors")


print("\nCarry correction input combinations:")

for combination in sorted(
    control_combinations
):

    print(combination)

print(
    f"Total: {len(control_combinations)}/8"
)


print("\nResult sign combinations:")

for combination in sorted(
    sign_combinations
):

    print(combination)

print(
    f"Total: {len(sign_combinations)}/4"
)


print("\nControl signal distributions:")

for signal in [
    "InvA",
    "KillProd",
    "ASticky",
    "Correction1",
    "Correction2",
    "NegSum",
    "Ss"
]:

    distribution = Counter(
        vector[signal]
        for vector in vectors.values()
    )

    print(
        f"{signal:14s}: "
        f"0 = {distribution[0]:3d}, "
        f"1 = {distribution[1]:3d}"
    )


zero_sums = sum(
    vector["Sm"] == 0
    for vector in vectors.values()
)

print(f"\nZero sum magnitudes: {zero_sums}")

print(
    f"Nonzero sum magnitudes: "
    f"{len(vectors) - zero_sums}"
)

print("\nGenerated: vectors.txt")

print("All verification checks passed.")



# ==================================================
# 16. Assembly generation
# ==================================================

assembly = [
    "/* FMA adder self-test - Version 1 */",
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

    inv_a = vector["InvA"]
    kill_prod = vector["KillProd"]
    a_sticky = vector["ASticky"]

    correction1 = vector["Correction1"]
    correction2 = vector["Correction2"]

    neg_sum = vector["NegSum"]
    sm = vector["Sm"]
    ss = vector["Ss"]
    se = vector["Se"]

    groups_text = ", ".join(
        sorted(vector["Groups"])
    )

    assembly.extend([

        f"    /* Vector {index}: {groups_text} */",

        f"    /* InvA = {inv_a} */",
        f"    /* KillProd = {kill_prod} */",
        f"    /* ASticky = {a_sticky} */",

        f"    /* Correction1 = {correction1} */",
        f"    /* Correction2 = {correction2} */",

        f"    /* NegSum = {neg_sum} */",
        f"    /* Sm = 0x{sm:019x} */",
        f"    /* Ss = {ss} */",
        f"    /* Se = {se} */",

        f"    li       a1, 0x{x:08x}",
        f"    li       a2, 0x{y:08x}",
        f"    li       a3, 0x{z:08x}",

        "    fmv.w.x  fa1, a1",
        "    fmv.w.x  fa2, a2",
        "    fmv.w.x  fa3, a3",

        "    fsflags  zero",

        f"    {operation}  fa4, fa1, fa2, fa3, rne",

        "    fmv.x.w  a4, fa4",
        "    SBST_SIG a4",

        "    frflags  a4",
        "    SBST_SIG a4",

        ""
    ])


# ==================================================
# 17. End of test routine
# ==================================================

assembly.extend([
    "    SBST_FPU_END",
    "    ret",
    "SBST_END",
    ""
])


# ==================================================
# 18. Write assembly file
# ==================================================

assembly_path = OUTPUT_DIR / "adder_v1.S"

assembly_path.write_text(
    "\n".join(assembly)
)


# ==================================================
# 19. Verify assembly generation
# ==================================================

instruction_counts = Counter(
    vector["Operation"]
    for vector in vectors.values()
)

total_instructions = sum(
    instruction_counts.values()
)

generated_instructions = sum(
    line.strip().split()[0] in INSTRUCTIONS
    for line in assembly
    if line.strip()
)

signature_updates = sum(
    line.strip() == "SBST_SIG a4"
    for line in assembly
)

flag_reads = sum(
    line.strip() == "frflags  a4"
    for line in assembly
)

flag_clears = sum(
    line.strip() == "fsflags  zero"
    for line in assembly
)


assert total_instructions == len(vectors)

assert generated_instructions == len(vectors)

assert signature_updates == 2 * len(vectors)

assert flag_reads == len(vectors)

assert flag_clears == len(vectors)


# ==================================================
# 20. Print assembly summary
# ==================================================

print("\nFMA ADDER ASSEMBLY GENERATION")
print("=" * 40)

for operation, count in sorted(
    instruction_counts.items()
):

    print(f"{operation:12s}: {count} instructions")

print(f"\nTotal FMA instructions: {total_instructions}")

print(f"Signature updates: {signature_updates}")

print(f"Exception flag reads: {flag_reads}")

print(f"Exception flag clears: {flag_clears}")

print("\nGenerated: adder_v1.S")

print("All assembly verification checks passed.")
