# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Result measurements for arithmetic benchmarks."""

from __future__ import annotations

from typing import TYPE_CHECKING

from qiskit.circuit import ClassicalRegister

if TYPE_CHECKING:
    from qiskit.circuit import QuantumCircuit, QuantumRegister, Qubit


def measure_result(qc: QuantumCircuit, qubits: list[Qubit] | QuantumRegister, name: str) -> QuantumCircuit:
    """Measure the sum or product into the result register in the given qubit order."""
    result = ClassicalRegister(len(qubits), "result")
    qc.add_register(result)
    qc.barrier()
    qc.measure(qubits, result)
    qc.name = name
    return qc
