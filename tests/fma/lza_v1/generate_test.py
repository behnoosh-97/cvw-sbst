
import struct
import csv
from collections import Counter
from pathlib import Path


# ==================================================
# 1. Configuration
# ==================================================

OUTPUT_DIR = Path(__file__).resolve().parent

NE = 8
NF = 23
BIAS = 127

WIDTH = 3 * NF + 6
F_WIDTH = WIDTH + 1

MASK = (1 << WIDTH) - 1
FRAC_MASK = (1 << NF) - 1

PM_WIDTH = 2 * NF + 2
PM_MASK = (1 << PM_WIDTH) - 1

ACNT_WIDTH = NE + 2
ACNT_MASK = (1 << ACNT_WIDTH) - 1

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
    assert 0 <= fraction <= FRAC_MASK

    return (
        (sign << 31)
        | (exp << NF)
        | fraction
    )


def unpack(bits):

    sign = (bits >> 31) & 1
    exp = (bits >> NF) & 0xff

    fraction = bits & FRAC_MASK

    zero = exp == 0 and fraction == 0

    assert zero or 1 <= exp <= 254

    mantissa = (
        0 if zero
        else (1 << NF) | fraction
    )

    return sign, exp, mantissa, zero


def leading_zero_count(num, width):

    assert 0 <= num < (1 << width)

    return width - num.bit_length()


ZERO = float_to_bits(0.0)
ONE = float_to_bits(1.0)


# ==================================================
# 3. Upstream behavioral model
# ==================================================

def upstream_model(x, y, z, instruction):

    xs, xe, xm, xzero = unpack(x)

    ys, ye, ym, yzero = unpack(y)

    zs, ze, zm, zzero = unpack(z)

    opctrl = INSTRUCTIONS[instruction]


    # ----------------------------------------------
    # Multiplier model
    # ----------------------------------------------

    pm = (xm * ym) & PM_MASK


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
            zm << (WIDTH - 1)
        ) >> raw_count

        a_sticky = int(
            (shifted & FRAC_MASK) != 0
        )

    am = (shifted >> NF) & MASK


    # ----------------------------------------------
    # Adder operand preparation
    # ----------------------------------------------

    am_inv = (
        (~am & MASK)
        if inv_a
        else am
    )

    pm_killed = 0 if kill_prod else pm

    correction1 = (
        (1 - a_sticky) | kill_prod
    ) & inv_a


    return {
        "Pm": pm,
        "Ps": ps,
        "InvA": inv_a,
        "ACnt": acnt,
        "Am": am,
        "ASticky": a_sticky,
        "KillProd": kill_prod,
        "KillZ": kill_z,
        "AmInv": am_inv,
        "PmKilled": pm_killed,
        "Correction1": correction1
    }


# ==================================================
# 4. LZA behavioral model
# ==================================================

def lza_model(a, pm, cin, sub):

    # ----------------------------------------------
    # Product extension
    # ----------------------------------------------

    b = (pm << 2) & MASK


    # ----------------------------------------------
    # Propagate, generate and kill
    # ----------------------------------------------

    p = a ^ b

    g = a & b

    k = (~a & ~b) & MASK


    # ----------------------------------------------
    # Shifted signals
    # ----------------------------------------------

    pp1 = (
        (sub << (WIDTH - 1))
        | (p >> 1)
    )

    gm1 = (
        (g << 1) | cin
    ) & MASK

    km1 = (
        (k << 1) | (1 - cin)
    ) & MASK


    # ----------------------------------------------
    # Leading pattern logic
    # ----------------------------------------------

    t1 = (
        (g & ~km1)
        | (k & ~gm1)
    ) & MASK

    t2 = (
        (k & ~km1)
        | (g & ~gm1)
    ) & MASK

    f_low = (
        (pp1 & t1)
        | (~pp1 & t2)
    ) & MASK

    f_high = (
        (1 - sub)
        & ((p >> (WIDTH - 1)) & 1)
    )

    f = (f_high << WIDTH) | f_low


    # ----------------------------------------------
    # Leading zero counter
    # ----------------------------------------------

    scnt = leading_zero_count(
        f, F_WIDTH
    )


    return {
        "A": a,
        "B": b,
        "Cin": cin,
        "sub": sub,
        "P": p,
        "G": g,
        "K": k,
        "Pp1": pp1,
        "Gm1": gm1,
        "Km1": km1,
        "T1": t1,
        "T2": t2,
        "FHigh": f_high,
        "F": f,
        "SCnt": scnt
    }


