---
file_format: mystnb
kernelspec:
  name: python3
mystnb:
  number_source_lines: true
  execution_in_temp: true
---

# Usage

## Usage via the Webpage

Use the [web interface](https://mqt-bench.app/) to generate and download a
benchmark interactively, or use Python or the CLI to automate generation.

When you use the web interface to generate and download circuits, also cite the
2026 paper (see {doc}`references`).

## Usage via the `mqt-bench` Python package

After {doc}`installation`, pass a name from the
{doc}`benchmark catalogue <benchmark_selection>`, a level, and a size to
{func}`~mqt.bench.get_benchmark`. This call returns a five-qubit Deutsch–Jozsa
circuit at the algorithmic level:

```{code-cell} ipython3
from mqt.bench import BenchmarkLevel, get_benchmark

qc = get_benchmark("dj", BenchmarkLevel.ALG, 5)
print(qc.draw(output="text"))
```

Further examples can be found in the {doc}`quickstart` guide.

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

## Usage via the Command Line Interface (CLI)

Installing MQT Bench provides the `mqt-bench` command. To try it in an isolated
environment with [uv](https://docs.astral.sh/uv/), run `uvx mqt-bench --help`.

### CLI Options

List the available options with `mqt-bench --help`:

```{code-cell} python3
:tags: [remove-input]

import subprocess

result = subprocess.run(["mqt-bench", "--help"], check=True, capture_output=True, text=True)
print(result.stdout)
```

### Example Usage

List benchmark names and descriptions, or available gate sets and devices:

```shell
mqt-bench --list-benchmarks
mqt-bench --list-targets
```

Use `--seed` to reproduce random parameters and the choices of factories that
accept a seed. Pass factory options to `--benchmark-options` as a JSON object.
Write boolean values as `true` or `false` without quotes. For `vqe_two_local`,
set `rotation_blocks` and `entanglement_blocks` to a gate name or an array of
gate names.

```shell
mqt-bench --level alg --algorithm graphstate --num-qubits 6 --seed 42
mqt-bench --level alg --algorithm qwalk --num-qubits 3 --benchmark-options '{"depth": 5, "for_loop": true}'
```

In Python, pass factory options as keyword arguments. Use the Python API for
`state_preparation` and `coin_state_preparation`, which take a `QuantumCircuit`.
With `random_parameters=True`, `seed` also controls the values assigned to
symbolic parameters. Omitting `seed` preserves each factory's default.

OpenQASM is printed to stdout by default. For example, generate a five-qubit
Deutsch–Jozsa circuit in OpenQASM 3:

```shell
mqt-bench --level alg --algorithm dj --num-qubits 5 --output-format qasm3
```

```{code-cell} python3
---
mystnb:
  text_lexer: 'qasm3'

tags: [remove-input]
---
import subprocess

result = subprocess.run(
    ["mqt-bench", "--level", "alg", "--algorithm", "dj", "--num-qubits", "5", "--output-format", "qasm3"],
    check=True,
    capture_output=True,
    text=True
)
print(result.stdout)
```

Pass `--save` to write OpenQASM to a file. QPY and QIR bitcode always write a
file. The CLI prints the saved path and replaces any file at that path. The
filename omits the seed and factory options. OpenQASM 2 and 3 share the `.qasm`
extension. Use separate `--target-directory` values to keep each version.

The following command maps the circuit to the IBM Heron device model.

```shell
mqt-bench --level mapped --algorithm dj --num-qubits 5 --optimization-level 3 --target ibm_heron_156 --output-format qasm3 --save
```

```{code-cell} python3
:tags: [remove-input]
import subprocess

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

## Docker

From a Git clone, build the image and run the CLI:

```bash
docker build -t mqt-bench .
docker run --rm mqt-bench --algorithm ghz --num-qubits 3 --level alg
```

Use `docker run --rm -t mqt-bench --help` for colored CLI help.
