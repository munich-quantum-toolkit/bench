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

from qiskit.circuit import ControlFlowOp
from qiskit.circuit.library import RXGate

if TYPE_CHECKING:
    from qiskit.circuit import Instruction, QuantumCircuit
    from qiskit.transpiler import Target


def _reported_rx(operation: Instruction, target: Target, qargs: tuple[int, ...] | None) -> RXGate | None:
    """Recover the driver's exact fixed angle when a compiler emits the ideal rotation."""
    if not isinstance(operation, RXGate) or operation.name != "rx" or operation.is_parameterized():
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
    sites = tuple(range(circuit.num_qubits)) if sites is None else sites
    variants = getattr(target, "variant_keys", ())
    for index, item in enumerate(circuit.data):
        operation = item.operation
        if operation.name in {"barrier", "store", "break_loop", "continue_loop"}:
            continue
        qubits = tuple(sites[circuit.find_bit(qubit).index] for qubit in item.qubits)
        qargs = qubits if mapped else None
        parameters = None if isinstance(operation, ControlFlowOp) else operation.params
        if target.instruction_supported(operation.name, qargs, parameters=parameters):
            # Only the target needs the generated key. The device expects the original gate.
            if operation.name in variants:
                gate = target.operation_from_name(operation.name)
                if gate.params == parameters:
                    circuit.data[index] = item.replace(operation=gate.copy())
        elif not any(
            target.operation_from_name(key).name == operation.name
            and target.instruction_supported(key, qargs, parameters=parameters)
            for key in variants
        ):
            if (rx := _reported_rx(operation, target, qargs)) is not None:
                circuit.data[index] = item.replace(operation=rx)
                continue
            msg = f"{compiler} emitted instruction '{operation.name}' outside the requested target on qubits {qubits}."
            raise ValueError(msg)
        if isinstance(operation, ControlFlowOp):
            blocks = operation.blocks
            for block in blocks:
                validate_target(block, target, mapped=mapped, compiler=compiler, sites=qubits)
            circuit.data[index] = item.replace(operation=operation.replace_blocks(blocks))