# ==================================================
# 5. Complete FMA-to-LZA model
# ==================================================

def complete_model(x, y, z, instruction):

    upstream = upstream_model(
        x, y, z, instruction
    )

    lza = lza_model(

        a=upstream["AmInv"],

        pm=upstream["PmKilled"],

        cin=upstream["Correction1"],

        sub=upstream["InvA"]
    )

    result = dict(upstream)

    result.update(lza)

    return result


# ==================================================
# 6. Vector collection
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
        complete_model(x, y, z, instruction)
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
# 7. Group A: propagate patterns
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

    x = make_float(127, fraction)

    z = make_float(
        127,
        fraction ^ FRAC_MASK
    )

    for instruction in [
        "fmadd.s",
        "fmsub.s"
    ]:

        add_vector(
            "A_propagate",
            x,
            ONE,
            z,
            instruction
        )


# ==================================================
# 8. Group B: generate patterns
# ==================================================

for fraction in patterns:

    x = make_float(127, fraction)

    z = make_float(127, fraction)

    for instruction in [
        "fmadd.s",
        "fmsub.s"
    ]:

        add_vector(
            "B_generate",
            x,
            ONE,
            z,
            instruction
        )


# ==================================================
# 9. Group C: kill patterns
# ==================================================

kill_cases = [
    (0.0, 1.0, 0.0),
    (0.0, 1.0, 1.0),
    (1.0, 0.0, 1.0),
    (1.0, 1.0, 0.0),
    (1.0, 1.0, 1.0),
    (1.0, 1.0, 2**-49)
]

for x, y, z in kill_cases:

    for instruction in [
        "fmadd.s",
        "fmsub.s"
    ]:

        add_float_vector(
            "C_kill",
            x, y, z,
            instruction
        )


# ==================================================
# 10. Group D: P/G/K transitions
# ==================================================

transition_patterns = [
    (0x555555, 0x2aaaaa),
    (0x2aaaaa, 0x555555),
    (0x00ffff, 0x7f0000),
    (0x7f0000, 0x00ffff),
    (0x000fff, 0x7ff000),
    (0x7ff000, 0x000fff),
    (0x333333, 0x666666),
    (0x666666, 0x333333)
]

for x_fraction, z_fraction in transition_patterns:

    x = make_float(127, x_fraction)

    z = make_float(127, z_fraction)

    for instruction in [
        "fmadd.s",
        "fmsub.s"
    ]:

        add_vector(
            "D_transitions",
            x,
            ONE,
            z,
            instruction
        )


# ==================================================
# 11. Group E: carry and subtraction controls
# ==================================================

control_cases = [
    (1.0, 1.0, 1.0, "fmadd.s"),
    (1.0, 1.0, 1.0, "fmsub.s"),
    (1.0, 1.0, 2**-49, "fmsub.s"),
    (1.0, 1.0, 2**30, "fmsub.s"),
    (0.0, 1.0, 1.0, "fmsub.s"),
    (1.0, 1.0, 2**-49, "fmadd.s")
]

for x, y, z, instruction in control_cases:

    add_float_vector(
        "E_controls",
        x, y, z,
        instruction
    )


# ==================================================
# 12. Group F: exact cancellation
# ==================================================

cancellation_products = [
    (1.0, 1.0),
    (2.0, 3.0),
    (1.5, 1.5),
    (0.5, 0.5),
    (4.0, 4.0)
]

for x, y in cancellation_products:

    z = x * y

    for instruction in [
        "fmsub.s",
        "fnmsub.s"
    ]:

        add_float_vector(
            "F_exact_cancellation",
            x, y, z,
            instruction
        )


# ==================================================
# 13. Group G: cancellation depths
# ==================================================

for depth in range(1, 24):

    difference = 2**(-depth)


    # Positive difference

    z = 1.0 - difference

    add_float_vector(
        "G_cancellation_depth",
        1.0,
        1.0,
        z,
        "fmsub.s"
    )


    # Negative difference

    z = 1.0 + difference

    add_float_vector(
        "G_cancellation_depth",
        1.0,
        1.0,
        z,
        "fmsub.s"
    )


# Additional representable positive difference

