<!-- Entries in each category are sorted by merge time, with the latest PRs appearing first. -->

# Changelog

All notable changes to this project will be documented in this file.

The format is based on a mixture of
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
[Common Changelog](https://common-changelog.org). This project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html), with the exception
that minor releases may include breaking changes.

## [Unreleased]

### Added

- ✨ Pass an open QDMI device to `get_benchmark()` or
  `generate_routing_benchmark()`, or reuse its Qiskit target with
  `get_target_for_qdmi()`. Preserve fixed angles and the device time step when
  adapting gate placements ([#1216]) ([**@simon1hofmann**], [**@burgholzer**])
- ✨ Compile offline for IonQ Forte Enterprise and the logical IQM Sirius model
  ([#1228]) ([**@simon1hofmann**])
- ✨ Query compact ideal measurement distributions for GHZ, W states,
  Bernstein-Vazirani, Deutsch-Jozsa, exact phase estimation and Grover ([#1220])
  ([**@simon1hofmann**], [**@grageragarces**])
- ✨ Export bound circuits as CUDA-Q Quake MLIR from Python and the CLI
  ([#1219]) ([**@simon1hofmann**])
- ✨ Generate synthetic routing benchmarks with a known optimal layout and depth
  for a Qiskit target ([#1218]) ([**@simon1hofmann**])
- ✨ Generate Clifford sequences and measure survival probabilities with a
  Qiskit V2 sampler ([#1217]) ([**@simon1hofmann**])

### Changed

- ⚡ Check mapped circuits faster with Qiskit’s native gate validation ([#1216])
  ([**@simon1hofmann**], [**@burgholzer**])
- ✨ Compile native gates on discrete targets such as Clifford+T when the
  installed MQT Core supports them ([#1243]) ([**@burgholzer**])
- ⬆️ Require MQT Core 4.3 or newer. Record verification and phase preservation
  settings in compiler metadata and keep terminal phase gates in MQT Core
  mirrors ([#1243]) ([**@simon1hofmann**], [**@burgholzer**])
- ⚡ Reuse the circuit graph to remove final measurements and find active qubits
  faster when building mirrors ([#1243]) ([**@simon1hofmann**],
  [**@burgholzer**])
- ⚡ Build GHZ circuits faster by adding the CX chain in one call ([#1237])
  ([**@simon1hofmann**])
- ⚡ Use `all-to-all` in export headers for fully connected coupling maps
  ([#1237]) ([**@simon1hofmann**])
- ♻️ Use `get_device()` in place of vendor-specific device factories. The
  offline catalog preserves existing device names ([#1228])
  ([**@simon1hofmann**])
- ♻️ Use `get_gateset()` in place of vendor-specific gate set factories. Import
  IonQ gates and IBM fractional gate helpers from `mqt.bench.targets.gatesets`
  ([#1227]) ([**@simon1hofmann**])
- ⚡ Reduce setup time for native gate sets and for mapping to IonQ, Rigetti and
  fractional Heron targets ([#1227]) ([**@simon1hofmann**])
- ⚡ Skip graph construction for QAOA circuits with zero layers ([#1210])
  ([**@simon1hofmann**])
- ⚡ Speed up circuit generation for repeated quantum walk steps and mirror
  circuits ([#1199]) ([**@simon1hofmann**])
- ⚡ Speed up QAOA circuit construction by batching gates in each layer
  ([#1166]) ([**@simon1hofmann**])
- ⬆️ Update [munich-quantum-toolkit/workflows] to `v3.0.0` ([#1179])
  ([**@denialhaag**])
- ⬆️ Require Python 3.11.5 or newer ([#1164]) ([**@simon1hofmann**])

### Fixed

- 🐛 Reject unsupported symbolic functions in OpenQASM 3 exports before writing
  the circuit ([#1243]) ([**@simon1hofmann**])
- 🐛 Export circuits when the benchmark size is a NumPy integer ([#1237])
  ([**@simon1hofmann**])
- 🐛 Record the custom benchmark's name and settings when its factory reuses a
  circuit from another benchmark ([#1236]) ([**@simon1hofmann**])
- 🐛 Report invalid rotation and entanglement gate lists as CLI usage errors
  ([#1236]) ([**@simon1hofmann**])
- 🐛 Check that Qiskit can read wide QPY exports before writing to a stream or
  replacing an existing file ([#1235]) ([**@simon1hofmann**])
- 🐛 Keep phase gates before readout in Qiskit mirror circuits ([#1216])
  ([**@simon1hofmann**])
- 🐛 Respect fixed gate angles in native and mapped Qiskit circuits. Check gate
  and readout restrictions on each physical qubit when mapping benchmarks,
  including mirror circuits ([#1216]) ([**@simon1hofmann**])
- 🐛 Bind free angles in controlled rotations when generating synthetic routing
  benchmarks ([#1216]) ([**@simon1hofmann**])
- 🐛 Correct the phases of controlled rotations in amplitude estimation.
  Regenerate wide `ae` circuits and their reference results ([#1209])
  ([**@simon1hofmann**])
- 🐛 Use the Z feature map for one-qubit QNN circuits and the ZZ feature map for
  wider circuits ([#1210], [#1173]) ([**@simon1hofmann**],
  [**@witold-andelie**])
- 🐛 Keep multiline compiler metadata in comments in OpenQASM and QIR text
  ([#1213]) ([**@simon1hofmann**])
- 🐛 Report invalid sizes, boolean flags, and circuit options as CLI usage
  errors ([#1213]) ([**@simon1hofmann**])
- 🐛 Keep cached custom circuits and their metadata intact across benchmark
  calls ([#1211]) ([**@simon1hofmann**])
- 🐛 Allow MQT Core to compile mirrors with no active qubits ([#1211])
  ([**@simon1hofmann**])
- 🐛 Preserve loop jumps when compiling for IBM Heron and Nighthawk devices
  ([#1212]) ([**@simon1hofmann**])
- 🐛 Preserve physical qubit placement when mirroring Qiskit-mapped circuits
  ([#1167]) ([**@simon1hofmann**])
- 🐛 Export amplitude-estimation circuits to OpenQASM and avoid numerical
  failures when constructing larger instances ([#1165]) ([**@simon1hofmann**])
- 🐛 Fix the iteration count calculation for wide structured Grover circuits
  ([#1165]) ([**@simon1hofmann**])
- 🐛 Reject custom benchmark, gate-set, and device names that match built-ins
  regardless of import order ([#1168]) ([**@simon1hofmann**])

### Removed

- 🔥 Remove the attributes for querying the version of the Python package
  ([#1191]) ([**@denialhaag**])

## [2.4.0] - 2026-11-13

_If you are upgrading: please see [`UPGRADING.md`](UPGRADING.md#240)._

### Added

- ✨ Add Shor and Steane encoding at algorithm level ([#930])
  ([**@Felix-Gundlach**], [**@emilkanic0909**], [**@SalehAlsherif**])
- ✨ Add QIR text and bitcode export with Base and Adaptive profiles ([#1094])
  ([**@simon1hofmann**], [**@burgholzer**])
- ✨ Add MQT Core compilation for target-independent, native-gate, and mapped
  circuits via `compiler="mqt"` or `--compiler mqt` ([#1027])
  ([**@simon1hofmann**], [**@burgholzer**])
- ✨ Add Quantum Metropolis Sampling benchmark with a repeat-until-success
  rejection loop ([#1053]) ([**@algovista-collab**])
- ✨ Expose benchmark options, seeds, and catalogues in the CLI; record
  generation settings in circuit metadata and export headers ([#1115])
  ([**@simon1hofmann**])
- ✨ Add Simon's algorithm benchmark ([#1079]) ([**@gautham0104-neitizen**])
- ✨ Add fractional IBM Heron targets with bounded RZZ angles ([#1087])
  ([**@burgholzer**], [**@simon1hofmann**])
- ✨ Add the IBM Nighthawk 120-qubit device and CZ gate set ([#1085])
  ([**@burgholzer**])
- ✨ Add the AQT IBEX 12-qubit device and native gate set ([#1084])
  ([**@burgholzer**])
- ✨ Add `SPDX-License-Identifier: MIT` to generated circuit headers ([#1083])
  ([**@simon1hofmann**])
- ✨ Add Bell-pair benchmark ([#1071]) ([**@NiranjanRSoorej06**])
- ✨ Add quantum teleportation benchmark ([#1045]) ([**@AsharHusain**])
- 👷 Enable testing on Python 3.15 ([#1054]) ([**@denialhaag**])
- ✨ Add ML-QAE benchmark ([#1044]) ([**@algovista-collab**])
- ✨ Add Superdense Coding benchmark ([#1037]) ([**@Anshu666666**])

### Changed

- ⬆️ Require MQT Core 4.2 and use its published wheels ([#1151])
  ([**@simon1hofmann**])
- ♻️ Return fresh gate sets and devices on each lookup. Custom factories must
  return independently mutable results ([#1133], [#1125]) ([**@simon1hofmann**])
- ⚡ Speed up parameter binding, IQPE, Quantum Metropolis, HRS multipliers, and
  graph-state construction ([#1131], [#1119]) ([**@simon1hofmann**])
- ⬆️ Require Qiskit 2.5.2 and NumPy 2 ([#1122]) ([**@simon1hofmann**])
- ✨ Use gridsynth and target-aware optimization for native Clifford+T
  compilation ([#1122], [#1081]) ([**@simon1hofmann**])
- ✨ Replace Rigetti Ankaa with 108-qubit Cepheus (`rigetti_cepheus_108`) and
  switch Rigetti targets to CZ gates ([#1095], [#1086]) ([**@simon1hofmann**],
  [**@burgholzer**])
- ✨ Measure arithmetic sums and products in `result`, excluding input and
  helper qubits ([#1065]) ([**@simon1hofmann**])

### Fixed

- 🐛 Preserve mirror layouts and active qubits, avoid register-name collisions,
  and keep measurements when inversion fails ([#1136], [#1124], [#1052])
  ([**@simon1hofmann**])
- 🐛 Preserve construction options and mirror provenance across recompilation;
  handle custom target names and multiline QASM descriptions ([#1124], [#1118],
  [#1117]) ([**@simon1hofmann**])
- 🐛 Avoid numerical errors from full rotations in large `rg_qft_multiplier`
  circuits ([#1123]) ([**@simon1hofmann**])
- 🐛 Validate benchmark sizes, depths, repetitions, graph degrees, and factory
  options ([#1123], [#1118], [#1108], [#1106], [#1098]) ([**@simon1hofmann**],
  [**@jyothikacodes**], [**@NiranjanRSoorej06**])
- 🐛 Correct HHL solutions and exports, IQPE phase results, and fixed-width VBE
  addition; preserve caller random state ([#1109]) ([**@simon1hofmann**])
- 🐛 Preserve logical permutations in unmapped QASM exports; ignore
  connectivity, calibration, and device capacity in native compilation. Keep
  coupling-map headers stable across Qiskit versions ([#1116], [#1069], [#1067])
  ([**@simon1hofmann**], [**@burgholzer**], [**@denialhaag**])
- 🐛 Preserve existing files when export fails, create output directories, and
  report CLI argument and export errors on stderr ([#1115])
  ([**@simon1hofmann**])
- 🐛 Select Clifford+T synthesis from target capabilities; preserve its basis,
  classical data, and permutations through loops and mirrors ([#1110], [#1093],
  [#1047]) ([**@simon1hofmann**], [**@burgholzer**])
- 🐛 Preserve global phases when compiling and mirroring native IonQ and Rigetti
  gates ([#1086]) ([**@burgholzer**], [**@simon1hofmann**])
- 📝 Fix API links and concurrent notebook execution ([#1088])
  ([**@burgholzer**])
- 🐛 Preserve caller-provided circuits during benchmark generation ([#1077])
  ([**@AthulKampiyil**])
- 🐛 Default optimization level to 2 and require target for native gates and
  mapped levels in CLI ([#1076]) ([**@jyothikacodes**])
- 🐛 Restore final measurements on all qubits in QAOA benchmarks ([#1059])
  ([**@flowerthrower**])
- 🐛 Support two-qubit quantum walks with and without structured loops ([#1052])
  ([**@simon1hofmann**])
- 🐛 Expose `__version__` and `__version_tuple__` at the package root ([#1031])
  ([**@algovista-collab**])

### Removed

- 🔥 Stop installing the OpenQASM 3 importer by default ([#1120])
  ([**@simon1hofmann**])
- 🔥 Remove the unused scikit-learn dependency ([#1114]) ([**@simon1hofmann**])
- 🔥 Remove the `ionq_aria` gate set and `ionq_aria_25` device ([#1086])
  ([**@burgholzer**], [**@simon1hofmann**])
- 🔥 Remove retired IBM Falcon, Eagle, and 133-qubit Heron models ([#1089])
  ([**@burgholzer**])

## [2.3.0] - 2026-09-12

_If you are upgrading: please see [`UPGRADING.md`](UPGRADING.md#230)._

### Added

- ✨ Add optional structured loops to Grover's algorithm and quantum walk
  ([#997]) ([**@flowerthrower**])

### Changed

- ⬆️ Raise the minimum Qiskit version from 2.0.0 to 2.1.0 ([#1024])
  ([**@denialhaag**])
- 🔥 Drop support for Python 3.10 ([#999]) ([**@denialhaag**])
- 🍎 Stop testing on x86 macOS systems ([#999]) ([**@denialhaag**])

### Removed

- 🔥 Remove the `create_mqt_bench_zip` and `generate_mqt_bench` console scripts,
  whose target modules no longer exist ([#1011]) ([**@cnYui**])

## [2.2.3] - 2026-07-07

### Added

- ✨ Add Dynamic Quantum Fourier Transform benchmark ([#946])
  ([**@flowerthrower**])
- ✨ Add Iterative Quantum Phase Estimation (IQPE) benchmark ([#925])
  ([**@johanneswittmann9**])

### Fixed

- 🐛 Seed `GenericBackendV2` used by `get_target_for_gateset` to ensure
  reproducibility ([#952]) ([**@denialhaag**])
- 🐛 Make IQM Crystal device connectivity bidirectional ([#914])
  ([**@flowerthrower**])

## [2.2.2] - 2026-04-20

### Fixed

- 🚸 Fix compatibility with Qiskit 2.4 ([#895]) ([**@burgholzer**])

## [2.2.1] - 2026-03-23

Rerelease of 2.2.0: no code changes. The CD pipeline failed for v2.2.0 and
release artifacts are immutable, so this patch version republishes the same
release contents.

## [2.2.0] - 2026-03-23

_If you are upgrading: please see [`UPGRADING.md`](UPGRADING.md#220)._

### Added

- ✨ Add support for compiling `if_test` for all gatesets and devices ([#805])
  ([**@adnathanail**])
- ✨ Add benchmark for dynamical GHZ state generation ([#816]) ([**@TomasVF**])
- ✨ Add Shor's 9 Qubit Code benchmark ([#803]) ([**@adnathanail**])
- ✨ Add 7 Qubit Steane Code benchmark ([#814]) ([**@adnathanail**])

### Changed

- 🏷️ Replace `mypy` with `ty` for static type checking ([#794])
  ([**@burgholzer**])
- ⬆️ Increase minimum Qiskit version to 2.0.0 ([#803]) ([**@adnathanail**])

### Fixed

- 🐛 Fixed `num_state_qubits` calculation in `multiplier` and
  `vbe_ripple_carry_adder` circuits ([#865]) ([**@simon1hofmann**])

## [2.1.0] - 2025-10-18

_If you are upgrading: please see [`UPGRADING.md`](UPGRADING.md#210)._

### Added

- 👷 Enable testing on Python 3.14 ([#705]) ([**@denialhaag**])

### Changed

- ✨ Expose seed of graphstate generation ([#731]) ([**@ystade**])

### Fixed

- 🐛 Fix layout preservation and ensure native gate compliance for mirror
  circuit generation ([#709]) ([**@soroushfathi**], [**@burgholzer**])

### Removed

- 🔥 Drop support for Python 3.9 ([#671]) ([**@denialhaag**])

## [2.0.1] - 2025-07-28

### Changed

- 🎨 Rename CLI from `mqt.bench.cli` to `mqt-bench` ([#625]) ([**@burgholzer**],
  [**@nquetschlich**])
- 📝 Rewrite the usage documentation to include the CLI ([#625])
  ([**@burgholzer**], [**@nquetschlich**])

## [2.0.0] - 2025-06-24

_If you are upgrading: please see [`UPGRADING.md`](UPGRADING.md#200)._

### Added

- ✨ Add mirror circuit option for all benchmarks ([#577], [#603])
  ([**@CreativeBinBag**], [**@burgholzer**], [**@nquetschlich**])
- ✨ Add arithmetic benchmarks ([#586]) ([**@simon1hofmann**],
  [**@burgholzer**])
- ✨ Add registry for benchmarks, devices, and native gatesets ([#585], [#572])
  ([**@simon1hofmann**], [**@burgholzer**])
- ✨ Add symbolic parameters for variational benchmarks ([#581])
  ([**@nquetschlich**], [**@burgholzer**])
- ✨ Add distinct `get_benchmark` function per level ([#571])
  ([**@simon1hofmann**], [**@burgholzer**])
- ✨ Add HHL algorithm ([#582]) ([**@nquetschlich**], [**@burgholzer**])
- ✨ Add support for compiling to the Clifford+T gateset ([#555])
  ([**@simon1hofmann**], [**@burgholzer**], [**@nquetschlich**])
- ✨ Add two benchmarks from BMW's QUARK framework ([#541]) ([**@fkiwit**])
- ✨ Add support for exporting to OpenQASM 3 ([#518]) ([**@simon1hofmann**],
  [**@burgholzer**], [**@nquetschlich**])
- ✨ Add support for exporting to Qiskit's QPY ([#518]) ([**@simon1hofmann**],
  [**@burgholzer**], [**@nquetschlich**])
- ✨ Add Bernstein-Vazirani algorithm ([#505]) ([**@simon1hofmann**],
  [**@burgholzer**], [**@nquetschlich**])

### Changed

- ✨ Call `transpile` for optimization at the target-independent level ([#580])
  ([**@simon1hofmann**], [**@burgholzer**])
- 🎨 Adjust supported IonQ Devices and update all Calibration Data ([#570])
  ([**@nquetschlich**], [**@burgholzer**])
- 🎨 Correct the Rigetti gateset to only support RX gate with specific and not
  arbitrary angles and updated the calibration data ([#570])
  ([**@nquetschlich**], [**@burgholzer**])
- ✨ Switch device and gateset representation to Qiskit's Target ([#560])
  ([**@burgholzer**], [**@nquetschlich**])
- 📝 Update and modernize project documentation ([#566]) ([**@simon1hofmann**])
- 📝 Add CHANGELOG and UPGRADING info ([#567]) ([**@simon1hofmann**])
- 🎨 Shorten and improve the generation logic of the Shor benchmark ([#548])
  ([**@simon1hofmann**])
- 🚚 Rebrand and move to MQT GitHub organization ([#544]) ([**@simon1hofmann**])
- ✨ Re-add Python 3.9 support ([#531]) ([**@simon1hofmann**])
- 🎨 Rename random circuit and VQE ansatz circuit benchmarks ([#508])
  ([**@simon1hofmann**], [**@nquetschlich**])
- 🎨 Re-implement amplitude estimation without Qiskit Application modules
  ([#506]) ([**@simon1hofmann**], [**@burgholzer**], [**@nquetschlich**])

### Removed

- 🔥 Remove Generation Logic for Webpage ([#538]) ([**@nquetschlich**])
- 🔥 Remove TKET-related functionality ([#519], [#510]) ([**@simon1hofmann**])
- 🔥 Remove Qiskit Application-based benchmarks ([#507]) ([**@simon1hofmann**],
  [**@nquetschlich**])
- 🔥 Remove `benchviewer` and `evaluation` modules ([#504]) ([**@burgholzer**],
  [**@nquetschlich**])

## [1.1.9] - 2024-12-01

_📚 Refer to the [GitHub Release Notes] for previous changelogs._

<!-- Version links -->

[unreleased]: https://github.com/munich-quantum-toolkit/bench/compare/v2.4.0...HEAD
[2.4.0]: https://github.com/munich-quantum-toolkit/bench/releases/tag/v2.4.0
[2.3.0]: https://github.com/munich-quantum-toolkit/bench/releases/tag/v2.3.0
[2.2.3]: https://github.com/munich-quantum-toolkit/bench/releases/tag/v2.2.3
[2.2.2]: https://github.com/munich-quantum-toolkit/bench/releases/tag/v2.2.2
[2.2.1]: https://github.com/munich-quantum-toolkit/bench/releases/tag/v2.2.1
[2.2.0]: https://github.com/munich-quantum-toolkit/bench/releases/tag/v2.2.0
[2.1.0]: https://github.com/munich-quantum-toolkit/bench/releases/tag/v2.1.0
[2.0.1]: https://github.com/munich-quantum-toolkit/bench/releases/tag/v2.0.1
[2.0.0]: https://github.com/munich-quantum-toolkit/bench/releases/tag/v2.0.0
[1.1.9]: https://github.com/munich-quantum-toolkit/bench/releases/tag/v1.1.9

<!-- PR links (sorted by PR number in descending order) -->

[#1243]: https://github.com/munich-quantum-toolkit/bench/pull/1243
[#1237]: https://github.com/munich-quantum-toolkit/bench/pull/1237
[#1236]: https://github.com/munich-quantum-toolkit/bench/pull/1236
[#1235]: https://github.com/munich-quantum-toolkit/bench/pull/1235
[#1228]: https://github.com/munich-quantum-toolkit/bench/pull/1228
[#1227]: https://github.com/munich-quantum-toolkit/bench/pull/1227
[#1220]: https://github.com/munich-quantum-toolkit/bench/pull/1220
[#1219]: https://github.com/munich-quantum-toolkit/bench/pull/1219
[#1218]: https://github.com/munich-quantum-toolkit/bench/pull/1218
[#1217]: https://github.com/munich-quantum-toolkit/bench/pull/1217
[#1216]: https://github.com/munich-quantum-toolkit/bench/pull/1216
[#1213]: https://github.com/munich-quantum-toolkit/bench/pull/1213
[#1212]: https://github.com/munich-quantum-toolkit/bench/pull/1212
[#1211]: https://github.com/munich-quantum-toolkit/bench/pull/1211
[#1210]: https://github.com/munich-quantum-toolkit/bench/pull/1210
[#1209]: https://github.com/munich-quantum-toolkit/bench/pull/1209
[#1199]: https://github.com/munich-quantum-toolkit/bench/pull/1199
[#1191]: https://github.com/munich-quantum-toolkit/bench/pull/1191
[#1179]: https://github.com/munich-quantum-toolkit/bench/pull/1179
[#1173]: https://github.com/munich-quantum-toolkit/bench/pull/1173
[#1168]: https://github.com/munich-quantum-toolkit/bench/pull/1168
[#1167]: https://github.com/munich-quantum-toolkit/bench/pull/1167
[#1166]: https://github.com/munich-quantum-toolkit/bench/pull/1166
[#1165]: https://github.com/munich-quantum-toolkit/bench/pull/1165
[#1164]: https://github.com/munich-quantum-toolkit/bench/pull/1164
[#1151]: https://github.com/munich-quantum-toolkit/bench/pull/1151
[#1136]: https://github.com/munich-quantum-toolkit/bench/pull/1136
[#1133]: https://github.com/munich-quantum-toolkit/bench/pull/1133
[#1131]: https://github.com/munich-quantum-toolkit/bench/pull/1131
[#1125]: https://github.com/munich-quantum-toolkit/bench/pull/1125
[#1124]: https://github.com/munich-quantum-toolkit/bench/pull/1124
[#1123]: https://github.com/munich-quantum-toolkit/bench/pull/1123
[#1122]: https://github.com/munich-quantum-toolkit/bench/pull/1122
[#1120]: https://github.com/munich-quantum-toolkit/bench/pull/1120
[#1119]: https://github.com/munich-quantum-toolkit/bench/pull/1119
[#1118]: https://github.com/munich-quantum-toolkit/bench/pull/1118
[#1117]: https://github.com/munich-quantum-toolkit/bench/pull/1117
[#1116]: https://github.com/munich-quantum-toolkit/bench/pull/1116
[#1115]: https://github.com/munich-quantum-toolkit/bench/pull/1115
[#1114]: https://github.com/munich-quantum-toolkit/bench/pull/1114
[#1110]: https://github.com/munich-quantum-toolkit/bench/pull/1110
[#1109]: https://github.com/munich-quantum-toolkit/bench/pull/1109
[#1108]: https://github.com/munich-quantum-toolkit/bench/pull/1108
[#1106]: https://github.com/munich-quantum-toolkit/bench/pull/1106
[#1098]: https://github.com/munich-quantum-toolkit/bench/pull/1098
[#1095]: https://github.com/munich-quantum-toolkit/bench/pull/1095
[#1094]: https://github.com/munich-quantum-toolkit/bench/pull/1094
[#1093]: https://github.com/munich-quantum-toolkit/bench/pull/1093
[#1089]: https://github.com/munich-quantum-toolkit/bench/pull/1089
[#1088]: https://github.com/munich-quantum-toolkit/bench/pull/1088
[#1087]: https://github.com/munich-quantum-toolkit/bench/pull/1087
[#1086]: https://github.com/munich-quantum-toolkit/bench/pull/1086
[#1085]: https://github.com/munich-quantum-toolkit/bench/pull/1085
[#1084]: https://github.com/munich-quantum-toolkit/bench/pull/1084
[#1083]: https://github.com/munich-quantum-toolkit/bench/pull/1083
[#1081]: https://github.com/munich-quantum-toolkit/bench/pull/1081
[#1079]: https://github.com/munich-quantum-toolkit/bench/pull/1079
[#1077]: https://github.com/munich-quantum-toolkit/bench/pull/1077
[#1076]: https://github.com/munich-quantum-toolkit/bench/pull/1076
[#1071]: https://github.com/munich-quantum-toolkit/bench/pull/1071
[#1069]: https://github.com/munich-quantum-toolkit/bench/pull/1069
[#1067]: https://github.com/munich-quantum-toolkit/bench/pull/1067
[#1065]: https://github.com/munich-quantum-toolkit/bench/pull/1065
[#1059]: https://github.com/munich-quantum-toolkit/bench/pull/1059
[#1054]: https://github.com/munich-quantum-toolkit/bench/pull/1054
[#1053]: https://github.com/munich-quantum-toolkit/bench/pull/1053
[#1052]: https://github.com/munich-quantum-toolkit/bench/pull/1052
[#1047]: https://github.com/munich-quantum-toolkit/bench/pull/1047
[#1045]: https://github.com/munich-quantum-toolkit/bench/pull/1045
[#1044]: https://github.com/munich-quantum-toolkit/bench/pull/1044
[#1037]: https://github.com/munich-quantum-toolkit/bench/pull/1037
[#1031]: https://github.com/munich-quantum-toolkit/bench/pull/1031
[#1027]: https://github.com/munich-quantum-toolkit/bench/pull/1027
[#1024]: https://github.com/munich-quantum-toolkit/bench/pull/1024
[#1011]: https://github.com/munich-quantum-toolkit/bench/pull/1011
[#999]: https://github.com/munich-quantum-toolkit/bench/pull/999
[#997]: https://github.com/munich-quantum-toolkit/bench/pull/997
[#952]: https://github.com/munich-quantum-toolkit/bench/pull/952
[#946]: https://github.com/munich-quantum-toolkit/bench/pull/946
[#930]: https://github.com/munich-quantum-toolkit/bench/pull/930
[#925]: https://github.com/munich-quantum-toolkit/bench/pull/925
[#914]: https://github.com/munich-quantum-toolkit/bench/pull/914
[#895]: https://github.com/munich-quantum-toolkit/bench/pull/895
[#865]: https://github.com/munich-quantum-toolkit/bench/pull/865
[#816]: https://github.com/munich-quantum-toolkit/bench/pull/816
[#814]: https://github.com/munich-quantum-toolkit/bench/pull/814
[#805]: https://github.com/munich-quantum-toolkit/bench/pull/805
[#803]: https://github.com/munich-quantum-toolkit/bench/pull/803
[#794]: https://github.com/munich-quantum-toolkit/bench/pull/794
[#731]: https://github.com/munich-quantum-toolkit/bench/pull/731
[#709]: https://github.com/munich-quantum-toolkit/bench/pull/709
[#705]: https://github.com/munich-quantum-toolkit/bench/pull/705
[#671]: https://github.com/munich-quantum-toolkit/bench/pull/671
[#625]: https://github.com/munich-quantum-toolkit/bench/pull/625
[#603]: https://github.com/munich-quantum-toolkit/bench/pull/603
[#586]: https://github.com/munich-quantum-toolkit/bench/pull/586
[#585]: https://github.com/munich-quantum-toolkit/bench/pull/585
[#582]: https://github.com/munich-quantum-toolkit/bench/pull/582
[#581]: https://github.com/munich-quantum-toolkit/bench/pull/581
[#580]: https://github.com/munich-quantum-toolkit/bench/pull/580
[#577]: https://github.com/munich-quantum-toolkit/bench/pull/577
[#572]: https://github.com/munich-quantum-toolkit/bench/pull/572
[#571]: https://github.com/munich-quantum-toolkit/bench/pull/571
[#570]: https://github.com/munich-quantum-toolkit/bench/pull/570
[#567]: https://github.com/munich-quantum-toolkit/bench/pull/567
[#566]: https://github.com/munich-quantum-toolkit/bench/pull/566
[#560]: https://github.com/munich-quantum-toolkit/bench/pull/560
[#555]: https://github.com/munich-quantum-toolkit/bench/pull/555
[#548]: https://github.com/munich-quantum-toolkit/bench/pull/548
[#544]: https://github.com/munich-quantum-toolkit/bench/pull/544
[#541]: https://github.com/munich-quantum-toolkit/bench/pull/541
[#538]: https://github.com/munich-quantum-toolkit/bench/pull/538
[#531]: https://github.com/munich-quantum-toolkit/bench/pull/531
[#519]: https://github.com/munich-quantum-toolkit/bench/pull/519
[#518]: https://github.com/munich-quantum-toolkit/bench/pull/518
[#510]: https://github.com/munich-quantum-toolkit/bench/pull/510
[#508]: https://github.com/munich-quantum-toolkit/bench/pull/508
[#507]: https://github.com/munich-quantum-toolkit/bench/pull/507
[#506]: https://github.com/munich-quantum-toolkit/bench/pull/506
[#505]: https://github.com/munich-quantum-toolkit/bench/pull/505
[#504]: https://github.com/munich-quantum-toolkit/bench/pull/504

<!-- Contributor -->

[**@burgholzer**]: https://github.com/burgholzer
[**@ystade**]: https://github.com/ystade
[**@simon1hofmann**]: https://github.com/simon1hofmann
[**@nquetschlich**]: https://github.com/nquetschlich
[**@fkiwit**]: https://github.com/fkiwit
[**@CreativeBinBag**]: https://github.com/CreativeBinBag
[**@denialhaag**]: https://github.com/denialhaag
[**@soroushfathi**]: https://github.com/soroushfathi
[**@adnathanail**]: https://github.com/adnathanail
[**@TomasVF**]: https://github.com/TomasVF
[**@flowerthrower**]: https://github.com/flowerthrower
[**@johanneswittmann9**]: https://github.com/johanneswittmann9
[**@Felix-Gundlach**]: https://github.com/Felix-Gundlach
[**@emilkanic0909**]: https://github.com/emilkanic0909
[**@SalehAlsherif**]: https://github.com/SalehAlsherif
[**@cnYui**]: https://github.com/cnYui
[**@algovista-collab**]: https://github.com/algovista-collab
[**@Anshu666666**]: https://github.com/Anshu666666
[**@AsharHusain**]: https://github.com/AsharHusain
[**@AthulKampiyil**]: https://github.com/AthulKampiyil
[**@jyothikacodes**]: https://github.com/jyothikacodes
[**@NiranjanRSoorej06**]: https://github.com/NiranjanRSoorej06
[**@gautham0104-neitizen**]: https://github.com/gautham0104-neitizen
[**@witold-andelie**]: https://github.com/witold-andelie
[**@grageragarces**]: https://github.com/grageragarces

<!-- General links -->

[Keep a Changelog]: https://keepachangelog.com/en/1.1.0/
[Common Changelog]: https://common-changelog.org
[Semantic Versioning]: https://semver.org/spec/v2.0.0.html
[GitHub Release Notes]: https://github.com/munich-quantum-toolkit/bench/releases
[munich-quantum-toolkit/workflows]: https://github.com/munich-quantum-toolkit/workflows
