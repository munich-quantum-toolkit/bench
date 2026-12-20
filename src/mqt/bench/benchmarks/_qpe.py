# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Phase selection and circuit construction for quantum phase estimation."""

from __future__ import annotations

import random
from fractions import Fraction
from math import pi
from operator import index

from qiskit.circuit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.synthesis import synth_qft_full

from ._registry import record_reference


def sample_phase(bits: int, seed: int | None, *, exact: bool) -> tuple[int, Fraction]:
    """Return the sampled integer and its phase in turns."""
    precision = bits if exact else bits + 1
    rng = random.Random(seed)
    while True:
        theta = rng.getrandbits(precision)
        # An odd numerator makes the extra bit significant for inexact phases.
        if theta and (exact or theta % 2):
            return theta, Fraction(theta, 1 << precision)


def build_qpe(num_qubits: int, seed: int | None, *, exact: bool) -> QuantumCircuit:
    """Estimate the phase with one eigenstate qubit and an inverse QFT."""
    bits = index(num_qubits) - 1
    theta, phase = sample_phase(bits, seed, exact=exact)
    q = QuantumRegister(bits, "q")
    psi = QuantumRegister(1, "psi")
    c = ClassicalRegister(bits, "c")
    qc = QuantumCircuit(q, psi, c, name="qpeexact" if exact else "qpeinexact")
    qc.x(psi)
    qc.h(q)

    for i in range(bits):
        angle = (phase * (1 << (i + 1))) % 2
        if angle > 1:
            angle -= 2
        if angle:
            qc.cp(angle * pi, psi, q[i])

    qc.compose(synth_qft_full(bits, inverse=True), qubits=q, inplace=True)
    qc.barrier()
    qc.measure(q, c)
    if exact:
        record_reference(qc, "exact", outcome=f"{theta:0{bits}b}")
    return qc
