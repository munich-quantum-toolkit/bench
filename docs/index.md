(welcome-to-mqt-bench-s-documentation)=
(welcome-to-mqt-benchs-documentation)=

# MQT Bench

Generate quantum circuits to benchmark compilers and simulators. Compare the
same algorithm at four levels, from the original circuit to its mapping on a
device.

:::{container} bench-start

- [Generate online](https://mqt-bench.app/)
- {doc}`Python quickstart <quickstart>`
- {doc}`Benchmark catalogue <benchmark_selection>`

:::

## A three-qubit GHZ circuit

{doc}`Install MQT Bench <installation>` to generate a circuit in Python or
export OpenQASM 3 from the command line.

:::::{container} bench-example

::::{tab-set}

:::{tab-item} Python

```python
import mqt.bench as mb

level = mb.BenchmarkLevel.ALG
qc = mb.get_benchmark("ghz", level, 3)
print(qc.draw(output="text"))
```

:::

:::{tab-item} Command line

```sh
mqt-bench --algorithm ghz \
  --num-qubits 3 --level alg \
  --output-format qasm3
```

:::

::::

```{image} /_static/ghz.svg
:alt: A Hadamard on qubit 2, then CX gates from 2 to 1 and from 1 to 0, followed by measurements of all three qubits.
```

:::::

An ideal measurement returns `000` or `111` with equal probability.

## Plan a benchmark

:::{container} bench-paths

{doc}`Abstraction levels <abstraction_levels>`
: Compare the original circuit with its optimized and mapped forms.

[Devices](parameter.md#device-support) and [gate sets](parameter.md#native-gate-set-support)
: Choose a hardware model for offline compilation.

[Output formats](quickstart.md#output-formats)
: Save circuits for use in other tools.

:::

See the {doc}`Python API <api/mqt/bench/index>` and
[CLI options](usage.md#cli-options) for details. For research use, see
{doc}`papers and citations <references>` and the
[PennyLane dataset](https://pennylane.ai/datasets/single-dataset/mqt-bench).

```{toctree}
:hidden: true

Overview <self>
```

```{toctree}
:caption: User Guide
:glob:
:hidden:
:maxdepth: 1

installation
quickstart
Benchmark catalogue <benchmark_selection>
Usage guide <usage>
abstraction_levels
Parameters and targets <parameter>
error_correction
references
CHANGELOG
UPGRADING
```

```{toctree}
:caption: Developers
:glob:
:hidden:
:maxdepth: 1

contributing
ai_usage
tooling
support
```

```{toctree}
:caption: Python API Reference
:glob:
:hidden:
:maxdepth: 3

api/mqt/bench/index
```

## Contributors and Supporters

MQT Bench is part of the {doc}`Munich Quantum Toolkit (MQT) <mqt:index>`. The
[Chair for Design Automation](https://www.cda.cit.tum.de/) at the
[Technical University of Munich](https://www.tum.de/) and [MQSC](https://mq.sc)
develop MQT Bench. It is part of the
[Munich Quantum Software Stack (MQSS)](https://www.munich-quantum-valley.de/research/research-areas/mqss)
ecosystem, which is being developed as part of the
[Munich Quantum Valley (MQV)](https://www.munich-quantum-valley.de) initiative.

<div style="margin-top: 0.5em">
<div class="only-light" align="center">
  <img src="https://raw.githubusercontent.com/munich-quantum-toolkit/.github/refs/heads/main/docs/_static/mqt-logo-banner-light.svg" width="90%" alt="MQT Banner">
</div>
<div class="only-dark" align="center">
  <img src="https://raw.githubusercontent.com/munich-quantum-toolkit/.github/refs/heads/main/docs/_static/mqt-logo-banner-dark.svg" width="90%" alt="MQT Banner">
</div>
</div>

Thank you to all the contributors who have helped make MQT Bench a reality!

<p align="center">
<a href="https://github.com/munich-quantum-toolkit/bench/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=munich-quantum-toolkit/bench" alt="MQT Bench contributors" />
</a>
</p>

The MQT will remain free, open-source, and permissively licensed—now and in the
future. We are firmly committed to keeping it open and actively maintained for
the quantum computing community.

To support this endeavor, please consider:

- Starring and sharing our repositories:
  <https://github.com/munich-quantum-toolkit>
- {doc}`Contributing <contributing>` code, documentation, tests, or examples via
  issues and pull requests
- Citing the MQT in your publications (see {doc}`References <references>`)
- Using the MQT in research and teaching, and sharing feedback and use cases
- Sponsoring us on GitHub:
  <https://github.com/sponsors/munich-quantum-toolkit>

<p align="center">
<iframe src="https://github.com/sponsors/munich-quantum-toolkit/button" title="Sponsor munich-quantum-toolkit" height="32" width="114" style="border: 0; border-radius: 6px;"></iframe>
</p>
