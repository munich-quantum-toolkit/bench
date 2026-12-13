# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Bernstein-Vazirani benchmark definition."""

from __future__ import annotations

from qiskit.circuit import QuantumCircuit

from ._registry import record_reference, register_benchmark


@register_benchmark("bv", description="Bernstein-Vazirani")
def create_circuit(num_qubits: int, dynamic: bool = False, hidden_string: str | None = None) -> QuantumCircuit:
    """Build a Bernstein-Vazirani circuit for a hidden binary string.

    Args:
        num_qubits: Total width, including the flag qubit. Must be at least 2.
        dynamic: Reuse one input qubit, resetting it between measurements.
        hidden_string: Binary string of length ``num_qubits - 1``. Defaults to alternating
            zeros and ones, starting with zero.

    Returns:
        A circuit that writes character ``i`` of the hidden string to classical bit ``i``.
    """
    if num_qubits < 2:
        msg = "num_qubits must be at least 2 for Bernstein-Vazirani."
        raise ValueError(msg)

    # Generate a default hidden string if not provided
    if hidden_string is None:
        hidden_string = "".join([str(i % 2) for i in range(num_qubits - 1)])

    # Ensure the hidden string matches the number of input qubits (excluding the flag qubit)
    if len(hidden_string) != num_qubits - 1 or not set(hidden_string).issubset({"0", "1"}):
        msg = "hidden_string must be a binary string of length num_qubits - 1."
        raise ValueError(msg)

    # Create a quantum circuit: num_qubits (flag + inputs) and num_qubits - 1 classical bits
    circuit = QuantumCircuit(num_qubits, num_qubits - 1)

    # Prepare the flag qubit in the |1⟩ state
    circuit.x(0)

    if dynamic:
        # Dynamic layout: process one input qubit at a time
        for i in range(num_qubits - 1):
            # Apply Hadamard to the working qubit
            circuit.h(1)

            # Apply controlled-Z based on the hidden bitstring
            if hidden_string[i] == "1":
                circuit.cz(1, 0)

            # Apply Hadamard to the working qubit again
            circuit.h(1)

            # Measure the working qubit
            circuit.measure(1, i)

            # Reset the working qubit if more rounds are needed
            if i < num_qubits - 2:
                circuit.reset(1)
    else:
        # Static layout: process all input qubits at once
        # Apply Hadamard to all input qubits
        for i in range(1, num_qubits):
            circuit.h(i)

        # Apply controlled-Z gates based on the hidden bitstring
        for i in range(1, num_qubits):
            if hidden_string[i - 1] == "1":
                circuit.cz(i, 0)

        # Apply Hadamard to all input qubits again
        for i in range(1, num_qubits):
            circuit.h(i)

        # Measure all input qubits
        for i in range(1, num_qubits):
            circuit.measure(i, i - 1)
    circuit.name = "bv"

    record_reference(circuit, "exact", outcome=hidden_string[::-1])
    return circuit
