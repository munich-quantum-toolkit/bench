# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""MQT Core compiler for Qiskit benchmark circuits."""

from __future__ import annotations

from importlib.metadata import version
from typing import TYPE_CHECKING

import mqt.core.mlir as core
from qiskit.circuit import ControlFlowOp
from qiskit.transpiler.passes import BarrierBeforeFinalMeasurements

from .benchmark_generation import BenchmarkLevel, _create_mirror_circuit, _record_generation

if TYPE_CHECKING:
    from qiskit.circuit import QuantumCircuit
    from qiskit.transpiler import Target


_CORE_VERSION = version("mqt-core")


def make_compilation_options(*, seed: int | None = None, mapping_trials: int | None = None) -> core.CompilationOptions:
    """Build the default compiler options with optional CLI overrides."""
    return core.CompilationOptions(
        seed=10 if seed is None else seed,
        mapping=core.MappingOptions(trials=8 if mapping_trials is None else mapping_trials),
    )


def circuit_to_qir(circuit: QuantumCircuit, *, profile: str = "base") -> core.QIRProgram:
    """Lower a circuit to QIR without running target compilation."""
    if profile not in {"base", "adaptive"}:
        msg = f"Unknown QIR profile '{profile}'. Choose 'base' or 'adaptive'."
        raise ValueError(msg)
    if circuit.parameters:
        msg = "QIR export requires bound parameters. Assign all circuit parameters before exporting."
        raise ValueError(msg)
    program = core.QCProgram.from_qiskit(circuit)
    return program.to_qir(core.QIRProfile.BASE if profile == "base" else core.QIRProfile.ADAPTIVE)


def _target_environment(target: Target, num_qubits: int, *, mapped: bool) -> core.TargetEnvironment[QuantumCircuit]:
    """Convert the target, enforcing placement only for mapped compilation."""
    if mapped and (target.num_qubits is None or target.num_qubits < num_qubits):
        msg = "The MQT mapped target must have at least as many qubits as the circuit."
        raise ValueError(msg)
    env = core.TargetEnvironment.from_qiskit(target, native_num_qubits=None if mapped else num_qubits, strict=True)
    # Remove this restriction when adopting Core's discrete-target compilation support (core#2979).
    if env.target.synthesis_basis is None:
        msg = 'MQT compilation requires a continuous synthesis basis. Use compiler="qiskit" for discrete targets.'
        raise ValueError(msg)
    return env


def _validate_target(circuit: QuantumCircuit, target: Target, *, mapped: bool, sites: list[int] | None = None) -> None:
    """Check that exported gates satisfy the target, including inside control flow."""
    sites = list(range(circuit.num_qubits)) if sites is None else sites
    for item in circuit.data:
        operation = item.operation
        if operation.name in {"barrier", "store", "break_loop", "continue_loop"}:
            continue
        qubits = tuple(sites[circuit.find_bit(qubit).index] for qubit in item.qubits)
        if not target.instruction_supported(
            operation_name=operation.name,
            qargs=qubits if mapped else None,
            parameters=operation.params if not isinstance(operation, ControlFlowOp) else None,
        ):
            msg = f"MQT Core emitted instruction '{operation.name}' outside the requested target on qubits {qubits}."
            raise ValueError(msg)
        if isinstance(operation, ControlFlowOp):
            for block in operation.blocks:
                _validate_target(block, target, mapped=mapped, sites=list(qubits))


def compile_circuit(
    circuit: QuantumCircuit,
    level: BenchmarkLevel,
    generation: dict,
    target: Target | None = None,
    *,
    options: core.CompilationOptions | None,
    mirror: bool,
) -> QuantumCircuit:
    """Compile the circuit and its optional mirror through Core and record provenance."""
    mapped = level is BenchmarkLevel.MAPPED
    if options is None:
        options = make_compilation_options()
    environment = _target_environment(target, circuit.num_qubits, mapped=mapped) if target is not None else None

    def run(source: QuantumCircuit) -> QuantumCircuit:
        compiled = core.compile_program(
            source, target=environment, options=options, ignore_input_layout=True, include_output_layout=not mapped
        )
        if target is not None:
            _validate_target(compiled, target, mapped=mapped)
        return compiled

    if mirror and target is not None and circuit.num_clbits:
        # Keep phases needed by the inverse while leaving readout visible to the mapper.
        circuit = BarrierBeforeFinalMeasurements()(circuit)
    result = run(circuit)
    if mirror:
        result = _create_mirror_circuit(result)
        if target is not None:
            # Keep the physical layout if the inverse already uses native gates.
            if options.verify or target.has_angle_bounds():
                result = run(result)
            else:
                try:
                    _validate_target(result, target, mapped=mapped)
                except ValueError:
                    result = run(result)
    result.metadata["mqt_bench_compiler"] = {
        "name": "mqt",
        "version": _CORE_VERSION,
        "options": {
            "seed": options.seed,
            "enable_statistics": options.enable_statistics,
            "enable_timing": options.enable_timing,
            "preserve_unitary": options.preserve_unitary,
            "verify": options.verify,
            "verification_tolerance": options.verification_tolerance,
            "mapping": {
                "trials": options.mapping.trials,
                "iterations": options.mapping.iterations,
                "lookahead": options.mapping.lookahead,
                "search_memory_limit": options.mapping.search_memory_limit,
            },
        },
    }
    _record_generation(result, level, generation, target=target, mirror=mirror)
    return result
