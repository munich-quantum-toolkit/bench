# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Check compiled circuits against Qiskit targets."""

from __future__ import annotations

from typing import TYPE_CHECKING

from qiskit.circuit import ControlFlowOp

if TYPE_CHECKING:
    from qiskit.circuit import QuantumCircuit
    from qiskit.transpiler import Target


def validate_target(
    circuit: QuantumCircuit, target: Target, *, mapped: bool, compiler: str, sites: tuple[int, ...] | None = None
) -> None:
    """Check that the target supports each instruction, including inside control flow."""
    sites = tuple(range(circuit.num_qubits)) if sites is None else sites
    for item in circuit.data:
        operation = item.operation
        if operation.name in {"barrier", "store", "break_loop", "continue_loop"}:
            continue
        qubits = tuple(sites[circuit.find_bit(qubit).index] for qubit in item.qubits)
        if not target.instruction_supported(
            operation_name=operation.name,
            qargs=qubits if mapped else None,
            parameters=None if isinstance(operation, ControlFlowOp) else operation.params,
        ):
            msg = f"{compiler} emitted instruction '{operation.name}' outside the requested target on qubits {qubits}."
            raise ValueError(msg)
        if isinstance(operation, ControlFlowOp):
            for block in operation.blocks:
                validate_target(block, target, mapped=mapped, compiler=compiler, sites=qubits)
