---
file_format: mystnb
kernelspec:
  name: python3
mystnb:
  number_source_lines: true
  execution_in_temp: true
---

```{code-cell} ipython3
:tags: [remove-cell]
%config InlineBackend.figure_formats = ['svg']
```

# Quickstart

Generate a five-qubit Deutsch–Jozsa circuit at each of the four
{doc}`abstraction_levels`. The figures use Qiskit’s visualization dependencies.
Use `draw(output="text")` for a text diagram.

```{code-cell} ipython3
from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.targets import get_device, get_target_for_gateset
```

## Algorithmic Level

```{code-cell} ipython3
qc_algorithmic_level = get_benchmark(benchmark="dj", level=BenchmarkLevel.ALG, circuit_size=5)
qc_algorithmic_level.draw(output="mpl")
```

## Target-independent Level

```{code-cell} ipython3
qc_target_independent_level = get_benchmark(benchmark="dj", level=BenchmarkLevel.INDEP, circuit_size=5)
qc_target_independent_level.draw(output="mpl")
```

## Target-dependent Native Gates Level

```{code-cell} ipython3
qc_native_gates_level = get_benchmark(
    benchmark="dj",
    level=BenchmarkLevel.NATIVEGATES,
    circuit_size=5,
    target=get_target_for_gateset("ibm_heron", 5),
    opt_level=2,
)
qc_native_gates_level.draw(output="mpl")
```

(mapped-level)=

## Target-dependent Mapped Level

```{code-cell} ipython3
qc_mapped_level = get_benchmark(
    benchmark="dj",
    level=BenchmarkLevel.MAPPED,
    circuit_size=5,
    target=get_device("ibm_heron_156"),
    opt_level=2,
)
qc_mapped_level.draw(output="mpl")
```

## Mirror Circuits

A mirror circuit runs the benchmark followed by its inverse. From an all-zero
input, the ideal measurement on every active qubit is zero. The benchmark must
be invertible after removing its final measurements. Use
`generate_mirror_circuit=True` to generate the mapped example as a mirror.

```{code-cell} ipython3
qc_mirrored = get_benchmark(
    benchmark="dj",
    level=BenchmarkLevel.MAPPED,
    circuit_size=5,
    target=get_device("ibm_heron_156"),
    opt_level=2,
    generate_mirror_circuit=True,
)
qc_mirrored.draw(output="mpl")
```

(self-defined-circuits)=

(custom-circuits)=

## Custom Circuits

Pass a Qiskit `QuantumCircuit` to `get_benchmark` and omit `circuit_size`. This
example compiles a Bell circuit to the native gate set of IBM Heron.

```{code-cell} ipython3
from qiskit import QuantumCircuit

qc = QuantumCircuit(2)
qc.h(0)
qc.cx(0, 1)

qc_circuit = get_benchmark(benchmark=qc, level=BenchmarkLevel.NATIVEGATES, target=get_target_for_gateset("ibm_heron", 2))
qc_circuit.draw(output="mpl")
```

(self-defined-targets)=

(custom-targets)=

## Custom Targets

Pass your own Qiskit `Target` to select a different gate set. Here the native
level uses the instructions from a five-qubit `GenericBackendV2` target.

```{code-cell} ipython3
from qiskit.providers.fake_provider import GenericBackendV2

standard_gates = ["id", "x", "sx", "rz", "cx"]
backend = GenericBackendV2(num_qubits=5, basis_gates=standard_gates, seed=10)
target = backend.target
target.description = "Custom CX target"

qc_target = get_benchmark(
    benchmark="dj",
    level=BenchmarkLevel.NATIVEGATES,
    circuit_size=5,
    target=target,
    opt_level=2,
)
qc_target.draw(output="mpl")
```

## Random and Symbolic Parameters

Variational benchmarks such as QAOA require sets of real parameters. MQT Bench
can either choose random numeric values for you (default) or leave the
parameters symbolic so that you can optimize them later.

### Random Parameters (Default)

By default, MQT Bench samples one angle per parameter in Qiskit's parameter
order, uniformly from 0 to 2π radians. Pass `seed` to reproduce the angles.

```{code-cell} ipython3
qc_random = get_benchmark(benchmark="qaoa", level=BenchmarkLevel.ALG, circuit_size=2)
qc_random.draw(output="mpl")
```

### Symbolic Parameters

Set `random_parameters=False` to keep the parameters symbolic instead of
sampling them.

