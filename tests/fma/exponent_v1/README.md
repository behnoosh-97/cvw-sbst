# FMA Exponent Self-Test — Version 1

## Objective

This software-based self-test targets the product exponent calculation module (`fmaexpadd`) within the FMA unit of the CVW processor.

The test uses single-precision floating-point multiplication (`fmul.s`) under the RV32IF configuration.

## Hardware analysis

The test strategy is derived from `fmaexpadd.sv`.

The module calculates the internal biased product exponent:

`Pe = Xe + Ye - 127`

If either operand is zero, the product exponent is forced to zero through the `PZero` control signal.

The internal product exponent has a width of 10 bits.

## Test strategy

The test contains 66 unique ordered operand pairs, selected using five complementary strategies:

- Group A: Individual exponent patterns multiplied by 1.0, including swapped operands.
- Group B: Carry-oriented exponent combinations.
- Group C: Bias subtraction boundary combinations.
- Group D: Extreme exponent combinations targeting the extended exponent bits.
- Group E: All four combinations of zero and nonzero operands.

Normal operands have a positive sign and zero fraction bits to focus on exponent arithmetic.

The initial pattern generation produces 26 candidate entries, reduced to 20 unique exponent patterns. Additional exponent values are introduced for arithmetic-oriented testing.

Duplicate ordered operand pairs are removed while retaining their test strategy descriptions.

## Implementation

The generated assembly contains:

- 66 multiplication instructions.
- 66 signature updates.
- Standard SBST initialization and termination macros.

The expected internal product exponent ranges from -125 to 381.

The generator verifies that all four zero-flag combinations are included and that every expected product exponent bit takes both logic values.

## Reproduction

Run:

```bash
python3 generate_test.py
```

The generator produces:

- `patterns.txt`: Individual exponent patterns.
- `vectors.txt`: Selected operand pairs and expected internal exponent values.
- `exponent_v1.S`: Generated RISC-V assembly test.

## Results

| Metric | Result |
|---|---|
| Unique candidate patterns | 20 |
| Unique test vectors | 66 |
| Multiplication instructions | 66 |
| Signature updates | 66 |
| Maximum cycle budget | 3000 (provisional) |
| Actual execution cycles | Pending |
| Golden signature | Pending |
| RTL simulation | Pending |
| Gate-level simulation | Pending |
| Fault coverage | Pending |

## Limitations

The test targets exponent arithmetic but does not electrically isolate the exponent module from the remaining FMA circuitry.

Overflow, underflow, rounding and zero-result handling may mask internal fault effects.

Input and expected output bit verification does not guarantee fault detection.

## Undetected fault analysis

Pending fault simulation.
