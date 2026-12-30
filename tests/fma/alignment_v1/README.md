# FMA Alignment Self-Test – Version 1

## 1. Target module

- Module: FMA
- Submodule: `fmaalign`
- Configuration: `f` (RV32IF)
- Fault model: Stuck-at faults

## 2. Objective

Develop a directed software-based self-test targeting the alignment circuitry of the FMA unit.

## 3. RTL analysis

The test targets the following internal signals:

- `ACnt`: Alignment shift count.
- `KillProd`: Product suppression.
- `KillZ`: Addend suppression.
- `Am`: Aligned addend significand.
- `ASticky`: Alignment sticky bit.

For normal single-precision operands, the alignment count is calculated as:

`ACnt = Xe + Ye - Ze - 101`

By selecting X = Y = 1.0, the exponent of Z can be calculated directly for a desired alignment count:

`Ze = 153 - ACnt`

## 4. Test generation strategy

| Group | Target | Candidate vectors |
|---|---|---:|
| A | Alignment boundaries | 10 |
| B | Shifter control | 18 |
| C | Significand patterns | 36 |
| D | Sticky-bit generation | 12 |
| E | Zero operands | 8 |
| F | Rounding and propagation | 8 |
| G | Rounding ties | 8 |
| Total | | 100 |

After duplicate removal, 84 unique vectors remain.

## 5. Behavioral model validation

The expected branch distribution is:

| Branch | Vectors |
|---|---:|
| Normal alignment | 72 |
| KillProd | 8 |
| KillZ | 4 |

The expected sticky-bit distribution is:

| Value | Vectors |
|---|---:|
| ASticky = 0 | 69 |
| ASticky = 1 | 15 |

## 6. Assembly implementation

The test uses direct operand loading through `li` and `fmv.w.x` instructions.

The following floating-point instructions are executed:

- `fmadd.s`: 76
- `fmsub.s`: 4
- `fnmadd.s`: 4

Both numerical results and floating-point exception flags are incorporated into the SBST signature.

Exception flags are cleared before each operation to improve fault observability.

## 7. Reproduction

Run:

    python3 generate_test.py

Generated files:

- `vectors.txt`
- `alignment_v1.S`

The golden signature must be generated using the official SBST simulation flow.

## 8. Simulation results

| Parameter | Result |
|---|---|
| Golden signature | Pending |
| RTL simulation | Pending |
| Gate-level simulation | Pending |
| Execution cycles | Pending |
| Prime fault test coverage | Pending |
| Total fault test coverage | Pending |
| Isolation validation | Pending |

## 9. Limitations

The behavioral model considers normal floating-point operands and zero. Subnormal operands, infinities and NaNs are excluded.

The model assumes a 75-bit alignment width and uses the encoded exponent for zero operands. These assumptions require confirmation against the RTL.

Behavioral model validation does not guarantee structural fault coverage.

