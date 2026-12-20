# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Module for the benchmark generation and benchmark retrieval."""

from __future__ import annotations

import json
import warnings
from copy import deepcopy
from enum import Enum, auto
from importlib.metadata import version
from typing import TYPE_CHECKING, Literal, Unpack, assert_never

import numpy as np
from qiskit import generate_preset_pass_manager
from qiskit.circuit import CircuitError, ClassicalRegister, Gate, Measure, QuantumCircuit, SessionEquivalenceLibrary
from qiskit.compiler import transpile
from qiskit.transpiler import Layout, Target, TranspilerError
from qiskit.transpiler.passes import BarrierBeforeFinalMeasurements, BasisTranslator, OptimizeCliffordT

from .benchmarks import create_circuit
from .error_correction import get_available_encoding_names, get_transpiler
from .targets import get_target_for_qdmi
from .targets._validation import validate_target
from .targets.gatesets import configure_fractional_angles, get_target_for_gateset
from .targets.gatesets._compilation import prepare_target

if TYPE_CHECKING:  # pragma: no cover
    from mqt.core.mlir import CompilationOptions
    from mqt.core.qdmi import Device
    from qiskit.dagcircuit import DAGCircuit
    from qiskit.transpiler import PassManager

    from .configuration_options import ConfigurationOptions


class BenchmarkLevel(Enum):
    """Enum representing different levels."""

    ALG = auto()
    INDEP = auto()
    NATIVEGATES = auto()
    MAPPED = auto()


class RecursiveOptimizeCliffordT(OptimizeCliffordT):
    """Also optimize control-flow blocks, which Qiskit's pass skips."""

    def run(self, dag: DAGCircuit) -> DAGCircuit:
        """Optimize each control-flow block and then the enclosing circuit."""
        for node in dag.control_flow_op_nodes():
            operation = node.op
            dag.substitute_node(node, operation.replace_blocks([self(block) for block in operation.blocks]))
        return super().run(dag)


def _get_circuit(
    benchmark: str | QuantumCircuit,
    circuit_size: int | None,
    random_parameters: bool = True,
    *,
    mirror: bool = False,
    **kwargs: Unpack[ConfigurationOptions],
) -> tuple[QuantumCircuit, dict]:
    """Create a raw circuit and collect its generation settings.

    Arguments:
        benchmark: Name of the benchmark for which the circuit is to be created.
        circuit_size: Size of the circuit to be created, required when the benchmark is a name.
        random_parameters: Bind free parameters to sampled angles when True.
        mirror: Preserve phases before readout when compiling a mirror.
        kwargs: Additional keyword arguments passed to the circuit creation.

    Returns:
        The circuit and its generation settings.
    """
    if isinstance(benchmark, QuantumCircuit):
        if circuit_size is not None:
            msg = "`circuit_size` must be omitted or None when `benchmark` is a QuantumCircuit."
            raise ValueError(msg)
        qc = benchmark

    else:
        if circuit_size is None:
            msg = "`circuit_size` cannot be None when `benchmark` is a str."
            raise ValueError(msg)
        qc = create_circuit(benchmark, circuit_size, **kwargs)

    previous = (qc.metadata or {}).get("mqt_bench_generation", {})
    generation = deepcopy(previous) if isinstance(previous, dict) else {}
    generation.setdefault("benchmark", benchmark if isinstance(benchmark, str) else qc.name)
    generation.setdefault("circuit_size", circuit_size if circuit_size is not None else qc.num_qubits)
    generation.setdefault("random_parameters", random_parameters)
    options = dict(generation.get("options", {}))
    if isinstance(benchmark, str):
        for name, value in kwargs.items():
            try:
                options[name] = json.loads(json.dumps(value, allow_nan=False))
            except (TypeError, ValueError):
                continue
    generation["options"] = options

    if mirror and qc.num_clbits:
        # Protect phases needed by the inverse while keeping readout visible to layout selection.
        qc = BarrierBeforeFinalMeasurements()(qc)
    if random_parameters and qc.num_parameters:
        seed = kwargs.get("seed", 10)
        rng = np.random.default_rng(seed)
        if qc is benchmark:
            qc = qc.copy()
        qc.assign_parameters(rng.uniform(0, 2 * np.pi, qc.num_parameters), inplace=True)
        generation["random_parameters"] = True
        generation["parameter_seed"] = seed
    return qc, generation


