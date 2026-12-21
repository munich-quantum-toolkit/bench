# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""QPE inexact benchmark definition."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ._qpe import build_qpe
from ._registry import register_benchmark

if TYPE_CHECKING:
    from qiskit.circuit import QuantumCircuit


@register_benchmark("qpeinexact", description="Quantum Phase Estimation (QPE) not exactly representable phase")
def create_circuit(num_qubits: int, seed: int | None = 10) -> QuantumCircuit:
    """Build a phase estimation circuit for a phase that needs one extra bit of precision.

    Args:
        num_qubits: Total width, including one eigenstate qubit. Must be at least 2.
        seed: Seed for selecting the target phase. Use ``None`` for system randomness.

    Returns:
        A circuit that measures only the ``num_qubits - 1`` phase bits into ``c``.
    """
    if num_qubits < 2:
        msg = "num_qubits must be at least 2 for inexact QPE."
        raise ValueError(msg)

    return build_qpe(num_qubits, seed, exact=False)
