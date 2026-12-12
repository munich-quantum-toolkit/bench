# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Amplitude estimation benchmark definition. Code is based on https://qiskit.org/documentation/finance/tutorials/00_amplitude_estimation.html."""

from __future__ import annotations

from decimal import Context, Decimal, localcontext
from math import atan2, ceil, log10

from qiskit.circuit import QuantumCircuit, QuantumRegister
from qiskit.circuit.library import QFTGate

from ._registry import register_benchmark


@register_benchmark("ae", description="Amplitude Estimation")
def create_circuit(num_qubits: int, probability: float = 0.2) -> QuantumCircuit:
    """Build a circuit for amplitude estimation.

    Args:
        num_qubits: Total width, including one target qubit and at least one evaluation qubit.
        probability: Probability of the good state, from 0 to 1 inclusive.

    Returns:
        A circuit that measures the evaluation register followed by the target qubit.
        Evaluation qubit 0 is the most significant phase bit.
    """
    if num_qubits < 2:
        msg = "Number of qubits must be at least 2 (1 evaluation + 1 target)."
        raise ValueError(msg)

    if not 0 <= probability <= 1:
        msg = "probability must be between 0 and 1."
        raise ValueError(msg)

    evaluation = QuantumRegister(num_qubits - 1, "eval")
    target = QuantumRegister(1, "q")
    qc = QuantumCircuit(evaluation, target, name="ae")

    # Each squaring doubles the phase error. Reserve one extra bit per power
    # and keep 20 decimal digits for the final conversion to a gate angle.
    with localcontext(Context(prec=ceil(len(evaluation) * log10(2)) + 20)):
        p = Decimal(float(probability))
        cosine = 1 - 2 * p
        sine = 2 * (p * (1 - p)).sqrt()
        qc.ry(atan2(sine, cosine), target[0])
        qc.h(evaluation)
        for control in evaluation:
            # A controlled RY has period 4*pi. Keep the sign of both amplitudes.
            qc.cry(2 * atan2(sine, cosine), control, target[0])
            cosine, sine = cosine * cosine - sine * sine, 2 * sine * cosine

    qc.append(QFTGate(len(evaluation)).inverse(), evaluation)
    for i in range(len(evaluation) // 2):
        qc.swap(evaluation[i], evaluation[-1 - i])
    qc.measure_all()
    return qc