def _record_generation(
    qc: QuantumCircuit,
    level: BenchmarkLevel,
    generation: dict,
    *,
    target: Target | None = None,
    opt_level: int | None = None,
    mirror: bool = False,
    encoding: str = "",
) -> None:
    """Attach the compilation settings to the circuit's generation record."""
    generation.update({
        "level": level.name.lower(),
        "opt_level": opt_level,
        "target": target.description if target is not None else None,
        "mirror": mirror or generation.get("mirror", False),
        "encoding": encoding or generation.get("encoding"),
    })
    qc.metadata = (qc.metadata or {}) | {"mqt_bench_generation": generation}


def _create_mirror_circuit(
    target_qc: QuantumCircuit, *, pass_manager: PassManager | None = None, target: Target | None = None
) -> QuantumCircuit:
    """Append the inverse and measure the active qubits of an owned circuit.

    The optional pass manager restores the native gate set. The mirror
    preserves the initial layout and resets the final routing permutation.

    Args:
        target_qc: The circuit to modify.
        pass_manager: Pipeline to lower the inverse on the same qubits.
        target: Mapped device that must support readout on each active physical qubit.

    Returns:
        The mirrored quantum circuit.

    Raises:
        ValueError: If the circuit cannot be inverted or the device cannot measure an active qubit.
    """
    try:
        target_qc.remove_final_measurements(inplace=True)
        qc_inv = target_qc.inverse()
    except CircuitError as exc:
        msg = (
            "Cannot mirror this circuit: after removing final measurements, it contains operations "
            "without a supported inverse (such as mid-circuit measurements, resets, or control flow). "
            "Set generate_mirror_circuit=False."
        )
        raise ValueError(msg) from exc

    # Keep optimization from cancelling both halves of the mirror.
    dag = target_qc.to_dag()
    idle_qubits = set(dag.idle_wires(ignore=["barrier"]))
    active_qubits = [index for index, qubit in enumerate(target_qc.qubits) if qubit not in idle_qubits]
    if target is not None:
        for site in active_qubits:
            if not target.instruction_supported("measure", (site,)):
                msg = f"Cannot mirror this circuit: the target cannot measure qubit {site}."
                raise ValueError(msg)
    if active_qubits:
        target_qc.barrier(active_qubits)

    if pass_manager is not None:
        qc_inv = pass_manager.run(qc_inv)
    target_qc.compose(qc_inv, inplace=True)
    if active_qubits:
        target_qc.barrier(active_qubits)
        name = "meas"
        existing_names = {register.name for register in target_qc.cregs}
        while name in existing_names:
            name += "_"
        new_creg = ClassicalRegister(len(active_qubits), name)
        target_qc.add_register(new_creg)
        target_qc.measure(active_qubits, new_creg)

    target_qc.name = f"{target_qc.name}_mirror"

    if target_qc.layout is not None:
        # Qiskit circuit copies can share the layout. Detach it before resetting routing.
        layout = deepcopy(target_qc.layout)
        layout.final_layout = Layout.generate_trivial_layout(*target_qc.qregs)
        target_qc._layout = layout  # ruff:ignore[private-member-access]

    return target_qc


def _validate_opt_level(opt_level: int) -> None:
    """Validate optimization level.

    Arguments:
        opt_level: User-defined optimization level.
    """
    if not 0 <= opt_level <= 3:
        msg = f"Invalid `opt_level` '{opt_level}'. Must be in the range [0, 3]."
        raise ValueError(msg)


def _validate_compiler(compiler: str, opt_level: int, compiler_options: CompilationOptions | None = None) -> None:
    """Validate the compiler before creating or modifying a circuit."""
    if compiler not in {"qiskit", "mqt"}:
        msg = f"Unknown compiler '{compiler}'. Choose 'qiskit' or 'mqt'."
        raise ValueError(msg)
    if compiler_options is not None and compiler != "mqt":
        msg = 'compiler_options requires compiler="mqt".'
        raise ValueError(msg)
    if compiler == "qiskit":
        _validate_opt_level(opt_level)


def _update_qiskit_provenance(circuit: QuantumCircuit) -> None:
    """Replace an earlier compiler record when Qiskit recompiles the circuit."""
    if "mqt_bench_compiler" in circuit.metadata:
        circuit.metadata = circuit.metadata | {"mqt_bench_compiler": {"name": "qiskit", "version": version("qiskit")}}


