# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Generate and run standard randomized benchmarking sequences."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from qiskit.circuit import QuantumCircuit
from qiskit.quantum_info import Clifford, random_clifford

if TYPE_CHECKING:
    from collections.abc import Sequence

    from qiskit.primitives import BaseSamplerV2
    from qiskit.transpiler import PassManager


def generate_rb_circuits(
    num_qubits: int, lengths: Sequence[int], *, num_samples: int = 3, seed: int | None = 10
) -> dict[int, list[QuantumCircuit]]:
    """Build measured Clifford sequences grouped by length.

    Each sample uses prefixes of one random sequence. Each length excludes
    the final recovery Clifford. Barriers preserve Clifford boundaries.

    Args:
        num_qubits: Number of qubits per Clifford.
        lengths: Distinct positive sequence lengths.
        num_samples: Number of independent sequences per length.
        seed: Seed for the Clifford generator. Use None for fresh randomness.

    Returns:
        Circuits in order of increasing length. Ideal shots give all zeros.
    """
    if num_qubits < 1 or num_samples < 1:
        msg = "num_qubits and num_samples must be positive."
        raise ValueError(msg)
    if not lengths or min(lengths) < 1 or len(set(lengths)) != len(lengths):
        msg = "Supply distinct positive sequence lengths."
        raise ValueError(msg)

    rng = np.random.default_rng(seed)
    circuits: dict[int, list[QuantumCircuit]] = {length: [] for length in sorted(lengths)}
    for _ in range(num_samples):
        prefix = QuantumCircuit(num_qubits)
        product = Clifford(prefix)
        previous = 0
        for length, samples in circuits.items():
            for _ in range(previous, length):
                gate = random_clifford(num_qubits, seed=rng)
                prefix.compose(gate.to_circuit(), inplace=True)
                prefix.barrier()
                product = product.compose(gate)
            circuit = prefix.copy()
            circuit.compose(product.adjoint().to_circuit(), inplace=True)
            circuit.measure_all()
            samples.append(circuit)
            previous = length
    return circuits


def run_randomized_benchmarking(
    sampler: BaseSamplerV2,
    num_qubits: int,
    lengths: Sequence[int],
    *,
    num_samples: int = 3,
    shots: int = 1024,
    seed: int | None = 10,
    pass_manager: PassManager | None = None,
) -> dict[int, list[float]]:
    """Run one sampler job and return the all-zero fraction for each sequence.

    Args:
        sampler: Qiskit V2 sampler that runs the circuits.
        num_qubits: Number of qubits per Clifford.
        lengths: Distinct positive sequence lengths.
        num_samples: Number of independent sequences per length.
        shots: Shots per sequence.
        seed: Seed for sequence generation. The sampler controls shot noise.
        pass_manager: Optional compilation and physical layout for the sampler.

    Returns:
        Survival probabilities by length in sample order, before curve fitting.
    """
    if shots < 1:
        msg = "shots must be positive."
        raise ValueError(msg)
    groups = generate_rb_circuits(num_qubits, lengths, num_samples=num_samples, seed=seed)
    circuits = [circuit for samples in groups.values() for circuit in samples]
    if pass_manager is not None:
        circuits = pass_manager.run(circuits)
    results = sampler.run(circuits, shots=shots).result()
    survival: dict[int, list[float]] = {length: [] for length in groups}
    keys = (length for length in groups for _ in range(num_samples))
    for length, result in zip(keys, results, strict=True):
        bits = result.data.meas
        survival[length].append(bits.get_int_counts().get(0, 0) / bits.num_shots)
    return survival
