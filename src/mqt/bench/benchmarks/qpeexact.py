# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""QPE exact benchmark definition."""

from __future__ import annotations

import random
from fractions import Fraction

import numpy as np
from qiskit.circuit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.synthesis import synth_qft_full

from ._registry import record_reference, register_benchmark


@register_benchmark("qpeexact", description="Quantum Phase Estimation (QPE) exactly representable phase")
def create_circuit(num_qubits: int, seed: int | None = 10) -> QuantumCircuit:
    """Build a phase estimation circuit for an exactly representable phase.

    Args:
        num_qubits: Total width, including one eigenstate qubit. Must be at least 2.
        seed: Seed for selecting the nonzero target phase. Use ``None`` for system randomness.

    Returns:
        A circuit that measures only the ``num_qubits - 1`` phase bits into ``c``.
    """
    if num_qubits <= 1:
        msg = "Number of qubits must be at least 2 for QPE exact."
        raise ValueError(msg)

    num_qubits = num_qubits - 1  # because of ancilla qubit
    q = QuantumRegister(num_qubits, "q")
    psi = QuantumRegister(1, "psi")
    c = ClassicalRegister(num_qubits, "c")
    qc = QuantumCircuit(q, psi, c, name="qpeexact")

    # get random n-bit string as target phase
    rng = random.Random(seed)
    theta = 0
    while theta == 0:
        theta = rng.getrandbits(num_qubits)
    lam = Fraction(theta, 1 << (num_qubits - 1))

    qc.x(psi)
    qc.h(q)

    for i in range(num_qubits):
        angle = (lam * (1 << i)) % 2
        if angle > 1:
            angle -= 2
        if angle != 0:
            qc.cp(angle * np.pi, psi, q[i])

    qc.compose(
        synth_qft_full(num_qubits=num_qubits, inverse=True),
        inplace=True,
        qubits=list(range(num_qubits)),
    )
    qc.barrier()
    qc.measure(q, c)

    record_reference(qc, "exact", outcome=f"{theta:0{num_qubits}b}")
    return qc