def _layout_properties(circuit: QuantumCircuit) -> dict[str, object]:
    """Keep the physical layout when translating a compiled circuit."""
    properties = {}
    if circuit.layout is not None:
        circuit.layout.write_into_property_set(properties)
    return properties


def _compile_qiskit(
    circuit: QuantumCircuit, target: Target, opt_level: int, *, mapped: bool, mirror: bool
) -> QuantumCircuit:
    """Compile both halves of a mirror before lowering standard gates to native aliases."""
    compilation_target, lowering = prepare_target(target, native_num_qubits=None if mapped else circuit.num_qubits)
    pm = generate_preset_pass_manager(
        optimization_level=opt_level,
        target=compilation_target,
        seed_transpiler=10,
        routing_method=None if mapped else "none",
    )
    configure_fractional_angles(pm, compilation_target)
    if not mirror:
        pm.post_scheduling = lowering
    try:
        result = pm.run(circuit)
    except TranspilerError:
        # Optimization can cycle on fixed rotations or move RZZ corrections to unsupported sites.
        restricted_rzz = (
            mapped
            and compilation_target.gate_has_angle_bounds("rzz")
            and not {"x", "sx", "rz"}.isdisjoint(
                compilation_target.get_non_global_operation_names(strict_direction=True)
            )
        )
        if opt_level < 2 or (lowering is None and not restricted_rzz):
            raise
        pm.optimization = None
        result = pm.run(circuit)
    if mirror:
        # The mapped inverse already uses physical wires. Only translate its gates.
        result = _create_mirror_circuit(
            result, pass_manager=pm.translation if mapped else pm, target=target if mapped else None
        )
        if lowering is not None:
            result = lowering.run(result, property_set=_layout_properties(result))

    check_sites = mapped and bool(target.get_non_global_operation_names(strict_direction=True))
    # Qiskit can leave arbitrary rotations in the circuit when only fixed angles are native.
    if check_sites or any(
        isinstance(param, (int, float)) for gate in target.operations if isinstance(gate, Gate) for param in gate.params
    ):
        try:
            validate_target(result, target, mapped=mapped, compiler="Qiskit")
        except ValueError:
            if not check_sites:
                raise
            # A multi-qubit decomposition can put a gate on the wrong site. Translate again on the physical wires.
            translate = BasisTranslator(SessionEquivalenceLibrary, list(target.operation_names), target)
            result = translate(result, property_set=_layout_properties(result))
            validate_target(result, target, mapped=True, compiler="Qiskit")
    return result


def _get_mqt_benchmark(
    circuit: QuantumCircuit,
    generation: dict,
    target: Target | None = None,
    *,
    mapped: bool = False,
    compiler_options: CompilationOptions | None = None,
    generate_mirror_circuit: bool = False,
) -> QuantumCircuit:
    """Compile the circuit and its optional mirror without Qiskit transpilation."""
    from ._mqt_compiler import compile_circuit  # ruff:ignore[import-outside-top-level]

    compiled = compile_circuit(circuit, target, mapped=mapped, options=compiler_options)
    if generate_mirror_circuit:
        compiled = _create_mirror_circuit(compiled)
        if target is not None:
            compiled = compile_circuit(compiled, target, mapped=mapped, options=compiler_options)
    level = (
        BenchmarkLevel.MAPPED if mapped else BenchmarkLevel.NATIVEGATES if target is not None else BenchmarkLevel.INDEP
    )
    _record_generation(compiled, level, generation, target=target, mirror=generate_mirror_circuit)
    return compiled


