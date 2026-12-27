# FMA – Multiplier Test V1

## Description

This test targets the multiplier submodule (`fmamult`) of the FMA unit in the RV32IF configuration (`f`).

It executes 108 floating-point multiplication instructions (`fmul.s`) using systematically selected significand patterns, with one signature update per operation.

## Test strategy

The test uses 50 candidate fraction patterns:

- All zeros
- All ones
- Alternating patterns
- Walking-one patterns
- Walking-zero patterns

The sign and biased exponent are fixed to 0 and 127, respectively.

The selected operand pairs include:

- 16 basic combinations
- 46 walking-one combinations
- 46 walking-zero combinations

Swapped operand pairs are included to exercise both multiplier input paths.

The strategy aims to activate faults associated with partial products and carry propagation.

## Test generation

The assembly file `multiplier_v1.S` is generated using `generate_test.py`.

To regenerate the test:

```bash
python3 generate_test.py
```

The generator also produces `patterns.txt` and `vectors.txt` for documentation and analysis.

## Results

| Parameter | Result |
|---|---|
| Configuration | `f` |
| Fault list | `faults/fma.sff` |
| Candidate patterns | 50 |
| Operand pairs | 108 |
| Multiplication instructions | 108 |
| Execution cycles | Pending |
| Golden signature | Pending |
| Test coverage | Pending |

## Limitations

The test uses positive normal floating-point operands. The implicit leading significand bit remains fixed at 1.

Rounding may mask fault effects in the lower bits of the internal multiplier product.

The test targets the multiplier but does not electrically isolate it from other FMA submodules.

## Undetected faults

Pending fault simulation and analysis.
