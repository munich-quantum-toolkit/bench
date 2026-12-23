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
from collections import UserDict
from typing import Literal

import pytest
from qiskit import ClassicalRegister
from qiskit.providers.basic_provider import BasicSimulator
from qiskit.quantum_info import Statevector

from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.benchmarks import create_circuit, register_benchmark
from mqt.bench.reference import ReferenceSpec, get_reference_spec
from mqt.bench.targets import get_device


@pytest.mark.parametrize(
    ("name", "size", "options"),
    [
        ("ghz", 1, {}),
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


@pytest.mark.parametrize("compiler", [None, "qiskit", "mqt"])
def test_bv_readout(compiler: Literal["qiskit", "mqt"] | None) -> None:
    """Reusing a qubit or mapping to a larger device preserves the logical readout."""
    if compiler is None:
        circuit = create_circuit("bv", 4, dynamic=True, hidden_string="110")
    else:
        circuit = get_benchmark(
            "bv", BenchmarkLevel.MAPPED, 4, hidden_string="110", compiler=compiler, target=get_device("iqm_crystal_5")
        )
    counts = BasicSimulator().run(circuit, shots=8, seed_simulator=10).result().get_counts()
    assert counts == {"011": 8}
    assert get_reference_spec(circuit).probability("011") == 1


def test_wide_grover() -> None:
    """Retain small unmarked probabilities without enumerating the search space."""
    reference = get_reference_spec(create_circuit("grover", 100, for_loop=True))
    # cos²((2k + 1) asin(1/√N)) / (N - 1) for k = 625280185773148 and N = 2**99.
    assert reference.probability("1" + "0" * 99) == pytest.approx(4.159465492579557e-63, rel=1e-12, abs=0)
    assert reference.probability("0" * 100) == 0


@pytest.mark.parametrize("record_type", [dict, UserDict])
def test_custom_factory_reference(monkeypatch: pytest.MonkeyPatch, record_type: type[dict | UserDict]) -> None:
    """Keep custom metadata when a factory changes the template's measurement outcomes."""
    template = get_benchmark("ghz", BenchmarkLevel.INDEP, 2, compiler="mqt", seed=8)
    template.remove_final_measurements()
    template.x(0)
    template.measure_all()
    template.metadata["mqt_bench"] = "Source circuit header"
    template.metadata["mqt_bench_generation"] = record_type(
        template.metadata["mqt_bench_generation"], variant="flipped"
    )
    monkeypatch.setattr("mqt.bench.benchmarks._registry._REGISTRY", {})
    register_benchmark("flipped_ghz")(lambda _: template)

    assert create_circuit("flipped_ghz", 1).metadata["mqt_bench_generation"] == {"variant": "flipped"}
    custom = get_benchmark("flipped_ghz", BenchmarkLevel.ALG, 1)
    with pytest.raises(ValueError, match="No ideal reference"):
        get_reference_spec(custom)
    generation = custom.metadata["mqt_bench_generation"]
    assert generation["benchmark"] == "flipped_ghz"
    assert generation["circuit_size"] == 1
    assert generation["options"] == {}
    assert generation["variant"] == "flipped"
    assert "mqt_bench" not in custom.metadata
    assert "mqt_bench_compiler" not in custom.metadata
    assert "reference" in template.metadata["mqt_bench_generation"]


def test_unavailable_reference() -> None:
    """Do not apply a source distribution to a different experiment."""
    mirror = get_benchmark("ghz", BenchmarkLevel.ALG, 3, generate_mirror_circuit=True)
    for circuit in (mirror, create_circuit("randomcircuit", 3)):
        with pytest.raises(ValueError, match="No ideal reference"):
            get_reference_spec(circuit)
    circuit = create_circuit("ghz", 3)
    reference = get_reference_spec(circuit)
    for outcome in ("10x", "00111"):
        with pytest.raises(ValueError, match="binary"):
            reference.probability(outcome)
    circuit.add_register(ClassicalRegister(1))
    with pytest.raises(ValueError, match="width"):
        get_reference_spec(circuit)
    circuit = create_circuit("ghz", 3)
    circuit.metadata["mqt_bench_generation"]["reference"]["model"] = "unknown"
    with pytest.raises(ValueError, match="Unsupported"):
        get_reference_spec(circuit)
    for invalid in (None, {"reference": "ghz"}):
        circuit.metadata["mqt_bench_generation"] = invalid
        with pytest.raises(ValueError, match="No ideal reference"):
            get_reference_spec(circuit)
