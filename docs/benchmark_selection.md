---
file_format: mystnb
kernelspec:
  name: python3
mystnb:
  number_source_lines: true
  execution_in_temp: true
---

(supported-benchmark-algorithms)=

# Benchmark catalogue

Pass a name from the table to {func}`~mqt.bench.get_benchmark`. For example,
generate two Bell pairs on four qubits.

```{code-cell} ipython3
import mqt.bench as mb

circuit = mb.get_benchmark(
    "bell", mb.BenchmarkLevel.ALG, 4
)
```

The minimum size is the smallest `circuit_size` with the default options. Some
benchmarks accept only specific sizes. For example, `bell` needs an even number
of qubits. Select a name to check the factory's size rules and options in the
{doc}`benchmark API reference <api/mqt/bench/benchmarks/index>`.

:::{only} html

<link rel="stylesheet" href="_static/catalogue.css">
<script type="module" src="_static/catalogue.js"></script>
<div id="catalogue-filter" hidden>
  <label for="catalogue-search">Filter by name, algorithm or category</label>
  <input id="catalogue-search" type="search" placeholder="Try arithmetic">
  <output for="catalogue-search"></output>
</div>

:::

```{code-cell} ipython3
---
tags: [remove-input, catalogue]
mystnb:
  markdown_format: myst
---
from IPython.display import Markdown
from mqt.bench.benchmarks import get_benchmark_catalog

details = {
    "ae": ("Estimation", 2),
    "bell": ("States", 2),
    "bmw_quark_cardinality": ("Machine learning", 1),
    "bmw_quark_copula": ("Machine learning", 2),
    "bv": ("Oracles", 2),
    "cdkm_ripple_carry_adder": ("Arithmetic", 4),
    "dj": ("Oracles", 2),
    "draper_qft_adder": ("Arithmetic", 2),
    "dynamic_qft": ("Fourier transform", 1),
    "full_adder": ("Arithmetic", 4),
    "ghz": ("States", 1),
    "ghz_dynamic": ("States", 1),
    "graphstate": ("States", 3),
    "grover": ("Search", 2),
    "half_adder": ("Arithmetic", 3),
    "hhl": ("Linear systems", 3),
    "hrs_cumulative_multiplier": ("Arithmetic", 5),
    "iqpe": ("Estimation", 2),
    "mlqae": ("Estimation", 1),
    "modular_adder": ("Arithmetic", 2),
    "multiplier": ("Arithmetic", 4),
    "qaoa": ("Optimization", 1),
    "qft": ("Fourier transform", 1),
    "qftentangled": ("Fourier transform", 1),
    "qnn": ("Machine learning", 1),
    "qpeexact": ("Estimation", 2),
    "qpeinexact": ("Estimation", 2),
    "quantum_metropolis": ("Simulation", 5),
    "qwalk": ("Simulation", 2),
    "randomcircuit": ("Random circuits", 1),
    "rg_qft_multiplier": ("Arithmetic", 4),
    "seven_qubit_steane_code": ("Error correction", 13),
    "shor": ("Number theory", 18),
    "shors_nine_qubit_code": ("Error correction", 17),
    "simon": ("Oracles", 2),
    "superdense_coding": ("Communication", 2),
    "teleportation": ("Communication", 3),
    "vbe_ripple_carry_adder": ("Arithmetic", 4),
    "vqe_real_amp": ("Variational", 1),
    "vqe_su2": ("Variational", 1),
    "vqe_two_local": ("Variational", 2),
    "wstate": ("States", 1),
}
rows = ["| Name | Algorithm | Category | Min. size |", "| --- | --- | --- | ---: |"]
for name, description in get_benchmark_catalog().items():
    category, minimum = details.get(name, ("Other", "—"))
    factory = f"mqt.bench.benchmarks.{name}.create_circuit"
    rows.append(
        f"| {{func}}`{name} <{factory}>` | {description or name} | {category} | {minimum} |"
    )
Markdown("\n".join(rows))
```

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
