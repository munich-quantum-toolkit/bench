# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Tests for standard randomized benchmarking."""

from __future__ import annotations

from unittest.mock import Mock

import pytest
from qiskit.primitives import BaseSamplerV2, BitArray, DataBin, SamplerPubResult, StatevectorSampler
from qiskit.quantum_info import Operator
from qiskit.transpiler import PassManager
from qiskit.transpiler.passes import RemoveBarriers

from mqt.bench.randomized_benchmarking import generate_rb_circuits, run_randomized_benchmarking


def test_recovery() -> None:
    """Recover every input state and reproduce independent samples."""
    groups = generate_rb_circuits(2, [4, 1], num_samples=2, seed=17)
    assert groups == generate_rb_circuits(2, [1, 4], num_samples=2, seed=17)
    assert groups[4][0] != groups[4][1]
    for length, circuits in groups.items():
        for circuit in circuits:
            assert circuit.count_ops()["barrier"] >= length
            circuit.remove_final_measurements()
            assert Operator(circuit).equiv(Operator.from_label("II"))


def test_ideal_survival() -> None:
    """The sampler records the all-zero outcome for every ideal shot."""
    result = run_randomized_benchmarking(
        StatevectorSampler(), 1, [1, 3], num_samples=2, shots=16, pass_manager=PassManager([RemoveBarriers()])
    )
    assert result == {1: [1.0, 1.0], 3: [1.0, 1.0]}


def test_sample_order() -> None:
    """Keep distinct survival rates, including samples with no all-zero shots."""
    sampler = Mock(spec=BaseSamplerV2)
    sampler.run.return_value.result.return_value = [
        SamplerPubResult(DataBin(meas=BitArray.from_counts({0: zeros, 1: 4 - zeros}))) for zeros in range(4)
    ]
    assert run_randomized_benchmarking(sampler, 1, [2, 1], num_samples=2, shots=4) == {1: [0, 0.25], 2: [0.5, 0.75]}


@pytest.mark.parametrize(("width", "lengths", "shots"), [(0, [1], 1), (1, [2, 2], 1), (1, [], 1), (1, [1], 0)])
def test_invalid_experiment(width: int, lengths: list[int], shots: int) -> None:
    """Reject invalid experiments before submitting any work."""
    with pytest.raises(ValueError, match="positive"):
        run_randomized_benchmarking(StatevectorSampler(), width, lengths, shots=shots)
