# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Quantum Neural Network benchmark definition. Code is inspired by https://qiskit.org/ecosystem/machine-learning/stubs/qiskit_machine_learning.neural_networks.EstimatorQNN.html."""

from __future__ import annotations

from qiskit.circuit import QuantumCircuit
from qiskit.circuit.library import real_amplitudes, z_feature_map, zz_feature_map

from ._registry import register_benchmark


@register_benchmark("qnn", description="Quantum Neural Network (QNN)")
def create_circuit(num_qubits: int) -> QuantumCircuit:
    """Build a quantum neural network ansatz.

    Args:
        num_qubits: Number of input features and qubits.

    Returns:
        A circuit with a feature map, a real-amplitudes ansatz, and final measurements
        on all qubits. One input feature uses a Z map. Two or more use a ZZ map.
    """
    feature_map = z_feature_map if num_qubits == 1 else zz_feature_map
    qc = QuantumCircuit(num_qubits, name="qnn")
    qc.compose(feature_map(num_qubits), inplace=True)
    qc.compose(real_amplitudes(num_qubits, reps=1), inplace=True)
    qc.measure_all()
    return qc
