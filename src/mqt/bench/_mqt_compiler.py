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

from .benchmark_generation import BenchmarkLevel, _create_mirror_circuit, _record_generation
from .targets._validation import validate_target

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
    environment = None
    if target is not None:
        if mapped and (target.num_qubits is None or target.num_qubits < circuit.num_qubits):
            msg = "The MQT mapped target must have at least as many qubits as the circuit."
            raise ValueError(msg)
        environment = core.TargetEnvironment.from_qiskit(
            target, native_num_qubits=None if mapped else circuit.num_qubits, strict=True
        )

    def run(source: QuantumCircuit) -> QuantumCircuit:
        compiled = core.compile_program(
            source, target=environment, options=options, ignore_input_layout=True, include_output_layout=not mapped
        )
        if target is not None:
            validate_target(compiled, target, mapped=mapped, compiler="MQT Core")
        return compiled

    result = run(circuit)
    if mirror:
        result = _create_mirror_circuit(result)
        if target is not None:
            # Keep the physical layout if the inverse already uses native gates.
            if options.verify or target.has_angle_bounds():
                result = run(result)
            else:
                try:
                    validate_target(result, target, mapped=mapped, compiler="MQT Core")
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
