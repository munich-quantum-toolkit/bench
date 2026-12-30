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

Compare a five-qubit Deutsch–Jozsa circuit at four {doc}`abstraction_levels`.
Run the examples in order after {doc}`installing MQT Bench <installation>`.

## Algorithmic Level

The first example runs in a terminal with the standard installation.

```{code-cell} ipython3
:tags: [hide-output]
from mqt.bench import (
    BenchmarkLevel,
    get_benchmark,
)

qc = get_benchmark(
    "dj", BenchmarkLevel.ALG, 5
)
print(qc.draw(output="text"))
```

For the figures below, install Qiskit's visualization dependencies in the same
environment and run the examples in a notebook.

```sh
python -m pip install "qiskit[visualization]"
```

With uv, use `uv pip install "qiskit[visualization]"`. Select a figure to open
it at full size.

For a text diagram, change `output="mpl"` to `output="text"` in the circuit's
`draw` call and print the result. Keep `idle_wires=False` in the mapped examples
to hide unused qubits.

```{code-cell} ipython3
---
mystnb:
  image:
    alt: Four input qubits and one output qubit pass through a single oracle gate.
    width: 100%
---
qc.draw(output="mpl")
```

The oracle appears as one gate. Only the four input qubits are measured.

## Target-independent Level

```{code-cell} ipython3
---
mystnb:
  image:
    alt: The optimized circuit still contains the oracle on five logical qubits.
    width: 100%
---
qc_target_independent_level = get_benchmark(
    "dj", BenchmarkLevel.INDEP, 5
)
qc_target_independent_level.draw(output="mpl")
```

The compiler can combine gates without choosing a device or a native gate set.

## Target-dependent Native Gates Level

```{code-cell} ipython3
---
mystnb:
  image:
    alt: Single-qubit gates and controlled Z gates replace the oracle on five wires.
    width: 100%
---
from mqt.bench.targets import get_target_for_gateset

native = get_benchmark(
    "dj", BenchmarkLevel.NATIVEGATES, 5,
    target=get_target_for_gateset("ibm_heron", 5),
)
native.draw(output="mpl")
```

The circuit now uses only IBM Heron instructions. Gates can still connect any
pair of logical qubits.

(mapped-level)=

## Target-dependent Mapped Level

```{code-cell} ipython3
---
mystnb:
  image:
    alt: Two-qubit gates connect neighboring physical qubits on IBM Heron.
    width: 100%
---
from mqt.bench.targets import get_device

device = get_device("ibm_heron_156")
mapped = get_benchmark(
    "dj", BenchmarkLevel.MAPPED, 5, target=device
)
mapped.draw(output="mpl", idle_wires=False)
```

The wire labels now show the physical qubits. Routing can introduce extra wires
to satisfy the device's connectivity.

## Mirror Circuits

A mirror circuit runs the benchmark followed by its inverse. From an all-zero
input, the ideal measurement on every active qubit is zero. The benchmark must
be invertible after removing its final measurements. Use
`generate_mirror_circuit=True` to generate the mapped example as a mirror.

```{code-cell} ipython3
---
mystnb:
  image:
    alt: The mapped circuit and its inverse precede the final measurements.
    width: 100%
---
mirrored = get_benchmark(
    "dj", BenchmarkLevel.MAPPED, 5,
    target=device,
    generate_mirror_circuit=True,
)
mirrored.draw(output="mpl", idle_wires=False)
```

(self-defined-circuits)=

(custom-circuits)=

## Custom Circuits

Pass a Qiskit `QuantumCircuit` to `get_benchmark` and omit `circuit_size`. This
example compiles a Bell circuit to the native gate set of IBM Heron.

```{code-cell} ipython3
---
mystnb:
  image:
    alt: A Bell pair prepared with native single-qubit gates and a controlled Z.
    width: 100%
---
from qiskit import QuantumCircuit

bell_input = QuantumCircuit(2)
bell_input.h(0)
bell_input.cx(0, 1)

bell = get_benchmark(
    bell_input, BenchmarkLevel.NATIVEGATES,
    target=get_target_for_gateset("ibm_heron", 2),
)
bell.draw(output="mpl")
```

(self-defined-targets)=

(custom-targets)=

## Custom Targets

Pass your own Qiskit `Target` to select a different gate set. Here the native
level uses the instructions from a five-qubit `GenericBackendV2` target.

