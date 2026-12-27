# FMA Sign Self-Test — Version 1

## Objective

This software-based self-test targets the sign computation submodule (`fmasign`) of the CVW fused multiply-add unit.

The test is designed for the RV32IF configuration.

## Hardware analysis

The test strategy is derived from the RTL implementation in `fmasign.sv`:

- Ps = Xs XOR Ys XOR (OpCtrl[1] AND NOT OpCtrl[2])
- As = Zs XOR OpCtrl[0]
- InvA = As XOR Ps

These equations determine the effective product sign, aligned addend sign, and effective subtraction control.

The operand-selection circuitry in `fpu.sv` was also analyzed to identify the constraints imposed by the supported floating-point instructions.

For multiplication, the internal Z operand is forced to positive zero. For addition and subtraction, the internal Y operand is forced to positive one, while the second register operand is redirected to Z.

## Test strategy

The theoretical input space consists of 64 combinations of the three operand sign bits and three operation control bits.

The test selects 44 combinations based on the operand mapping of the seven supported FMA arithmetic instructions:

| Instruction | Test vectors |
|---|---:|
| fmadd.s | 8 |
| fmsub.s | 8 |
| fnmsub.s | 8 |
| fnmadd.s | 8 |
| fmul.s | 4 |
| fadd.s | 4 |
| fsub.s | 4 |
| Total | 44 |

The remaining 20 combinations are excluded because of the unused FMA operation encoding or internally fixed operand signs.

Operand magnitudes of 2.0, 3.0 and 4.0 are used to provide exactly representable arithmetic results and avoid exact cancellation.

Each arithmetic result is incorporated into the SBST signature.

## Test generation

The assembly file is generated automatically using Python:

`python3 generate_test.py`

The generator produces:

- `sign_v1.S`: RISC-V assembly self-test.
- `vectors.txt`: operand values, IEEE 754 representations, operation control bits, expected internal sign signals and arithmetic results.

The generator verifies:

- 44 unique input combinations.
- Correct vector counts for each instruction.
- Both logic values for each modeled sign signal.
- All four effective product/addend sign combinations.
- Consistency between the sign equations and expected arithmetic results.
- 44 arithmetic instructions and 44 signature updates.

## Results

| Metric | Result |
|---|---|
| Test vectors | 44 |
| Arithmetic instructions | 44 |
| Signature updates | 44 |
| Maximum cycle budget | 3000 (provisional) |
| Actual execution cycles | Pending |
| Golden signature | Pending |
| RTL simulation | Pending |
| Gate-level simulation | Pending |
| Fault coverage | Pending |

## Limitations and undetected faults

The test targets the sign computation logic through normal floating-point instructions rather than direct access to internal hardware signals.

The selected input combinations are based on RTL analysis and have not yet been confirmed through internal signal simulation.

Exercising the selected combinations does not guarantee complete stuck-at fault coverage, because fault effects must propagate through the remaining FMA circuitry and post-processing logic to the architectural result and signature.

Undetected fault analysis will be performed after fault simulation.
