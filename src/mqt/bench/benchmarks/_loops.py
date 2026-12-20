# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Structured repetitions of a fixed circuit."""

from __future__ import annotations

import sys

from qiskit.circuit import ForLoopOp, QuantumCircuit


def append_loop(circuit: QuantumCircuit, body: QuantumCircuit, repetitions: int) -> None:
    """Repeat an index-independent body on all qubits using compact Qiskit ranges."""
    # Qiskit tries to enumerate a range if its stop exceeds the signed index limit.
    while repetitions > sys.maxsize:
        repetitions, remainder = divmod(repetitions, sys.maxsize)
        if remainder:
            circuit.append(ForLoopOp(range(remainder), None, body), circuit.qubits)
        block = QuantumCircuit(body.num_qubits)
        block.append(ForLoopOp(range(sys.maxsize), None, body), block.qubits)
        body = block
    circuit.append(ForLoopOp(range(repetitions), None, body), circuit.qubits)