```{code-cell} ipython3
---
mystnb:
  image:
    alt: The compiler uses CX gates for the oracle on the custom target.
    width: 100%
---
from qiskit.providers.fake_provider import GenericBackendV2

standard_gates = ["id", "x", "sx", "rz", "cx"]
backend = GenericBackendV2(
    num_qubits=5, basis_gates=standard_gates, seed=10
)
target = backend.target
target.description = "Custom CX target"

custom = get_benchmark(
    "dj", BenchmarkLevel.NATIVEGATES, 5, target=target
)
custom.draw(output="mpl")
```

## Random and Symbolic Parameters

Variational benchmarks such as QAOA require sets of real parameters. MQT Bench
can either choose random numeric values for you (default) or leave the
parameters symbolic so that you can optimize them later.

### Random Parameters (Default)

By default, MQT Bench samples one angle per parameter in Qiskit's parameter
order, uniformly from 0 to 2π radians. Pass `seed` to reproduce the angles.

```{code-cell} ipython3
---
mystnb:
  image:
    alt: The two QAOA layers show numerical rotation angles on both qubits.
    width: 100%
---
bound = get_benchmark("qaoa", BenchmarkLevel.ALG, 2)
bound.draw(output="mpl")
```

### Symbolic Parameters

Set `random_parameters=False` to keep the parameters symbolic instead of
sampling them.

```{code-cell} ipython3
---
mystnb:
  image:
    alt: The same QAOA layers show variables for the cost and mixer angles.
    width: 100%
---
symbolic = get_benchmark(
    "qaoa", BenchmarkLevel.ALG, 2, random_parameters=False
)
symbolic.draw(output="mpl")
```

## Output Formats

Use {func}`~mqt.bench.output.save_circuit` to write a benchmark to a directory.
It creates the directory if needed, returns `True` on success, and reports write
errors on stderr and returns `False`. Files are replaced only after
serialization succeeds.

{func}`~mqt.bench.output.write_circuit` also accepts an explicit file path or a
stream. Use a text stream for OpenQASM and a binary stream for QPY. Supply the
circuit's generation level and, for native or mapped circuits, its target. For
mapped circuits, the MQT Bench header lists the directed links in the target's
coupling map. It uses `all-to-all` when every pair of qubits is connected in
both directions.

Circuits returned by `get_benchmark` record the benchmark name, size, level,
compilation settings, and explicitly supplied JSON-serializable factory options
in `qc.metadata["mqt_bench_generation"]`. If parameters were bound, the record
includes `parameter_seed`. Recompiling a circuit preserves its factory options.
Calling a registered custom factory starts a fresh record, even when the factory
reuses a circuit from another benchmark. To recreate a benchmark that uses a
custom gate or state-preparation circuit, keep that object separately.

With MQT Core, `qc.metadata["mqt_bench_compiler"]` also records the compiler
version and options. Its compilation seed is independent of the benchmark seed.

### OpenQASM2

OpenQASM exports include the generation record in a comment header. OpenQASM 2
and 3 both use the `.qasm` extension, so use different filenames when saving
both formats.

```{code-cell} ipython3
from mqt.bench.output import OutputFormat, save_circuit

save_circuit(qc_target_independent_level, "dj_qasm2", BenchmarkLevel.INDEP, OutputFormat.QASM2)
```

To read the file with Qiskit, enable its legacy instruction set. Some benchmarks
use gates such as `rzz` that the default OpenQASM 2 reader does not recognize.

```{code-cell} ipython3
from qiskit import qasm2

restored = qasm2.load("dj_qasm2.qasm", custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
```

### OpenQASM3

OpenQASM 3 is the default output format. The same circuit can also be written to
a stream:

```{code-cell} ipython3
---
mystnb:
  text_lexer: 'qasm3'
---
from io import StringIO
from mqt.bench.output import write_circuit

stream = StringIO()
write_circuit(qc_target_independent_level, stream, BenchmarkLevel.INDEP)
print(stream.getvalue())
```

### QPY

Use QPY to retain the Qiskit circuit and its metadata in a binary file. Some
Qiskit versions can write gates with more than 31 controls but cannot read them
back. For circuits wider than 32 qubits, MQT Bench checks that the installed
Qiskit can load the QPY data before it writes the destination. If the check
fails, `write_circuit` raises `MQTBenchExporterError` and leaves the destination
unchanged.

```{code-cell} ipython3
from pathlib import Path

from qiskit import qpy

path = Path("dj.qpy")
write_circuit(qc_target_independent_level, path, BenchmarkLevel.INDEP, OutputFormat.QPY)
with path.open("rb") as file:
    [restored] = qpy.load(file)
print(restored.metadata["mqt_bench_generation"])
```