def get_benchmark_alg(
    benchmark: str | QuantumCircuit,
    circuit_size: int | None = None,
    *,
    encoding: str = "",
    generate_mirror_circuit: bool = False,
    random_parameters: bool = True,
    **kwargs: Unpack[ConfigurationOptions],
) -> QuantumCircuit:
    """Return an algorithm-level benchmark circuit.

    Arguments:
        benchmark: Name of a registered benchmark or a circuit to compile.
        circuit_size: Size of the benchmark to generate. Omit or pass ``None`` for a QuantumCircuit.
        encoding: Name of an error-correcting code from `get_available_encoding_names()`, or "" for none.
        generate_mirror_circuit: Append the inverse and measure the active qubits.
        random_parameters: Bind free parameters to sampled angles when True.
        kwargs: Additional keyword arguments passed to the circuit creation.

    Returns:
        The algorithmic circuit before hardware compilation.
    """
    if kwargs.pop("compiler_options", None) is not None:
        msg = "compiler_options requires a compilation level; the algorithm level does not compile."
        raise ValueError(msg)
    valid_encodings = {"", *get_available_encoding_names()}
    if encoding not in valid_encodings:
        msg = f"Invalid `encoding` '{encoding}'. Must be one of {valid_encodings}."
        raise ValueError(msg)

    qc, generation = _get_circuit(benchmark, circuit_size, random_parameters, **kwargs)
    if qc is benchmark:
        qc = qc.copy()
    _record_generation(qc, BenchmarkLevel.ALG, generation, mirror=generate_mirror_circuit, encoding=encoding)
    if generate_mirror_circuit:
        qc = _create_mirror_circuit(qc)

    if encoding:
        # The encoded circuit keeps the metadata, including the generation record.
        qc = get_transpiler(encoding)(qc).transpile()

    return qc


def get_benchmark_indep(
    benchmark: str | QuantumCircuit,
    circuit_size: int | None = None,
    opt_level: int = 2,
    *,
    compiler: Literal["qiskit", "mqt"] = "qiskit",
    generate_mirror_circuit: bool = False,
    random_parameters: bool = True,
    **kwargs: Unpack[ConfigurationOptions],
) -> QuantumCircuit:
    """Return a target-independent benchmark circuit.

    Arguments:
        benchmark: Name of a registered benchmark or a circuit to compile.
        circuit_size: Size of the benchmark to generate. Omit or pass ``None`` for a QuantumCircuit.
        opt_level: Qiskit optimization level. Ignored by MQT Core.
        compiler: Compiler to use at compilation levels. Choose "qiskit" or "mqt".
        generate_mirror_circuit: Append the inverse and measure the active qubits.
        random_parameters: Bind free parameters to sampled angles when True.
        kwargs: Benchmark options and MQT Core compiler options.

    Returns:
        The circuit optimized without a device target or routing.
    """
    compiler_options = kwargs.pop("compiler_options", None)
    _validate_compiler(compiler, opt_level, compiler_options)

    circuit, generation = _get_circuit(
        benchmark, circuit_size, random_parameters, mirror=generate_mirror_circuit, **kwargs
    )
    if compiler == "mqt":
        return _get_mqt_benchmark(
            circuit, generation, compiler_options=compiler_options, generate_mirror_circuit=generate_mirror_circuit
        )
    qc_processed = transpile(circuit, optimization_level=opt_level, seed_transpiler=10, routing_method="none")
    _update_qiskit_provenance(qc_processed)
    _record_generation(
        qc_processed, BenchmarkLevel.INDEP, generation, opt_level=opt_level, mirror=generate_mirror_circuit
    )
    if generate_mirror_circuit:
        return _create_mirror_circuit(qc_processed)
    return qc_processed


def _as_qiskit_target(target: Target | Device) -> Target:
    """Take one hardware snapshot per compilation with an open QDMI device."""
    return target if isinstance(target, Target) else get_target_for_qdmi(target)


