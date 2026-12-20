# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Grover benchmark definition."""

from __future__ import annotations

from math import pi, sqrt

from qiskit.circuit import AncillaRegister, ForLoopOp, QuantumCircuit, QuantumRegister
from qiskit.circuit.library import grover_operator

from ._registry import record_reference, register_benchmark


@register_benchmark("grover", description="Grover's Algorithm")
def create_circuit(num_qubits: int, *, for_loop: bool = False) -> QuantumCircuit:
    """Build a Grover search circuit.

    Args:
        num_qubits: Total width, including one flag qubit. Must be at least 2.
        for_loop: Use a structured loop for the Grover iterations.

    Returns:
        A circuit that measures the search register and the flag qubit.
    """
    if num_qubits < 2:
        msg = "num_qubits must be at least 2 for Grover's algorithm."
        raise ValueError(msg)

    num_qubits = num_qubits - 1  # -1 because of the flag qubit
    q = QuantumRegister(num_qubits, "q")
    flag = AncillaRegister(1, "flag")

    state_preparation = QuantumCircuit(q, flag)
    state_preparation.h(q)
    state_preparation.x(flag)

    oracle = QuantumCircuit(q, flag)
    oracle.mcp(pi, q, flag)

    operator = grover_operator(oracle)
    iterations = int(pi / 4 * sqrt(2**num_qubits))

    qc = QuantumCircuit(q, flag, name="grover")
    qc.compose(state_preparation, inplace=True)

    if for_loop:
        body = QuantumCircuit(q, flag)
        body.append(operator.to_gate(), body.qubits)
        qc.append(ForLoopOp(range(iterations), None, body), qc.qubits)
    else:
        qc.compose(operator.power(iterations), inplace=True)
    qc.measure_all()

    record_reference(qc, "grover", iterations=iterations)
    return qc