add_float_vector(
    "G_cancellation_depth",
    1.0,
    1.0,
    1.0 - 2**-24,
    "fmsub.s"
)


# ==================================================
# 14. Group H: shift count boundaries
# ==================================================

alignment_counts = [
    -2, -1, 0, 1, 2,
    7, 8,
    15, 16,
    31, 32,
    63, 64,
    74, 75
]

for count in alignment_counts:

    ze = 153 - count

    z = make_float(ze)

    for instruction in [
        "fmadd.s",
        "fmsub.s"
    ]:

        assert complete_model(
            ONE,
            ONE,
            z,
            instruction
        )["ACnt"] == count

        add_vector(
            "H_shift_boundaries",
            ONE,
            ONE,
            z,
            instruction
        )


# ==================================================
# 15. Behavioral model verification
# ==================================================

# Verify the leading zero counter

assert leading_zero_count(0, F_WIDTH) == F_WIDTH

assert leading_zero_count(1, F_WIDTH) == F_WIDTH - 1

assert leading_zero_count(
    1 << (F_WIDTH - 1),
    F_WIDTH
) == 0


# Verify each generated vector

for vector in vectors.values():

    p = vector["P"]
    g = vector["G"]
    k = vector["K"]

    cin = vector["Cin"]
    sub = vector["sub"]

    f = vector["F"]
    scnt = vector["SCnt"]


    # P/G/K partition

    assert (p | g | k) == MASK

    assert (p & g) == 0

    assert (p & k) == 0

    assert (g & k) == 0


    # Shifted boundary bits

    assert (
        vector["Pp1"] >> (WIDTH - 1)
    ) == sub

    assert (vector["Gm1"] & 1) == cin

    assert (vector["Km1"] & 1) == (1 - cin)


    # Leading pattern width

    assert 0 <= f < (1 << F_WIDTH)


    # Independently check the leading-zero count

    f_binary = format(f, f"0{F_WIDTH}b")

    expected_scnt = len(f_binary) - len(
        f_binary.lstrip("0")
    )

    assert scnt == expected_scnt

    assert 0 <= scnt <= F_WIDTH


    # Exact cancellation cases

    if "F_exact_cancellation" in vector["Groups"]:

        assert f == 0

        assert scnt == F_WIDTH


# Verify reachable control combinations

control_combinations = {
    (vector["sub"], vector["Cin"])
    for vector in vectors.values()
}

assert control_combinations == {
    (0, 0),
    (1, 0),
    (1, 1)
}


# Verify leading pattern boundary values

f_high_values = {
    vector["FHigh"]
    for vector in vectors.values()
}

assert f_high_values == {0, 1}


# Verify zero and nonzero leading patterns

assert any(
    vector["F"] == 0
    for vector in vectors.values()
)

assert any(
    vector["F"] != 0
    for vector in vectors.values()
)


# Verify vector count

assert len(vectors) == 131


# ==================================================
# 16. P/G/K activation and transition analysis
# ==================================================

pgk_activation = {
    "P": 0,
    "G": 0,
    "K": 0
}

transitions = set()

for vector in vectors.values():

    for signal in ["P", "G", "K"]:

        pgk_activation[signal] |= vector[signal]


    # Identify the active category in each column

    categories = []

    for bit in range(WIDTH - 1, -1, -1):

        if (vector["P"] >> bit) & 1:

            categories.append("P")

        elif (vector["G"] >> bit) & 1:

            categories.append("G")

        else:

            categories.append("K")


    # Collect neighboring category combinations

    for left, right in zip(
        categories,
        categories[1:]
    ):

        transitions.add((left, right))


# Verify all nine global transition categories

assert transitions == {
    ("P", "P"),
    ("P", "G"),
    ("P", "K"),
    ("G", "P"),
    ("G", "G"),
    ("G", "K"),
    ("K", "P"),
    ("K", "G"),
    ("K", "K")
}


# ==================================================
# 17. Generate vectors.txt
# ==================================================

fields = [
    "ID",
    "Groups",
    "X",
    "Y",
    "Z",
    "Operation",
    "Pm",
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
    "A",
    "B",
    "Cin",
    "sub",
    "P",
    "G",
    "K",
    "Pp1",
    "Gm1",
    "Km1",
    "T1",
    "T2",
    "FHigh",
    "F",
    "SCnt"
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
            "A",
            "B",
            "P",
            "G",
            "K",
            "Pp1",
            "Gm1",
            "Km1",
            "T1",
            "T2",
            "F"
        ]:

            row[signal] = (
                f"0x{vector[signal]:019x}"
            )

        writer.writerow(row)


