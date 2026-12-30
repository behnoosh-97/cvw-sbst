# FMA Adder Self-Test – Version 1

## 1. Target module

- Module: FMA
- Submodule: `fmaadd`
- Configuration: `f` (RV32IF)
- Fault model: Stuck-at faults

## 2. Objective

Develop a directed software-based self-test targeting the significand addition and subtraction circuitry of the FMA unit.

## 3. RTL analysis

The test targets the following internal signals and functional components:

- `AmInv`: Addend inversion.
- `PmKilled`: Product suppression.
- `PreSum`: Main arithmetic result.
- `NegPreSum`: Alternative arithmetic result.
- `NegSum`: Sum selection.
- `Sm`: Sum magnitude.
- `Ss`: Result sign.
- `Se`: Exponent selection.

The two carry correction expressions are modeled as:

`Correction1 = (~ASticky | KillProd) & InvA`

`Correction2 = ~ASticky | ~KillProd`

The generator incorporates behavioral models of the multiplier, exponent adder, sign control, alignment and significand addition circuitry.

## 4. Test generation strategy

| Group | Target | Candidate vectors |
|---|---|---:|
| A | Addend inversion | 12 |
| B | Product suppression | 8 |
| C | Carry correction | 8 |
| D | Carry and borrow propagation | 16 |
| E | Sum selection | 8 |
| F | Exact and near cancellation | 30 |
| G | Result sign | 4 |
| H | Exponent selection | 8 |
| Total | | 94 |

After duplicate removal, 83 unique vectors remain.

## 5. Behavioral model validation

All Python verification assertions passed.

| Verification objective | Result |
|---|---:|
| Carry correction input combinations | 8/8 |
| Result sign input combinations | 4/4 |
| Zero sum magnitudes | 6 |
| Nonzero sum magnitudes | 77 |

### Control signal distributions

| Signal | Logic 0 | Logic 1 |
|---|---:|---:|
| InvA | 31 | 52 |
| KillProd | 70 | 13 |
| ASticky | 74 | 9 |
| Correction1 | 32 | 51 |
| Correction2 | 7 | 76 |
| NegSum | 60 | 23 |
| Ss | 55 | 28 |

## 6. Assembly implementation

The test uses direct operand loading through `li` and `fmv.w.x` instructions.

| Instruction | Count |
|---|---:|
| fmadd.s | 29 |
| fmsub.s | 35 |
| fnmadd.s | 2 |
| fnmsub.s | 17 |
| Total | 83 |

All operations use the RNE rounding mode.

Both numerical results and floating-point exception flags are incorporated into the SBST signature.

Assembly generation verification:

- Total FMA instructions: 83
- Signature updates: 166
- Exception flag reads: 83
- Exception flag clears: 83

All assembly generation assertions passed.

## 7. Reproduction

Run:

    python3 generate_test.py

Generated files:

- `vectors.txt`
- `adder_v1.S`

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

The upstream exponent and zero-handling assumptions require confirmation against the RTL implementation.

Carry and borrow propagation vectors are directed arithmetic candidates. Their effectiveness in activating specific synthesized carry paths requires further investigation.

Behavioral model validation and control signal activation do not guarantee structural fault coverage.

Only the RNE rounding mode is considered in this version.

