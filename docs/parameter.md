---
file_format: mystnb
kernelspec:
  name: python3
mystnb:
  number_source_lines: true
---

# Parameter Space

Use {func}`~mqt.bench.get_benchmark` to generate a named benchmark or compile
your own Qiskit circuit.

- **`benchmark` and `circuit_size`**: For a
  {doc}`named benchmark <benchmark_selection>`, supply the size accepted by its
  factory. This is usually the circuit width. For example, `iqpe` uses two
  qubits and runs `circuit_size - 1` iterations. For an existing
  `QuantumCircuit`, omit `circuit_size` or pass `None`.
- **`level` and `target`**: Choose one of the four {doc}`abstraction_levels`.
  `BenchmarkLevel.ALG` returns the algorithmic circuit. `BenchmarkLevel.INDEP`
  optimizes without a hardware target. `BenchmarkLevel.NATIVEGATES` and
  `BenchmarkLevel.MAPPED` require a Qiskit `Target` or an open
  [QDMI device](#qdmi-devices). Native compilation uses its instructions across
  the circuit width. Mapped compilation also uses its physical qubits and
  connectivity.
- **`compiler`** selects `"qiskit"` (default) or `"mqt"` at compilation levels.
- **`opt_level`** sets the Qiskit optimization level from 0 to 3 (default 2).
- **`compiler_options`** accepts MQT Core `CompilationOptions` with
  `compiler="mqt"`.
- **`random_parameters` and `seed`**: By default, MQT Bench binds free circuit
  parameters to random angles. Set `random_parameters=False` to skip this
  binding. Bind the angles before compiling to a target that requires numerical
  rotations, such as `clifford+t`. An explicit `seed` controls parameter binding
  and is passed to named benchmark factories that accept it. Without an explicit
  seed, each factory uses its own default and parameter binding uses seed 10.
- **Benchmark options**: Pass options such as `depth` or `hidden_string` as
  keyword arguments when generating a named benchmark. The
  {doc}`catalogue <benchmark_selection>` links to each factory's options and
  size limits.
- **`generate_mirror_circuit`**: Set to `True` to remove final measurements,
  append the inverse circuit, and measure the active qubits. Choose a circuit
  that can be inverted after its final measurements are removed. Mid-circuit
  measurements and resets, for example, prevent inversion and raise
  `ValueError`. Native mirrors add logical readout even for a gate set without
  measurements. Mapped mirrors require readout on each active physical qubit.
- **`encoding`**: Apply `"steane"` or `"shor"` at `BenchmarkLevel.ALG`, or use
  `""` for no encoding. Other levels ignore this option with a warning. See
  {doc}`error_correction` for examples and export limitations.

## MQT Core compiler

MQT Bench installs MQT Core 4.3 or newer from PyPI. For circuits with only final
measurements, pass `verify=True` to check that compilation preserves the joint
outcome probabilities. Verification does not support resets or
measurement-dependent control flow. MQT Core raises an error if it cannot
establish equivalence.

```{code-cell} ipython3
from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.targets import get_device
from mqt.core.mlir import CompilationOptions, MappingOptions, sample

circuit = get_benchmark(
    "ghz",
    BenchmarkLevel.MAPPED,
    3,
    target=get_device("iqm_crystal_5"),
    compiler="mqt",
    compiler_options=CompilationOptions(seed=17, mapping=MappingOptions(trials=8), verify=True),
)
print(sample(circuit, shots=32, seed=10))
```

With MQT Core, `INDEP` optimizes without a target. `NATIVEGATES` uses the
target's gates and returns logical wire order. `MAPPED` enforces device
constraints and returns physical wires with the original measurement
destinations. Both target levels return circuits without layout metadata.

MQT Bench uses compilation seed `10` and eight mapping trials by default.
`compiler_options` replaces these defaults for the benchmark and any mirror
recompilation. The benchmark `seed` controls circuit generation and parameter
binding.

If you plan to remove the final measurements and reuse the circuit, set
`preserve_unitary=True` in `CompilationOptions`. Otherwise, target compilation
can drop phase gates that leave measurement probabilities unchanged. MQT Bench
protects these phases automatically when you request a mirror.

```bash
mqt-bench --compiler mqt --algorithm ghz --num-qubits 3 \
  --level mapped --target iqm_crystal_5 --compiler-seed 17 --mapping-trials 8 --save
```

MQT Core 4.3.0 requires a continuous synthesis basis such as
`clifford+t+rotations`. With
[MQT Core #4117](https://github.com/munich-quantum-toolkit/core/pull/4117), you
can also compile native gates on discrete targets, for example GHZ on
`clifford+t`. Compilation can still fail if a gate, including one added by
routing, needs synthesis. Use `compiler="qiskit"` at the native gate level to
approximate arbitrary rotations in Clifford+T. To preserve delays, include
`delay` in the target.

For measurement feedback, MQT Core may need to store an earlier result. If your
custom target supports classical assignments, import `Store` from
`qiskit.circuit` and call `target.add_instruction(Store, name="store")`. See the
[target compilation guide] for supported bases and control flow.

MQT Core output filenames contain `_mqt_`. Circuit metadata and QASM/QPY exports
record the compiler version and options, including the verification settings.
They omit local trace file paths.

[target compilation guide]: https://github.com/munich-quantum-toolkit/core/blob/v4.3.0/docs/mlir/target_compilation.md

## QIR output

`qir` writes LLVM text (`.ll`). `qir-bitcode` writes LLVM bitcode (`.bc`). The
CLI prints text to stdout unless you pass `--save`. It always saves bitcode and
prints the file path.

The default `base` profile handles straight-line circuits. Use `adaptive` for
measurement feedback and supported control flow.

```bash
mqt-bench --algorithm ghz_dynamic --num-qubits 3 --level indep \
  --output-format qir-bitcode --qir-profile adaptive
```

In Python, pass `OutputFormat.QIR` or `OutputFormat.QIR_BITCODE` and, for
Adaptive, `qir_profile="adaptive"` to `write_circuit` or `save_circuit`.

Bind free parameters before exporting. QIR export lowers the supplied circuit
through MQT Core. If it contains custom gate calls, compile to native gates
first, for example with `--level nativegates --target ibm_heron`. Lowering can
decompose gates and assign QIR resource identifiers. Run the result with a
runtime that supports the emitted QIS calls, QIR version, and profile.

LLVM text includes the MQT Bench header and QIR exporter version. Bitcode
carries the QIR metadata from MQT Core. To read the exported circuit back, pass
the LLVM text or bitcode bytes to `mqt.core.mlir.QCProgram.from_qir`.

## Quake output

Use `--output-format quake` or `OutputFormat.QUAKE` to export a CUDA-Q Quake
module as MLIR text. MQT Bench writes Quake operations in generic MLIR syntax so
readers can parse them without loading CUDA-Q. Add `--save` to write a `.mlir`
file.

```sh
mqt-bench --algorithm ghz --num-qubits 3 --level nativegates --target ibm_heron --output-format quake
mqt-bench --algorithm ghz --num-qubits 3 --level mapped --target iqm_crystal_5 --output-format quake --save
```

The exporter preserves qubit indices and names each measurement `cN`, where `N`
is the flattened Qiskit classical bit index. It can decompose gates into
equivalent operations on the same wires. It omits barriers and global phase.
Custom instructions cannot reuse Qiskit's standard instruction names. Bind all
parameters first. Use a distinct classical bit per measurement. Classical
control flow and timing instructions are unsupported.

Pass the exported text to `mqt.core.mlir.QCProgram.from_quake` to import the
circuit. The importer requires at least one measurement. Measure each qubit at
most once, after its last operation. MQT Core returns the measured qubits in
allocation order. Before import, record the `cN` names from the exported MLIR to
recover Qiskit's classical bit order when the layout permutes the measurements.

## Native Gate-Set Support

Use `get_gateset(name)` to list the basis gates.
`get_target_for_gateset(name, num_qubits)` builds a target for your circuit
width. Each gate applies to all qubits or qubit pairs of the required size.

```{code-cell} ipython3
:tags: [hide-input]
from mqt.bench.targets import get_gateset, get_available_gateset_names

for name in get_available_gateset_names():
    print(f"{name}: {', '.join(get_gateset(name))}")
```

Gate angles use radians. Rigetti's `rxpi`, `rxpidg`, `rxpi2`, and `rxpi2dg` fix
RX angles to pi, -pi, pi/2, and -pi/2. Fractional Heron and [Forte Enterprise]
targets accept RZZ angles in `[0, pi/2]`. Bind symbolic parameters before
compilation so Qiskit can fold angles into this interval.

## Synthetic routing benchmarks

Use `generate_routing_benchmark` to test a router on a circuit with a known
optimal layout. MQT Bench hides the layout by randomly permuting the wires. Give
the circuit to the router and keep the layout for comparison.

```{code-cell} ipython3
from mqt.bench.synthetic import generate_routing_benchmark
from mqt.bench.targets import get_device
from qiskit import transpile

device = get_device("iqm_crystal_20")
circuit, layout = generate_routing_benchmark(device, depth=10, seed=42)
mapped = transpile(
    circuit, target=device, initial_layout=layout, routing_method="none", optimization_level=0
)
print(mapped.depth())
```

MQT Bench adapts the depth guarantee from [QUEKO, Algorithm 1]. In QUEKO, each
gate in the chain shares a qubit with the previous gate. The shared qubit can
change along the chain. QUEKO then adds gates to reach specified densities of
one- and two-qubit gates.

MQT Bench fixes one wire for the whole chain. In each layer it first places a
gate on that wire, then adds native gates on disjoint sites until no more fit.
The available placements determine the gate densities. The generator binds free
parameters to pi/4 when the target accepts that angle.

In this example, ten gates act on the same wire, so a router that preserves the
gates and their order needs at least ten layers. The returned layout achieves
this depth without swaps. The guarantee excludes gate cancellation and
resynthesis.

For a workload that alternates single-qubit rotations with layers of entanglers,
use [MQT Core's routing benchmark]. It uses a different schedule, so the same
seed produces different circuits.

[MQT Core's routing benchmark]: https://github.com/munich-quantum-toolkit/core/blob/v4.3.0/docs/benchmarks.md#benchmark-qubit-routing
[QUEKO, Algorithm 1]: https://arxiv.org/pdf/2002.09783#page=9

## Device Support

Use `get_device(name)` to obtain a fresh target for mapped compilation.
`get_available_device_names()` lists the models available in your installation.
All built-in models work offline without provider packages or credentials. IBM
models use Qiskit's `GenericBackendV2` with a fixed seed for synthetic
calibration. Fractional Heron shares Heron's connectivity and adds RX and RZZ
gates.

When an offline model includes a provider report, MQT Bench uses each gate's
duration and error for the selected qubits. For missing values it tries the
provider's device-wide values for that gate, then the catalog estimates. Unknown
values remain `None`.

Forte and Forte Enterprise share a gate set. The catalog limits RZZ angles to
`[0, pi/2]` only for Forte Enterprise. A Braket report applies that limit to
Forte as well. Check `target.gate_has_angle_bounds("rzz")` when comparing
results across releases. Folding angles into this interval can add single-qubit
gates.

| Device                     | Architecture                  |
| -------------------------- | ----------------------------- |
| `aqt_ibex_12`              | IBEX Q1, all-to-all           |
| `ibm_heron_156`            | Heron, heavy-hex              |
| `ibm_heron_156_fractional` | Heron with [fractional gates] |
| `ibm_nighthawk_120`        | Nighthawk, 12-by-10 grid      |
| `ionq_forte_36`            | Forte, all-to-all             |
| `ionq_forte_enterprise_36` | Forte Enterprise, all-to-all  |
| `iqm_crystal_5`            | IQM Spark                     |
| `iqm_crystal_20`           | Garnet                        |
| `iqm_crystal_54`           | Emerald                       |
| `iqm_sirius_16`            | Sirius, logical all-to-all CZ |
| `quantinuum_h2_56`         | H2, all-to-all                |
| `rigetti_cepheus_108`      | [Cepheus], 12-by-9 grid       |

The [Sirius] model uses IQM's [simplified architecture] and has no measured
calibrations. Its CZ gates omit the MOVE operations through the shared
resonator. Use IQM's transpiler to insert them before execution.

### QDMI devices

Pass an open gate-model device directly as `target` at the native or mapped
level or to `generate_routing_benchmark`. This example uses a local model from
MQT Core.

```{code-cell} ipython3
from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.core.qdmi.builtin_driver import open_device

device = open_device("mqt.sc.default")
circuit = get_benchmark("ghz", BenchmarkLevel.MAPPED, 3, target=device)
print(circuit.count_ops())
```

MQT Bench reads a fresh hardware snapshot for each call and submits no job. To
reuse the same snapshot across benchmarks, call
`mqt.bench.targets.get_target_for_qdmi(device)` once and pass the resulting
Qiskit target to either function. The target includes native gate placements,
available calibration and angle bounds. Control flow and execution directives
depend on the program format and are outside this hardware snapshot.

Use a gate-model device with one site per qubit numbered from zero. The driver
must expose placement and parameter restrictions through standard QDMI
properties. Drivers that encode restrictions only in custom metadata can produce
incomplete targets. For Sirius, use the logical model above.

MQT Core assigns separate Qiskit target keys to different fixed angles of the
same gate. Compiled circuits use the device's gate name and reported angles,
such as `rx` with `±π/2` or `±π` on Rigetti. Qiskit can merge two native
rotations into an unsupported angle at optimization levels 2 and 3. If the
output fails validation on a target with fixed angles, MQT Bench retries at
level 1.

MQT Bench also supports RZZ rotations restricted to `[0, π/2]`. Bind angles
before compiling with Qiskit. If the device lacks the single-qubit gates needed
to fold an angle into this range, MQT Bench splits the rotation into several
supported RZZ gates. The QDMI adapter rejects other angle intervals and requires
a free phase for GPI and GPI2.

MQT Bench defines IonQ's GPI and GPI2 gates with the same angles and global
phases as MQT Core. Direct IQM CZ links work in both directions. On Braket,
virtual Z rotations on IBEX and Forte have zero duration and error when both
values are missing. For custom device IDs, select these conventions explicitly
with `provider="iqm"` or `provider="braket"`. If MQT Bench adds a virtual RZ
that the driver omits, the original device target can reject that gate during
export.

Other local MQT Core models include `mqt.sc.ibm.heron`, `mqt.sc.ibm.nighthawk`,
`mqt.sc.iqm.garnet` and `mqt.sc.iqm.emerald`. With MQT Core 4.3.0, use
`compiler="qiskit"` for devices from `mqt.core.ddsim.open_device()`.
[MQT Core #4049](https://github.com/munich-quantum-toolkit/core/pull/4049)
adds support for importing DDSIM’s controlled gates with `compiler="mqt"`.

For a local [IBM QDMI mock], install `ibm-qdmi[mock]==1.1.1` and translate its
connection options to the MQT Core session parameters.

```python
from ibm.qdmi.mock import connection
from mqt.bench.targets import get_target_for_qdmi
from mqt.core.qdmi import CustomSessionParameter
from mqt.core.qdmi.builtin_driver import open_device

options = connection("fake_aachen")  # or "fake_berlin"
options["custom_parameters"] = {
    CustomSessionParameter.CUSTOM1: options.pop("custom1"),
    CustomSessionParameter.CUSTOM2: options.pop("custom2"),
}
target = get_target_for_qdmi(open_device("ibm.default", **options))
```

[Cepheus]: https://aws.amazon.com/blogs/quantum-computing/amazon-braket-launches-rigetti-cepheus-1-108q-superconducting-device/
[fractional gates]: https://quantum.cloud.ibm.com/docs/en/guides/fractional-gates
[Forte Enterprise]: https://www.ionq.com/quantum-systems/forte-enterprise
[IBM QDMI mock]: https://github.com/munich-quantum-software/ibm-qdmi-device/blob/v1.1.1/docs/qiskit.md
[simplified architecture]: https://docs.iqm.tech/iqm-client/api/iqm.iqm_client.transpile.html
[Sirius]: https://iqm.tech/blog/quantum-chemistry-in-the-cloud-kvantifys-qdk-on-iqm-resonance/