```{code-cell} ipython3
qc_symbolic = get_benchmark(benchmark="qaoa", level=BenchmarkLevel.ALG, circuit_size=2, random_parameters=False)
qc_symbolic.draw(output="mpl")
```

(output-formats)=

## Output Formats

Choose the format with `OutputFormat` in Python or `--output-format` on the
{ref}`command line <usage-via-the-command-line-interface-cli>`. The CLI prints
text unless you pass `--save`. It always writes binary data to a file.

| Format                                  | CLI value     | File    | Data   |
| --------------------------------------- | ------------- | ------- | ------ |
| {ref}`OpenQASM 3 <openqasm3>` (default) | `qasm3`       | `.qasm` | Text   |
| {ref}`OpenQASM 2 <openqasm2>`           | `qasm2`       | `.qasm` | Text   |
| {ref}`Qiskit QPY <qpy>`                 | `qpy`         | `.qpy`  | Binary |
| {ref}`QIR (LLVM IR) <qir-output>`       | `qir`         | `.ll`   | Text   |
| {ref}`QIR bitcode <qir-output>`         | `qir-bitcode` | `.bc`   | Binary |
| {ref}`CUDA-Q Quake <quake-output>`      | `quake`       | `.mlir` | Text   |

Run this setup once to try any of the export examples with a five-qubit
Deutsch–Jozsa circuit.

```{code-cell} ipython3
from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.output import OutputFormat, save_circuit, write_circuit

qc = get_benchmark("dj", BenchmarkLevel.INDEP, 5)
```

Use {func}`~mqt.bench.output.save_circuit` to write a benchmark to a directory.
It creates the directory if needed, returns `True` on success, and reports write
errors on stderr and returns `False`. Files are replaced only after
serialization succeeds.

{func}`~mqt.bench.output.write_circuit` also accepts an explicit file path or a
stream. Match the stream type to the data in the table. Supply the circuit's
generation level and, for native or mapped circuits, its target. For mapped
circuits, the MQT Bench header lists the directed links in the target's coupling
map. It uses `all-to-all` when every pair of qubits is connected in both
directions.

Circuits returned by `get_benchmark` record the benchmark name, size, level,
compilation settings, and explicitly supplied JSON-serializable factory options
in `qc.metadata["mqt_bench_generation"]`. If parameters were bound, the record
includes `parameter_seed`. Recompiling a circuit preserves its factory options.
Calling a registered custom factory starts a fresh record, even when the factory
reuses a circuit from another benchmark. To recreate a benchmark that uses a
custom gate or state-preparation circuit, keep that object separately.

With MQT Core, `qc.metadata["mqt_bench_compiler"]` also records the compiler
version and options. Its compilation seed is independent of the benchmark seed.

(openqasm2)=

### OpenQASM 2

OpenQASM exports include the generation record in a comment header. OpenQASM 2
and 3 both use the `.qasm` extension, so use different filenames when saving
both formats.

```{code-cell} ipython3
save_circuit(qc, "dj_qasm2", BenchmarkLevel.INDEP, OutputFormat.QASM2)
```

To read the file with Qiskit, enable its legacy instruction set. Some benchmarks
use gates such as `rzz` that the default OpenQASM 2 reader does not recognize.

```{code-cell} ipython3
from qiskit import qasm2

restored = qasm2.load(
    "dj_qasm2.qasm", custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS
)
```

(openqasm3)=

### OpenQASM 3

Write the same circuit to a text stream. This example skips the header comments
when printing the program.

```{code-cell} ipython3
---
mystnb:
  text_lexer: 'qasm3'
---
from io import StringIO

stream = StringIO()
write_circuit(qc, stream, BenchmarkLevel.INDEP)
for line in stream.getvalue().splitlines():
    if not line.startswith("//"):
        print(line)
```

(qpy)=

### QPY

Use QPY to retain the Qiskit circuit and its metadata in a binary file. Some
Qiskit versions can write gates with more than 31 controls but cannot read them
back. For circuits wider than 32 qubits, MQT Bench checks that the installed
Qiskit can load the QPY data before it writes the destination. If the check
fails, `write_circuit` raises `MQTBenchExporterError` and leaves the destination
unchanged.

```{code-cell} ipython3
from pathlib import Path
from pprint import pprint

from qiskit import qpy

path = Path("dj.qpy")
write_circuit(qc, path, BenchmarkLevel.INDEP, OutputFormat.QPY)
with path.open("rb") as file:
    [restored] = qpy.load(file)
pprint(restored.metadata["mqt_bench_generation"])
```
