---
file_format: mystnb
kernelspec:
  name: python3
mystnb:
  number_source_lines: true
  execution_in_temp: true
---

(usage)=

# Usage guide

(usage-via-the-webpage)=

## Web interface

Use the [web interface](https://mqt-bench.app/) to generate and download a
benchmark interactively, or use Python or the CLI to automate generation.

When you use the web interface to generate and download circuits, also cite the
2026 paper (see {doc}`references`).

(usage-via-the-mqt-bench-python-package)=

## Python

After {doc}`installation`, pass a name from the
{doc}`benchmark catalogue <benchmark_selection>`, a level, and a size to
{func}`~mqt.bench.get_benchmark`. This call returns a five-qubit Deutsch–Jozsa
circuit at the algorithmic level.

```{code-cell} ipython3
from mqt.bench import BenchmarkLevel, get_benchmark

qc = get_benchmark("dj", BenchmarkLevel.ALG, 5)
print(qc.draw(output="text"))
```

See the {doc}`quickstart` for more examples.

### Randomized benchmarking

Each sample starts with a random sequence of Clifford gates. At each requested
length, MQT Bench appends the inverse of the sequence so far. The ideal output
is all zeros. To inspect or export the circuits without running them, use
`generate_rb_circuits(2, [1, 4, 8])` from `mqt.bench.randomized_benchmarking`.

The following example runs a local Qiskit sampler. Each value is the fraction of
shots that returned all zeros for one sequence.

```{code-cell} ipython3
from mqt.bench.randomized_benchmarking import run_randomized_benchmarking
from qiskit.primitives import StatevectorSampler

survival = run_randomized_benchmarking(
    StatevectorSampler(), 2, [1, 4, 8], num_samples=3, shots=128, seed=7
)
print(survival)
```

For hardware, pass a V2 sampler and a `pass_manager` that maps every sequence to
the same physical qubits. Keep the barriers between Cliffords. The sampler runs
one job with `len(lengths) * num_samples` circuits. Estimating the error per
Clifford requires fitting the survival curve across lengths.

(usage-via-the-command-line-interface-cli)=

## Command line

Installing MQT Bench provides the `mqt-bench` command. To try it in an isolated
environment with [uv](https://docs.astral.sh/uv/), run `uvx mqt-bench --help`.

### Example Usage

Generate the same five-qubit Deutsch–Jozsa circuit as in the Python example. The
CLI prints OpenQASM 3 by default.

```shell
mqt-bench --level alg --algorithm dj --num-qubits 5
```

```{code-cell} python3
---
tags: [remove-input]
mystnb:
  text_lexer: qasm3
---

import subprocess

result = subprocess.run(
    ["mqt-bench", "--level", "alg", "--algorithm", "dj", "--num-qubits", "5"],
    check=True,
    capture_output=True,
    text=True,
)
# Show the program without the generation metadata in the header.
for line in result.stdout.splitlines():
    if not line.startswith("//"):
        print(line)
```

List benchmark names and descriptions, or available gate sets and devices.

```shell
mqt-bench --list-benchmarks
mqt-bench --list-targets
```

Use `--seed` to reproduce random parameters and the choices of factories that
accept a seed. Pass factory options to `--benchmark-options` as a JSON object.
Write boolean values as `true` or `false` without quotes. For `vqe_two_local`,
set `rotation_blocks` and `entanglement_blocks` to a gate name or an array of
gate names.

::::{tab-set}

:::{tab-item} Command line

```shell
mqt-bench --level alg --algorithm graphstate --num-qubits 6 --seed 42
mqt-bench --level alg --algorithm qwalk --num-qubits 3 \
  --benchmark-options '{"depth": 5, "for_loop": true}'
```

:::

:::{tab-item} Python

```python
from mqt.bench import BenchmarkLevel, get_benchmark

graph = get_benchmark("graphstate", BenchmarkLevel.ALG, 6, seed=42)
walk = get_benchmark("qwalk", BenchmarkLevel.ALG, 3, depth=5, for_loop=True)
```

:::

::::

In Python, pass factory options as keyword arguments. Use the Python API for
`state_preparation` and `coin_state_preparation`, which take a `QuantumCircuit`.
With `random_parameters=True`, `seed` also controls the values assigned to
symbolic parameters. Omitting `seed` preserves each factory's default.

### Save a circuit

Choose an {ref}`output format <output-formats>` with `--output-format`. Pass
`--save` to write text to a file. QPY and QIR bitcode always write a file. The
CLI prints the saved path and replaces any file at that path. The filename omits
the seed and factory options. OpenQASM 2 and 3 share the `.qasm` extension. Use
separate `--target-directory` values to keep each version.

The following command maps the circuit to the IBM Heron device model.

```shell
mqt-bench --level mapped --algorithm dj --num-qubits 5 \
  --optimization-level 3 --target ibm_heron_156 \
  --output-format qasm3 --save
```

```{code-cell} python3
:tags: [remove-input]
result = subprocess.run(
    [
        "mqt-bench",
        "--level", "mapped",
        "--algorithm", "dj",
        "--num-qubits", "5",
        "--optimization-level", "3",
        "--target", "ibm_heron_156",
        "--output-format", "qasm3",
        "--save"
    ],
    check=True,
    capture_output=True,
    text=True
)
print(result.stdout)
```

For the Python equivalents of the CLI options, see the {doc}`parameter` guide.

### CLI Options

Run `mqt-bench --help` to see the options for your installed version.

```{code-cell} python3
---
tags: [remove-input, hide-output]
mystnb:
  code_prompt_show: Show all CLI options
  code_prompt_hide: Hide CLI options
---
from textwrap import fill

result = subprocess.run(
    ["mqt-bench", "--help"], check=True, capture_output=True, text=True
)
for line in result.stdout.splitlines():
    if len(line) > 80:
        line = fill(line.replace(",", ", "), width=80, subsequent_indent="    ")
    print(line)
```

## Docker

From a Git clone, build the image and run the CLI.

```bash
docker build -t mqt-bench .
docker run --rm mqt-bench --algorithm ghz --num-qubits 3 --level alg
```

Use `docker run --rm -t mqt-bench --help` for colored CLI help.