# ==================================================
# 18. Print results
# ==================================================

groups = Counter()
instructions = Counter()
shift_counts = Counter()
controls = Counter()
f_high_counts = Counter()

for vector in vectors.values():

    groups.update(vector["Groups"])

    instructions[vector["Operation"]] += 1

    shift_counts[vector["SCnt"]] += 1

    controls[
        (vector["sub"], vector["Cin"])
    ] += 1

    f_high_counts[vector["FHigh"]] += 1


print("FMA LZA TEST GENERATION")
print("=" * 40)

print("\nTest groups:")

for group, count in sorted(groups.items()):

    print(f"{group:24s}: {count} vectors")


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


print("\nLZA control combinations:")

for combination, count in sorted(
    controls.items()
):

    print(
        f"sub = {combination[0]}, "
        f"Cin = {combination[1]}: "
        f"{count} vectors"
    )

print(
    f"Total: {len(control_combinations)}/3"
)


print("\nP/G/K bit activation:")

for signal in ["P", "G", "K"]:

    active_bits = bin(
        pgk_activation[signal]
    ).count("1")

    print(
        f"{signal}: {active_bits}/{WIDTH} bit positions"
    )


print("\nP/G/K neighboring transitions:")

for left, right in sorted(transitions):

    print(f"{left} -> {right}")

print(f"Total: {len(transitions)}/9")


print("\nFHigh distribution:")

for value, count in sorted(
    f_high_counts.items()
):

    print(f"FHigh = {value}: {count}")


print("\nLeading zero count distribution:")

for scnt, count in sorted(
    shift_counts.items()
):

    print(f"SCnt = {scnt:2d}: {count} vectors")


print(
    f"\nDistinct shift counts: {len(shift_counts)}"
)

print(f"Minimum SCnt: {min(shift_counts)}")

print(f"Maximum SCnt: {max(shift_counts)}")


zero_patterns = sum(
    vector["F"] == 0
    for vector in vectors.values()
)

print(f"\nZero leading patterns: {zero_patterns}")

print(
    f"Nonzero leading patterns: "
    f"{len(vectors) - zero_patterns}"
)

print("\nGenerated: vectors.txt")

print("All verification checks passed.")




# ==================================================
# 19. Assembly generation
# ==================================================

assembly = [
    "/* FMA LZA self-test - Version 1 */",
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

    sub = vector["sub"]
    cin = vector["Cin"]

    p = vector["P"]
    g = vector["G"]
    k = vector["K"]

    f = vector["F"]
    f_high = vector["FHigh"]
    scnt = vector["SCnt"]

    groups_text = ", ".join(
        sorted(vector["Groups"])
    )

    assembly.extend([

        f"    /* Vector {index}: {groups_text} */",

        f"    /* sub = {sub} */",
        f"    /* Cin = {cin} */",

        f"    /* P = 0x{p:019x} */",
        f"    /* G = 0x{g:019x} */",
        f"    /* K = 0x{k:019x} */",

        f"    /* FHigh = {f_high} */",
        f"    /* F = 0x{f:019x} */",
        f"    /* SCnt = {scnt} */",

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
# 20. End of test routine
# ==================================================

assembly.extend([
    "    SBST_FPU_END",
    "    ret",
    "SBST_END",
    ""
])


# ==================================================
# 21. Write assembly file
# ==================================================

assembly_path = OUTPUT_DIR / "lza_v1.S"

assembly_path.write_text(
    "\n".join(assembly)
)


# ==================================================
# 22. Verify assembly generation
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
# 23. Print assembly summary
# ==================================================

print("\nFMA LZA ASSEMBLY GENERATION")
print("=" * 40)

for operation, count in sorted(
    instruction_counts.items()
):

    print(f"{operation:12s}: {count} instructions")

print(f"\nTotal FMA instructions: {total_instructions}")

print(f"Signature updates: {signature_updates}")

print(f"Exception flag reads: {flag_reads}")

print(f"Exception flag clears: {flag_clears}")

print("\nGenerated: lza_v1.S")

print("All assembly verification checks passed.")
