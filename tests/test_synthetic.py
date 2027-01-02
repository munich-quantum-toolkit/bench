# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Check optimal placements of synthetic routing benchmarks."""

from __future__ import annotations

from math import pi

import pytest
from mqt.core import mlir as core
from mqt.core.qdmi import ProgramFormat
from mqt.core.qdmi.builtin_driver import open_device
from qiskit import transpile
from qiskit.circuit import Parameter
from qiskit.circuit.library import CRXGate, RZZGate
from qiskit.transpiler import Target

from mqt.bench.synthetic import generate_routing_benchmark
from mqt.bench.targets import get_available_device_names, get_device, get_target_for_gateset, get_target_for_qdmi


def test_qdmi_routing() -> None:
    """An open device and its snapshot give the same seeded circuit and layout."""
    device = open_device("mqt.sc.iqm.garnet")
    target = get_target_for_qdmi(device)
    assert generate_routing_benchmark(device, 7, seed=42) == generate_routing_benchmark(target, 7, seed=42)


@pytest.mark.parametrize("name", get_available_device_names())
def test_known_depth(name: str) -> None:
    """The witness realizes every operation and a wire proves the depth bound."""
    target = get_device(name)
    circuit, layout = generate_routing_benchmark(target, 7)
    assert sorted(layout) == list(range(target.num_qubits))
    assert circuit.depth() == 7
    uses = [0] * target.num_qubits
    for inst in circuit:
        sites = tuple(layout[circuit.find_bit(q).index] for q in inst.qubits)
        for q in sites:
            uses[q] += 1
        assert target.instruction_supported(
            operation_name=inst.operation.name, qargs=sites, parameters=inst.operation.params
        )
    assert max(uses) == 7
    mapped = transpile(circuit, target=target, initial_layout=layout, routing_method="none", optimization_level=0)
    assert mapped.depth() == 7


@pytest.mark.parametrize(("name", "cz_count"), [("iqm_crystal_20", 60), ("rigetti_cepheus_108", 370)])
def test_seeded_routing_circuit(name: str, cz_count: int) -> None:
    """Keep the seeded routing workload stable when a device loads from a snapshot."""
    circuit, _ = generate_routing_benchmark(get_device(name), depth=10, seed=42)
    assert circuit.count_ops()["cz"] == cz_count


def test_fixed_gate_parameters() -> None:
    """Editing a generated gate leaves the target and other gates intact."""
    target = Target(num_qubits=2)
    target.add_instruction(RZZGate(0.1))
    circuit, _ = generate_routing_benchmark(target, 2)
    circuit.data[0].operation.params = [0.2]
    assert target.operation_from_name("rzz").params == [0.1]
    assert circuit.data[1].operation.params == [0.1]


def test_fixed_angle_export() -> None:
    """Keep both RX angles serializable on the original MQT Core hardware target."""
    op = core.CompilerTarget.OperationCapability
    hardware = core.CompilerTarget(
        2,
        connectivity=core.CompilerTarget.Connectivity.all_to_all(),
        native_operations=core.CompilerTarget.NativeOperations([
            op("rx", 1, 1, fixed_parameters=[pi]),
            op("rx", 1, 1, fixed_parameters=[pi / 2]),
            op("rz", 1, 1),
            op("cz", 2, 0),
            op("measure", 1, 0),
        ]),
    )
    circuit, _ = generate_routing_benchmark(hardware.to_qiskit(), depth=2, seed=4)
    target = core.TargetEnvironment(hardware, core.PayloadSpecification.from_program_format(ProgramFormat.QPY))
    assert core.serialize_program(circuit, target=target).payload
    assert {inst.operation.params[0] for inst in circuit if inst.name == "rx"} == {pi, pi / 2}


def test_directed_layout() -> None:
    """Bind controlled rotations and preserve the layout on a directed target."""
    target = Target(num_qubits=4)
    target.add_instruction(CRXGate(Parameter("theta")), {(3, 0): None, (1, 2): None})
    target.add_instruction(RZZGate(Parameter("a")), angle_bounds=[(0, pi / 8)])
    circuit, layout = generate_routing_benchmark(target, 3, seed=5)
    assert all(inst.operation.params == [pi / 4] for inst in circuit)
    assert (circuit, layout) == generate_routing_benchmark(target, 3, seed=5)
    mapped = transpile(circuit, target=target, initial_layout=layout, routing_method="none", optimization_level=0)
    assert mapped.count_ops() == {"crx": 6}
    assert mapped.depth() == 3


def test_global_target() -> None:
    """A native gate set permits every placement."""
    target = get_target_for_gateset("ibm_heron", 3)
    circuit, _ = generate_routing_benchmark(target, 1)
    assert circuit.count_ops()["cz"] == 1
    with pytest.raises(ValueError, match="positive"):
        generate_routing_benchmark(target, 0)
    with pytest.raises(ValueError, match="two-qubit"):
        generate_routing_benchmark(Target(num_qubits=2), 1)
    with pytest.raises(ValueError, match="width"):
        generate_routing_benchmark(Target(num_qubits=None), 1)
