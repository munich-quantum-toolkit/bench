---
file_format: mystnb
kernelspec:
  name: python3
mystnb:
  number_source_lines: true
  execution_in_temp: true
---

# Supported Benchmark Algorithms

Pass a benchmark name to {func}`~mqt.bench.get_benchmark`. The
{doc}`benchmark API reference <api/mqt/bench/benchmarks/index>` lists the
factories with their options, size requirements, and circuit descriptions.

```{code-cell} ipython3
---
tags: [hide-input]
mystnb:
  markdown_format: myst
---
from IPython.display import Markdown
from mqt.bench.benchmarks import get_benchmark_catalog

rows = ["| Name | Algorithm |", "| --- | --- |"]
for name, description in sorted(get_benchmark_catalog().items()):
    factory = f"mqt.bench.benchmarks.{name}.create_circuit"
    rows.append(f"| {{func}}`{name} <{factory}>` | {description or name} |")
Markdown("\n".join(rows))
```

For `grover`, `mlqae` and `qwalk`, pass `for_loop=True` to store repeated
operations as structured loops. MQT Bench nests loops when the repetition count
exceeds Qiskit's index range. This keeps the circuit description compact.
Executing the circuit still requires every iteration.

## Ideal measurement results

Use `get_reference_spec(circuit)` to check noise-free outcomes for `ghz`,
`wstate`, `bv`, `dj`, `qpeexact` and `grover`. Pass the generated circuit so the
reference uses the same oracle and phase, even with `seed=None`.

```{code-cell} ipython3
import json
from pathlib import Path
from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.reference import get_reference_spec

circuit = get_benchmark("grover", BenchmarkLevel.INDEP, 4)
reference = get_reference_spec(circuit)
print(reference.probability("1111"))
path = Path("grover_indep_4_reference.json")
path.write_text(json.dumps(reference.to_dict(), indent=2), encoding="utf-8")
print(path.read_text(encoding="utf-8"))
```

Use Qiskit count strings, with classical bit zero on the right. The reference
uses the measured width even when mapping adds physical qubits. Its JSON
description uses one of three distributions.

- `sparse` lists the nonzero probabilities in `entries`.
- `wstate` assigns probability `1 / num_bits` to each string with one set bit.
- `grover` lists the marked outcome in `entries`. Each other string starting
  with the flag bit `1` has probability `unmarked_probability`. Strings starting
  with `0` have probability zero.

The reference describes the original algorithm. Request it before editing the
circuit. Mirror circuits and error-correcting encodings have different outputs
and do not provide this reference.

## Arithmetic results

Adder and multiplier benchmarks measure only the arithmetic output into a
classical register named `result`. Bit `result[0]` is the least-significant bit.

| Benchmarks                                                              | Measured output                                                         |
| ----------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| `full_adder`, `half_adder`                                              | Sum, with carry-out as the most-significant bit                         |
| `modular_adder`                                                         | Sum modulo $2^n$, where $n$ is the input register width                 |
| `cdkm_ripple_carry_adder`, `vbe_ripple_carry_adder`, `draper_qft_adder` | Sum including carry-out for `full`/`half`; sum modulo $2^n$ for `fixed` |
| `multiplier`, `rg_qft_multiplier`, `hrs_cumulative_multiplier`          | Full $2n$-bit product                                                   |

The constructors leave the input qubits in their default zero state. To run a
specific addition or multiplication, prepare the operands before the arithmetic
operations. A mirror circuit measures all active qubits after the inverse,
including active input and helper qubits.
