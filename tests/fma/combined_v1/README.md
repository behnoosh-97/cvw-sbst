# Combined FMA Self-Test — Version 1

## Objective

Combine the seven previously developed FMA self-tests into a single software-based self-test covering all six target FMA submodules:

- Exponent addition (`fmaexpadd`)
- Multiplication (`fmamult`)
- Sign control (`fmasign`)
- Alignment (`fmaalign`)
- Addition (`fmaadd`)
- Leading-zero anticipation (`fmalza`)

## Vector Generation

The Python generator extracts actual floating-point operations and operand values from the original seven assembly tests.

| Source test | Original vectors |
|---|---:|
| directed_v1 | 56 |
| multiplier_v1 | 108 |
| exponent_v1 | 66 |
| sign_v1 | 44 |
| alignment_v1 | 84 |
| adder_v1 | 83 |
| lza_v1 | 131 |
| Total | 572 |

Each vector is normalized using its operation, ordered IEEE 754 operands and rounding mode.

Dynamic rounding is normalized to RNE because the original FPU initialization clears `fcsr`.

Duplicate vectors are identified using these five parameters:

- Operation
- X operand
- Y operand
- Z operand, when applicable
- Rounding mode

Operand order is preserved. Original source references are retained for traceability.

## Duplicate Removal Results

| Parameter | Value |
|---|---:|
| Original vectors | 572 |
| Unique vectors | 509 |
| Removed duplicates | 63 |
| Vector reduction | 11.01% |

## Instruction Distribution

| Instruction | Unique vectors |
|---|---:|
| fadd.s | 10 |
| fsub.s | 10 |
| fmul.s | 178 |
| fmadd.s | 126 |
| fmsub.s | 130 |
| fnmadd.s | 21 |
| fnmsub.s | 34 |
| Total | 509 |

## Rounding Modes

| Rounding mode | Vectors |
|---|---:|
| RNE | 501 |
| RDN | 2 |
| RUP | 2 |
| RMM | 4 |

## Assembly Implementation

All vectors use a consistent observation mechanism:

1. Load the floating-point operands.
2. Clear floating-point exception flags.
3. Execute the specified operation with explicit rounding.
4. Incorporate the arithmetic result into the signature.
5. Incorporate the exception flags into the signature.

The assembly is unrolled in this version to establish a unified reference before further optimization.

The generated assembly contains:

- 509 floating-point arithmetic operations.
- 1329 operand loads.
- 1329 operand transfers.
- 509 exception flag resets.
- 509 exception flag reads.
- 1018 signature updates.

Standard SBST macros are used for signature computation and FPU state preservation.

## Reproducibility

Run the following command from this test directory:

```bash
python3 generate_test.py
```

The seven original test directories must remain available in the parent directory.

The generator produces:

- `vectors.txt`
- `combined_v1.S`

Automatic consistency checks verify the imported vector counts, duplicate removal, source traceability and generated instruction counts.

## Configuration

- Target configuration: `f` (RV32IF)
- Provisional maximum execution cycles: 35000

## Simulation Results

The seven original tests achieved 73.79% prime test coverage and 73.51% total test coverage at 28,751 test execution cycles when simulated together.

The unified test changes instruction encoding, duplicate execution and exception flag observation. Therefore, its actual coverage and execution cycles must be measured independently.

| Metric | Combined V1 |
|---|---|
| Golden signature | Pending |
| RTL validation | Pending |
| Gate-level validation | Pending |
| Execution cycles | Pending |
| Prime test coverage | Pending |
| Total test coverage | Pending |
| Prime fault coverage | Pending |
| Total fault coverage | Pending |

## Limitations and Future Work

Duplicate removal preserves distinct normalized arithmetic test cases but does not guarantee unchanged fault coverage.

Future versions will investigate operand reuse, signature overhead, exception flag observation, vector selection and remaining undetected faults.
