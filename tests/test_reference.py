# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Compare compact references with actual MQT Bench output distributions."""

from __future__ import annotations

import json
from typing import Literal

import pytest
from qiskit import ClassicalRegister
from qiskit.providers.basic_provider import BasicSimulator
from qiskit.quantum_info import Statevector

from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.benchmarks import create_circuit
from mqt.bench.reference import ReferenceSpec, get_reference_spec
from mqt.bench.targets import get_device


@pytest.mark.parametrize(
    ("name", "size", "options"),
    [
        ("ghz", 4, {}),
        ("wstate", 4, {}),
        ("grover", 2, {}),
        ("grover", 3, {}),
        ("grover", 4, {}),
        ("bv", 4, {"hidden_string": "110"}),
        ("dj", 4, {"balanced": True}),
        ("dj", 4, {"balanced": False}),
        ("qpeexact", 5, {"seed": None}),
    ],
)
def test_distribution(name: str, size: int, options: dict) -> None:
    """Compare every output, including unmarked states and the flag bit."""
    circuit = create_circuit(name, size, **options)
    reference = get_reference_spec(circuit)
    restored = ReferenceSpec(**json.loads(json.dumps(reference.to_dict())))
    measured = {
        circuit.find_bit(inst.clbits[0]).index: circuit.find_bit(inst.qubits[0]).index
        for inst in circuit
        if inst.name == "measure"
    }
    circuit.remove_final_measurements()
    expected = Statevector(circuit).probabilities([measured[i] for i in range(len(measured))])
    assert [restored.probability(f"{i:0{len(measured)}b}") for i in range(len(expected))] == pytest.approx(expected)


def test_dynamic_bv() -> None:
    """The dynamic circuit writes successive bits from one reused qubit."""
    circuit = create_circuit("bv", 4, dynamic=True, hidden_string="110")
    counts = BasicSimulator().run(circuit, shots=8, seed_simulator=10).result().get_counts()
    assert counts == {"011": 8}
    assert get_reference_spec(circuit).probability("011") == 1


@pytest.mark.parametrize("compiler", ["qiskit", "mqt"])
def test_mapped_reference(compiler: Literal["qiskit", "mqt"]) -> None:
    """Mapping onto a larger device preserves the logical readout."""
    circuit = get_benchmark("dj", BenchmarkLevel.MAPPED, 4, compiler=compiler, target=get_device("iqm_crystal_5"))
    reference = get_reference_spec(circuit)
    assert reference.probability("111") == 1
    with pytest.raises(ValueError, match="binary"):
        reference.probability("00111")
    circuit.add_register(ClassicalRegister(1))
    with pytest.raises(ValueError, match="width"):
        get_reference_spec(circuit)


def test_wide_grover() -> None:
    """Retain small unmarked probabilities without enumerating the search space."""
    reference = get_reference_spec(create_circuit("grover", 61, for_loop=True))
    assert reference.probability("1" + "0" * 60) == pytest.approx(3.20326667e-39, rel=1e-6, abs=0)
    assert reference.probability("0" * 61) == 0


def test_unavailable_reference() -> None:
    """Do not apply a source distribution to a different experiment."""
    mirror = get_benchmark("ghz", BenchmarkLevel.ALG, 3, generate_mirror_circuit=True)
    for circuit in (mirror, create_circuit("randomcircuit", 3)):
        with pytest.raises(ValueError, match="No ideal reference"):
            get_reference_spec(circuit)
    circuit = create_circuit("ghz", 3)
    circuit.metadata["mqt_bench_generation"]["reference"]["model"] = "unknown"
    with pytest.raises(ValueError, match="Unsupported"):
        get_reference_spec(circuit)
