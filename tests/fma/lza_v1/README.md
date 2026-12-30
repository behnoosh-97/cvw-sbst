# FMA Leading Zero Anticipator Self-Test – Version 1

## 1. Target module

- Module: FMA
- Submodule: `fmalza`
- Configuration: `f` (RV32IF)
- Fault model: Stuck-at faults

## 2. Objective

Develop a directed software-based self-test targeting the leading-zero anticipation circuitry of the FMA unit.

The test aims to exercise different propagation, generation and kill patterns, neighboring bit transitions, cancellation depths and normalization shift counts.

## 3. RTL analysis

The behavioral model is based on the implementation of:

- `fmalza.sv`
- `fma.sv`
- `lzc.sv`

The LZA receives the following internal signals:

| Input | Source |
|---|---|
| A | AmInv |
| Pm | PmKilled |
| Cin | InvA & (~ASticky \| KillProd) |
| sub | InvA |

The main internal signals are:

- `P`: Propagate pattern.
- `G`: Generate pattern.
- `K`: Kill pattern.
- `Pp1`: Shifted propagate pattern.
- `Gm1`: Shifted generate pattern.
- `Km1`: Shifted kill pattern.
- `F`: Leading anticipation pattern.
- `SCnt`: Normalization shift count.

The model uses a 75-bit operand width and a 76-bit leading pattern.

## 4. Test generation strategy

| Group | Target | Candidate vectors |
|---|---|---:|
| A | Propagate patterns | 12 |
| B | Generate patterns | 12 |
| C | Kill patterns | 12 |
| D | P/G/K transitions | 16 |
| E | Carry and subtraction controls | 6 |
| F | Exact cancellation | 10 |
| G | Cancellation depths | 47 |
| H | Leading-zero count boundaries | 30 |
| Total | | 145 |

After duplicate removal, 131 unique vectors remain.

Cancellation-depth vectors are generated using operands of the form:

`X = Y = 1.0`

`Z = 1 ± 2^(-k)`

This produces progressively smaller arithmetic differences and targets different normalization shift counts.

## 5. Behavioral model verification

The generator checks the following properties:

- Mutual exclusivity of P, G and K at every bit position.
- Correct insertion of subtraction and carry control bits.
- All three reachable sub and Cin combinations.
- All nine global neighboring P/G/K transition categories.
- Valid leading pattern width.
- Consistency between F and SCnt.
- Exact cancellation behavior.
- Zero and nonzero leading patterns.

The generator also reports P/G/K bit activation, leading-zero count distributions and the number of distinct SCnt values.

These results describe behavioral model activation rather than structural fault coverage.

## 6. Assembly implementation

The test uses direct operand loading through `li` and `fmv.w.x` instructions.

The generated test executes fused floating-point addition and subtraction instructions using the RNE rounding mode.

Both numerical results and floating-point exception flags are incorporated into the SBST signature.

Expected assembly counts:

- FMA instructions: 131
- Signature updates: 262
- Exception flag reads: 131
- Exception flag clears: 131

## 7. Reproduction

Run:

    python3 generate_test.py

Generated files:

- `vectors.txt`
- `lza_v1.S`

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

The upstream zero-handling assumptions require confirmation against the RTL implementation.

Global P/G/K transition activation does not imply activation of every transition at every bit position.

The anticipated normalization shift count is not necessarily identical to the exact leading-zero count of the arithmetic result.

Not every theoretically possible shift count or internal bit pattern is necessarily reachable through valid FMA instructions.

Behavioral model validation does not guarantee structural fault coverage.

Only the RNE rounding mode is considered in this version.