def get_benchmark_native_gates(
    benchmark: str | QuantumCircuit,
    circuit_size: int | None,
    target: Target | Device,
    opt_level: int = 2,
    *,
    compiler: Literal["qiskit", "mqt"] = "qiskit",
    generate_mirror_circuit: bool = False,
    random_parameters: bool = True,
    **kwargs: Unpack[ConfigurationOptions],
) -> QuantumCircuit:
    """Return a benchmark compiled to the target's native gate set.

    Arguments:
        benchmark: Name of a registered benchmark or a circuit to compile.
        circuit_size: Size of the benchmark to generate. Pass None for a QuantumCircuit.
        target: Qiskit target or open QDMI device that supplies the native instructions.
        opt_level: Qiskit optimization level. Ignored by MQT Core.
        compiler: Compiler to use at compilation levels. Choose "qiskit" or "mqt".
        generate_mirror_circuit: Append the inverse and measure the active qubits.
        random_parameters: Bind free parameters to sampled angles when True.
        kwargs: Benchmark options and MQT Core compiler options.

    Returns:
        The circuit expressed in native gates on its logical qubits.
    """
    compiler_options = kwargs.pop("compiler_options", None)
    _validate_compiler(compiler, opt_level, compiler_options)

    circuit, generation = _get_circuit(
        benchmark, circuit_size, random_parameters, mirror=generate_mirror_circuit, **kwargs
    )
    target = _as_qiskit_target(target)
    if generate_mirror_circuit and "measure" not in target.operation_names:
        # A native mirror adds logical readout even for a gate-only target.
        target = deepcopy(target)
        target.add_instruction(Measure())

    if compiler == "mqt":
        return _get_mqt_benchmark(
            circuit,
            generation,
            target,
            compiler_options=compiler_options,
            generate_mirror_circuit=generate_mirror_circuit,
        )
    if {"h", "t"} <= target.operation_names <= get_target_for_gateset("clifford+t", circuit.num_qubits).operation_names:
        from qiskit.transpiler import PassManager, TransformationPass  # ruff:ignore[import-outside-top-level]
        from qiskit.transpiler.passes import (  # ruff:ignore[import-outside-top-level]
            HighLevelSynthesis,
            SynthesizeRZRotations,
        )

        target, _ = prepare_target(target, native_num_qubits=circuit.num_qubits)
        # Compile to Clifford+T and rotation gates
        clifford_t_rotations = get_target_for_gateset("clifford+t+rotations", num_qubits=circuit.num_qubits)
        pm = generate_preset_pass_manager(
            target=clifford_t_rotations,
            optimization_level=opt_level,
            seed_transpiler=10,
            # Keep permutations in the circuit so QASM export does not depend on layout metadata.
            routing_method="none",
        )
        mirror_pm = PassManager(HighLevelSynthesis(target=target, equivalence_library=SessionEquivalenceLibrary))
        if opt_level:
            basis_gates = [
                name for name in sorted(target.operation_names) if isinstance(target.operation_from_name(name), Gate)
            ]
            mirror_pm.append(RecursiveOptimizeCliffordT(basis_gates=basis_gates))
        mirror_pm.append(BasisTranslator(SessionEquivalenceLibrary, sorted(target.operation_names), target))

        class RecursiveSynthesizeRZRotations(TransformationPass):
            """Synthesize rotations inside control-flow blocks."""

            def run(self, dag: DAGCircuit) -> DAGCircuit:
                for node in dag.control_flow_op_nodes():
                    op = node.op
                    dag.substitute_node(node, op.replace_blocks([self(block) for block in op.blocks]))
                return SynthesizeRZRotations().run(dag)

        synthesis_pm = PassManager([
            BasisTranslator(SessionEquivalenceLibrary, sorted(clifford_t_rotations.operation_names - {"rx", "ry"})),
            RecursiveSynthesizeRZRotations(),
        ])
        pm.post_optimization = synthesis_pm + mirror_pm
        compiled_circuit = pm.run(circuit)
        if generate_mirror_circuit:
            compiled_circuit = _create_mirror_circuit(compiled_circuit, pass_manager=mirror_pm)
    else:
        compiled_circuit = _compile_qiskit(circuit, target, opt_level, mapped=False, mirror=generate_mirror_circuit)

    _update_qiskit_provenance(compiled_circuit)
    _record_generation(
        compiled_circuit,
        BenchmarkLevel.NATIVEGATES,
        generation,
        target=target,
        opt_level=opt_level,
        mirror=generate_mirror_circuit,
    )
    return compiled_circuit


def get_benchmark_mapped(
    benchmark: str | QuantumCircuit,
    circuit_size: int | None,
    target: Target | Device,
    opt_level: int = 2,
    *,
    compiler: Literal["qiskit", "mqt"] = "qiskit",
    generate_mirror_circuit: bool = False,
    random_parameters: bool = True,
    **kwargs: Unpack[ConfigurationOptions],
) -> QuantumCircuit:
    """Return a benchmark fully compiled and qubit-mapped to a device.

    Arguments:
        benchmark: Name of a registered benchmark or a circuit to compile.
        circuit_size: Size of the benchmark to generate. Pass None for a QuantumCircuit.
        target: Qiskit target or open QDMI device that supplies the instructions and connectivity.
        opt_level: Qiskit optimization level. Ignored by MQT Core.
        compiler: Compiler to use at compilation levels. Choose "qiskit" or "mqt".
        generate_mirror_circuit: Append the inverse and measure the active qubits.
        random_parameters: Bind free parameters to sampled angles when True.
        kwargs: Benchmark options and MQT Core compiler options.

    Returns:
        The circuit expressed in native gates and routed onto the device.
    """
    compiler_options = kwargs.pop("compiler_options", None)
    _validate_compiler(compiler, opt_level, compiler_options)

    circuit, generation = _get_circuit(
        benchmark, circuit_size, random_parameters, mirror=generate_mirror_circuit, **kwargs
    )
    target = _as_qiskit_target(target)
    if compiler == "mqt":
        return _get_mqt_benchmark(
            circuit,
            generation,
            target,
            mapped=True,
            compiler_options=compiler_options,
            generate_mirror_circuit=generate_mirror_circuit,
        )

    mapped_circuit = _compile_qiskit(circuit, target, opt_level, mapped=True, mirror=generate_mirror_circuit)
    _update_qiskit_provenance(mapped_circuit)
    _record_generation(
        mapped_circuit,
        BenchmarkLevel.MAPPED,
        generation,
        target=target,
        opt_level=opt_level,
        mirror=generate_mirror_circuit,
    )
    return mapped_circuit


