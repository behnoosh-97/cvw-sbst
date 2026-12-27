# FMA – Directed Test V1

## Description

This test targets the FMA unit in the RV32IF configuration (`f`).

It uses eight directed operand sets and executes all seven supported floating-point arithmetic instructions, resulting in 56 arithmetic operations and 56 signature updates.

## Test strategy

The operand sets cover:

- Normal arithmetic
- Different operand sign combinations
- Exact and partial cancellation
- Zero operands
- Large exponent differences

## Test generation

The assembly file `directed_v1.S` is generated using `generate_test.py`.

To regenerate the test:

```bash
python3 generate_test.py
```

## Results

| Parameter | Result |
|---|---|
| Configuration | `f` |
| Fault list | `faults/fma.sff` |
| Execution cycles | Pending |
| Golden signature | Pending |
| Test coverage | Pending |

## Undetected faults

Pending fault simulation and analysis.

## AI usage

ChatGPT was used to assist with operand selection, Python code development and understanding the FMA architecture. The generated files were checked locally. Simulation-based verification is pending.