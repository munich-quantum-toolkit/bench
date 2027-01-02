# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Check compiled circuits against Qiskit targets."""

from __future__ import annotations

from math import isclose
from typing import TYPE_CHECKING

from qiskit.circuit.library import RXGate
from qiskit.transpiler import Target
from qiskit.transpiler.passes import GatesInBasis

if TYPE_CHECKING:
    from qiskit.circuit import Instruction, QuantumCircuit


def _reported_rx(operation: Instruction, target: Target, qargs: tuple[int, ...] | None) -> RXGate | None:
    """Recover the driver's exact fixed angle when a compiler emits the ideal rotation."""
    if not isinstance(operation, RXGate) or operation.is_parameterized():
        return None
    for key in ("rx", *getattr(target, "variant_keys", ())):
        if key not in target.operation_names:
            continue
        gate = target.operation_from_name(key)
        if (
            isinstance(gate, RXGate)
            and not gate.is_parameterized()
            and isclose(operation.params[0], gate.params[0], rel_tol=0.0, abs_tol=1e-15)
            and target.instruction_supported(key, qargs, parameters=gate.params)
        ):
            return RXGate(gate.params[0], label=operation.label)
    return None


def validate_target(
    circuit: QuantumCircuit, target: Target, *, mapped: bool, compiler: str, sites: tuple[int, ...] | None = None
) -> None:
    """Check support and restore native gates and their exact angles, including inside control flow."""
    # Building a DAG costs more than checking a few gates on many idle wires.
    # Target subclasses can also require variant keys or custom checks.
    if mapped and sites is None and type(target) is Target and len(circuit) > circuit.num_qubits:
        check = GatesInBasis(target=target)
        check.run(circuit.to_dag(copy_operations=False))
        if check.property_set["all_gates_in_basis"]:
            return

    physical = dict(zip(circuit.qubits, range(circuit.num_qubits) if sites is None else sites, strict=True))
    variants = getattr(target, "variant_keys", ())
    for index, item in enumerate(circuit.data):
        name = item.name
        if name in {"barrier", "store", "break_loop", "continue_loop"}:
            continue
        qubits = tuple(physical[qubit] for qubit in item.qubits)
        qargs = qubits if mapped else None
        control_flow = item.is_control_flow()
        parameters = None if control_flow else item.params
        if target.instruction_supported(name, qargs, parameters=parameters):
            # Only the target needs the generated key. The device expects the original gate.
            if name in variants:
                gate = target.operation_from_name(name)
                if gate.params == parameters:
                    circuit.data[index] = item.replace(operation=gate.copy())
        elif not any(
            target.operation_from_name(key).name == name
            and target.instruction_supported(key, qargs, parameters=parameters)
            for key in variants
        ):
            if name == "rx" and (rx := _reported_rx(item.operation, target, qargs)) is not None:
                circuit.data[index] = item.replace(operation=rx)
                continue
            msg = f"{compiler} emitted instruction '{name}' outside the requested target on qubits {qubits}."
            raise ValueError(msg)
        if control_flow:
            operation = item.operation
            blocks = operation.blocks
            for block in blocks:
                validate_target(block, target, mapped=mapped, compiler=compiler, sites=qubits)
            circuit.data[index] = item.replace(operation=operation.replace_blocks(blocks))