def get_benchmark(
    benchmark: str | QuantumCircuit,
    level: BenchmarkLevel,
    circuit_size: int | None = None,
    target: Target | Device | None = None,
    opt_level: int = 2,
    *,
    compiler: Literal["qiskit", "mqt"] = "qiskit",
    encoding: str = "",
    generate_mirror_circuit: bool = False,
    random_parameters: bool = True,
    **kwargs: Unpack[ConfigurationOptions],
) -> QuantumCircuit:
    """Generate a benchmark at the requested abstraction level.

    Arguments:
        benchmark: Name of a registered benchmark or a circuit to compile.
        level: Benchmark abstraction level.
        circuit_size: Size of the benchmark to generate. Omit or pass ``None`` for a QuantumCircuit.
        target: Qiskit target or open QDMI device. Required at the native and mapped levels.
        opt_level: Qiskit optimization level. Ignored by MQT Core.
        compiler: Compiler to use at compilation levels. Choose "qiskit" or "mqt".
        encoding: Name of an error-correcting code from `get_available_encoding_names()`, or "" for none.
                Only supported for `BenchmarkLevel.ALG`; ignored (with a warning) for other levels.
        generate_mirror_circuit: Append the inverse and measure the active qubits.
        random_parameters: Bind free parameters to sampled angles when True.
        kwargs: Benchmark options and MQT Core compiler options.

    Returns:
        The generated circuit.
    """
    _validate_compiler(compiler, opt_level if level is not BenchmarkLevel.ALG else 2, kwargs.get("compiler_options"))
    if level is not BenchmarkLevel.ALG and encoding:
        warnings.warn(
            f"`encoding` is only supported for BenchmarkLevel.ALG and will be ignored for level={level.name}.",
            UserWarning,
            stacklevel=2,
        )
    if level is BenchmarkLevel.ALG:
        return get_benchmark_alg(
            benchmark=benchmark,
            circuit_size=circuit_size,
            generate_mirror_circuit=generate_mirror_circuit,
            random_parameters=random_parameters,
            encoding=encoding,
            **kwargs,
        )

    if level is BenchmarkLevel.INDEP:
        return get_benchmark_indep(
            benchmark=benchmark,
            circuit_size=circuit_size,
            opt_level=opt_level,
            compiler=compiler,
            generate_mirror_circuit=generate_mirror_circuit,
            random_parameters=random_parameters,
            **kwargs,
        )

    if level is BenchmarkLevel.NATIVEGATES:
        if target is None:
            msg = "Target must be provided for 'nativegates' level."
            raise ValueError(msg)
        return get_benchmark_native_gates(
            benchmark=benchmark,
            circuit_size=circuit_size,
            target=target,
            opt_level=opt_level,
            compiler=compiler,
            generate_mirror_circuit=generate_mirror_circuit,
            random_parameters=random_parameters,
            **kwargs,
        )

    if level is BenchmarkLevel.MAPPED:
        if target is None:
            msg = "Target must be provided for 'mapped' level."
            raise ValueError(msg)
        return get_benchmark_mapped(
            benchmark=benchmark,
            circuit_size=circuit_size,
            target=target,
            opt_level=opt_level,
            compiler=compiler,
            generate_mirror_circuit=generate_mirror_circuit,
            random_parameters=random_parameters,
            **kwargs,
        )

    return assert_never(level)
