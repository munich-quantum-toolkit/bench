# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Map benchmarks to hardware snapshots without opening a remote session."""

from __future__ import annotations

from math import nextafter, pi
from typing import Literal, cast
from unittest.mock import Mock

import pytest
from mqt.core import ddsim
from mqt.core.mlir import CompilerTarget, PayloadSpecification, TargetEnvironment, serialize_program
from mqt.core.qdmi import Device, ProgramFormat
from mqt.core.qdmi.builtin_driver import open_device
from qiskit import QuantumCircuit
from qiskit.circuit import IfElseOp
from qiskit.quantum_info import Operator

from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.targets import get_target_for_qdmi


@pytest.mark.parametrize(
    "device_id",
    ["mqt.sc.default", "mqt.sc.ibm.heron", "mqt.sc.ibm.nighthawk", "mqt.sc.iqm.garnet", "mqt.sc.iqm.emerald"],
)
def test_qdmi_mapping(device_id: str) -> None:
    """Use a hardware model with no executable program format or remote session."""
    device = open_device(device_id)
    target = get_target_for_qdmi(device)
    assert target.num_qubits == device.qubits_num()
    if device_id == "mqt.sc.default":
        assert target.qubit_properties[0].t1 == pytest.approx(100e-6)
        assert target["cz"][0, 1].duration == pytest.approx(180e-9)
        assert target["cz"][0, 1].error == pytest.approx(0.005)
    assert set(target["cz"]) == {(a.index(), b.index()) for a, b in device.coupling_map() or []}
    circuit = get_benchmark("ghz", BenchmarkLevel.MAPPED, 3, target=target)
    assert circuit.count_ops()["measure"] == 3
    assert {tuple(circuit.find_bit(q).index for q in inst.qubits) for inst in circuit.data if inst.name == "cz"} <= set(
        target["cz"]
    )


@pytest.mark.parametrize("level", [BenchmarkLevel.NATIVEGATES, BenchmarkLevel.MAPPED])
def test_open_device_as_target(level: BenchmarkLevel) -> None:
    """Use a local QDMI device directly and record its ID as the target."""
    device = open_device("mqt.sc.iqm.garnet")
    circuit = get_benchmark("ghz", level, 3, target=device)
    assert circuit.metadata["mqt_bench_generation"]["target"] == device.id
    assert circuit.num_qubits == (device.qubits_num() if level is BenchmarkLevel.MAPPED else 3)


def test_ddsim_target() -> None:
    """Keep variable-width instructions alongside native gate aliases."""
    target = get_target_for_qdmi(ddsim.open_device(num_qubits=3))
    assert {"mcx", "mcphase"} <= target.operation_names
    circuit = get_benchmark("ghz", BenchmarkLevel.MAPPED, 3, target=target)
    assert circuit.count_ops()["measure"] == 3


def _device(monkeypatch: pytest.MonkeyPatch, *operations: CompilerTarget.OperationCapability) -> Mock:
    """Supply provider-specific domains through an actual MQT Core hardware snapshot."""
    snapshot = CompilerTarget(
        2,
        connectivity=CompilerTarget.Connectivity.all_to_all(),
        native_operations=CompilerTarget.NativeOperations(operations),
    )
    monkeypatch.setattr(CompilerTarget, "from_device", Mock(return_value=snapshot))
    device = Mock(spec=Device, id="custom")
    device.qubits_num.return_value = 2
    return device


@pytest.mark.parametrize("partial", [False, True])
def test_mapped_mirror_requires_readout(monkeypatch: pytest.MonkeyPatch, *, partial: bool) -> None:
    """Reject mirrors when the device cannot measure an active qubit."""
    operation = CompilerTarget.OperationCapability
    operations = [operation("x", 1, 0)]
    if partial:
        operations.append(operation("measure", 1, 0, [[1]]))
    target = get_target_for_qdmi(_device(monkeypatch, *operations))
    circuit = QuantumCircuit(2)
    circuit.x(0)
    with pytest.raises(ValueError, match="cannot measure qubit 0"):
        get_benchmark(circuit, BenchmarkLevel.MAPPED, target=target, opt_level=0, generate_mirror_circuit=True)


def test_iqm_cz(monkeypatch: pytest.MonkeyPatch) -> None:
    """Applying IQM's CZ convention to a custom device must preserve its other gates."""
    operation = CompilerTarget.OperationCapability
    device = _device(
        monkeypatch,
        operation("x", CompilerTarget.OperationArity.variadic(1), 0),
        operation("rx", 1, 1, fixed_parameters=[pi]),
        operation("rx", 1, 1, fixed_parameters=[pi / 2]),
        operation("cz", 2, 0, [[1, 0]], fidelity=0.98),
    )
    assert set(get_target_for_qdmi(device)["cz"]) == {(1, 0)}
    target = get_target_for_qdmi(device, provider="iqm")
    assert set(target["cz"]) == {(1, 0), (0, 1)}
    assert target["cz"][0, 1].error == pytest.approx(0.02)
    assert "mcx" in target.operation_names
    circuit = QuantumCircuit(2)
    circuit.sx(0)
    circuit.cz(0, 1)
    result = get_benchmark(circuit, BenchmarkLevel.MAPPED, target=target, opt_level=0)
    assert result.count_ops() == {"rx": 1, "cz": 1}


@pytest.mark.parametrize("compiler", ["qiskit", "mqt"])
@pytest.mark.parametrize("level", [BenchmarkLevel.NATIVEGATES, BenchmarkLevel.MAPPED])
def test_mirror_keeps_terminal_phase(
    monkeypatch: pytest.MonkeyPatch, compiler: Literal["qiskit", "mqt"], level: BenchmarkLevel
) -> None:
    """A CZ before readout must survive in both halves of a mirror."""
    op = CompilerTarget.OperationCapability
    gates = [op("rx", 1, 1, fixed_parameters=[pi / 2]), op("rz", 1, 1), op("cz", 2, 0)]
    if level is BenchmarkLevel.MAPPED:
        gates.append(op("measure", 1, 0))
    target = get_target_for_qdmi(_device(monkeypatch, *gates))
    circuit = QuantumCircuit(2, 2)
    circuit.cz(0, 1)
    circuit.measure([0, 1], [0, 1])
    original = circuit.copy()
    result = get_benchmark(circuit, level, target=target, compiler=compiler, generate_mirror_circuit=True)
    assert result.count_ops()["cz"] == result.count_ops()["measure"] == 2
    assert circuit == original
    assert ("measure" in target.operation_names) == (level is BenchmarkLevel.MAPPED)


def test_forte(monkeypatch: pytest.MonkeyPatch) -> None:
    """Lower IonQ gates, retain ZZ bounds and add virtual Z only for Braket."""
    operation = CompilerTarget.OperationCapability
    device = _device(
        monkeypatch,
        operation("gpi", 1, 1),
        operation("gpi2", 1, 1),
        operation("measure", 1, 0),
        operation("zz", 2, 1, [[0, 1]], fidelity=0.98, parameter_bounds=[(0.0, pi / 2)]),
        operation("zz", 2, 1, [[1, 0]], fidelity=0.99, parameter_bounds=[(0.0, pi / 2)]),
    )
    assert "rz" not in get_target_for_qdmi(device).operation_names
    target = get_target_for_qdmi(device, provider="braket")
    rotations = QuantumCircuit(1)
    for name in ("gpi", "gpi2"):
        rotations.append(target.operation_from_name(name), [0])
    assert rotations.num_parameters == 1
    assert target["rz"][0,].duration == target["rz"][0,].error == 0
    assert target["rzz"][0, 1].error == pytest.approx(0.02)
    assert target["rzz"][1, 0].error == pytest.approx(0.01)
    assert not target.instruction_supported("rzz", (0, 1), parameters=[pi])
    circuit = get_benchmark("ghz", BenchmarkLevel.MAPPED, 2, target=target)
    assert set(circuit.count_ops()) <= {"gpi", "gpi2", "rzz", "rz", "measure", "barrier"}


@pytest.mark.parametrize("mirror", [False, True])
def test_partial_virtual_rz(monkeypatch: pytest.MonkeyPatch, *, mirror: bool) -> None:
    """IBEX gets zero-cost virtual rotations only at the advertised sites."""
    operation = CompilerTarget.OperationCapability
    device = _device(
        monkeypatch,
        operation("prx", 1, 2),
        operation("xx", 2, 1, [[0, 1], [1, 0]]),
        operation("rz", 1, 1, [[1]]),
        operation("measure", 1, 0),
    )
    target = get_target_for_qdmi(device, provider="braket")
    assert set(target["rz"]) == {(1,)}
    assert target["rz"][1,].duration == target["rz"][1,].error == 0
    result = get_benchmark("qft", BenchmarkLevel.MAPPED, 2, target=target, opt_level=0, generate_mirror_circuit=mirror)
    assert all(item.qubits == (result.qubits[1],) for item in result.data if item.name == "rz")
    expected = get_benchmark("qft", BenchmarkLevel.ALG, 2, generate_mirror_circuit=mirror)
    result.remove_final_measurements()
    expected.remove_final_measurements()
    assert Operator.from_circuit(result) == Operator(expected)


@pytest.mark.parametrize("compiler", ["qiskit", "mqt"])
def test_rigetti(monkeypatch: pytest.MonkeyPatch, compiler: Literal["qiskit", "mqt"]) -> None:
    """Keep the original RX name and angles when exporting to the device."""
    operation = CompilerTarget.OperationCapability
    angles = (-pi, pi, nextafter(pi / 2, 0), nextafter(-pi / 2, 0))
    device = _device(
        monkeypatch,
        *(operation("rx", 1, 1, fixed_parameters=[angle]) for angle in angles),
        operation("rz", 1, 1),
        operation("cz", 2, 0),
        operation("measure", 1, 0),
    )
    device.id = "amazon.braket.rigetti.cepheus-1-108q"
    target = get_target_for_qdmi(device)
    circuit = get_benchmark("ghz", BenchmarkLevel.MAPPED, 2, target=target, compiler=compiler)
    rotations = {inst.operation.params[0] for inst in circuit if inst.name == "rx"}
    assert rotations
    assert rotations <= set(angles)
    environment = TargetEnvironment(
        CompilerTarget.from_device(device), PayloadSpecification.from_program_format(ProgramFormat.QASM3)
    )
    assert serialize_program(circuit, target=environment).payload


def test_per_site_rx_angles(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two sites can report the same quarter turn at slightly different precision."""
    op = CompilerTarget.OperationCapability
    angles = [pi / 2, nextafter(pi / 2, 0)]
    device = _device(
        monkeypatch,
        *(op("rx", 1, 1, [[i]], fixed_parameters=[angle], fidelity=0.99 - i * 0.01) for i, angle in enumerate(angles)),
        op("rz", 1, 1),
    )
    target = get_target_for_qdmi(device)
    circuit = QuantumCircuit(2)
    circuit.sx([0, 1])
    result = get_benchmark(circuit, BenchmarkLevel.MAPPED, target=target, opt_level=0)
    for key in target.operation_names:
        if target.operation_from_name(key).name == "rx":
            for (site,), props in target[key].items():
                assert props.error == pytest.approx((site + 1) * 0.01)
    emitted = {result.find_bit(inst.qubits[0]).index: inst.operation.params[0] for inst in result if inst.name == "rx"}
    assert emitted == dict(enumerate(angles))


@pytest.mark.parametrize("level", [BenchmarkLevel.NATIVEGATES, BenchmarkLevel.MAPPED])
def test_qiskit_fixed_angles(level: BenchmarkLevel) -> None:
    """A target-wide gate name does not authorize arbitrary angles."""
    op = CompilerTarget.OperationCapability
    target = CompilerTarget(
        1,
        connectivity=CompilerTarget.Connectivity.all_to_all(),
        native_operations=CompilerTarget.NativeOperations([
            *(op(name, 1, 1, fixed_parameters=[angle]) for name in ("rx", "phaseshift") for angle in (pi, pi / 2)),
            op("rz", 1, 1),
        ]),
    ).to_qiskit()
    circuit = QuantumCircuit(1)
    circuit.rx(0.37, 0)
    result = get_benchmark(circuit, level, target=target)
    assert Operator(result).equiv(Operator(circuit))
    assert all(inst.operation.params[0] in {pi, pi / 2} for inst in result if inst.name == "rx")

    circuit = QuantumCircuit(1)
    circuit.p(0.37, 0)
    with pytest.raises(ValueError, match="instruction 'p' outside"):
        get_benchmark(circuit, level, target=target, opt_level=0)

    target.add_instruction(IfElseOp, name="if_else")
    circuit = QuantumCircuit(1, 1)
    with circuit.if_test((circuit.clbits[0], True)):
        circuit.sx(0)
    result = get_benchmark(circuit, level, target=target, opt_level=0)
    assert result.data[0].operation.blocks[0].count_ops() == {"rx": 1}


@pytest.mark.parametrize("level", [BenchmarkLevel.NATIVEGATES, BenchmarkLevel.MAPPED])
@pytest.mark.parametrize("angles", [(-pi, pi), (-pi / 2,), (nextafter(-pi / 2, 0),)])
def test_fixed_rx_mirror(monkeypatch: pytest.MonkeyPatch, level: BenchmarkLevel, angles: tuple[float, ...]) -> None:
    """Mirror an X gate with only fixed half turns or a negative quarter turn.

    A driver can round the quarter turn to a neighboring floating-point value.
    """
    operation = CompilerTarget.OperationCapability
    device = _device(
        monkeypatch,
        *(operation("rx", 1, 1, fixed_parameters=[angle]) for angle in angles),
        operation("rz", 1, 1),
        operation("cz", 2, 0, [[0, 1], [1, 0]]),
        operation("measure", 1, 0),
    )
    target = get_target_for_qdmi(device)
    circuit = QuantumCircuit(2)
    circuit.barrier()  # A barrier alone does not make the second qubit active.
    circuit.x(0)
    mirror = get_benchmark(circuit, level, target=target, generate_mirror_circuit=True)
    assert set(mirror.count_ops()) <= set(target.operation_names) | {"barrier"}
    assert mirror.count_ops()["measure"] == 1
    if level is BenchmarkLevel.MAPPED:
        assert mirror.layout is not None
        assert mirror.layout.final_index_layout() == mirror.layout.initial_index_layout()
    mirror.remove_final_measurements()
    assert Operator.from_circuit(mirror) == Operator(QuantumCircuit(2))


@pytest.mark.parametrize(
    ("gates", "angle"),
    [
        ({"sx": [], "rz": []}, -0.2),
        ({"rz": []}, -0.2),
        ({"sx": []}, 2.5),
        ({"sx": []}, -0.2),
        ({"sx": [], "rz": [[0]]}, 1.9),
        ({"x": [[0]], "sx": [[0]], "rz": []}, 1.9),
    ],
)
@pytest.mark.parametrize("mirror", [False, True])
def test_bounded_rzz_corrections(
    monkeypatch: pytest.MonkeyPatch, gates: dict[str, list[list[int]]], angle: float, *, mirror: bool
) -> None:
    """Keep RZZ rotations in range even when local correction gates are missing."""
    operation = CompilerTarget.OperationCapability
    device = _device(
        monkeypatch,
        *(operation(name, 1, int(name == "rz"), sites) for name, sites in gates.items()),
        operation("rzz", 2, 1, parameter_bounds=[(0, pi / 2)]),
        operation("measure", 1, 0),
    )
    target = get_target_for_qdmi(device)
    circuit = QuantumCircuit(2)
    if "x" in gates:
        circuit.sx(0)
        circuit.x(0)
    circuit.rzz(angle, 0, 1)
    result = get_benchmark(circuit, BenchmarkLevel.MAPPED, target=target, generate_mirror_circuit=mirror)
    if mirror:
        result.remove_final_measurements()
    assert all(
        target.instruction_supported(
            item.name, tuple(result.find_bit(qubit).index for qubit in item.qubits), parameters=item.operation.params
        )
        for item in result.data
        if item.name != "barrier"
    )
    assert Operator.from_circuit(result) == Operator(QuantumCircuit(2) if mirror else circuit)


def test_missing_braket_domain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing driver metadata must not turn a bounded operation into an unrestricted one."""
    operation = CompilerTarget.OperationCapability
    device = _device(monkeypatch, operation("gpi", 1, 1), operation("gpi2", 1, 1), operation("zz", 2, 1))
    with pytest.raises(ValueError, match="RZZ parameter domain"):
        get_target_for_qdmi(device, provider="braket")


def test_unsupported_hardware(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject devices that MQT Bench would otherwise misrepresent."""
    operation = CompilerTarget.OperationCapability
    device = _device(monkeypatch, operation("prx_12", 1, 2))
    with pytest.raises(ValueError, match="higher energy levels"):
        get_target_for_qdmi(device)
    device.qubits_num.return_value = 1
    with pytest.raises(ValueError, match="one site per qubit"):
        get_target_for_qdmi(device)
    with pytest.raises(ValueError, match="Unknown QDMI provider"):
        get_target_for_qdmi(device, provider=cast("Literal['iqm']", "unknown"))


def test_unsupported_rotations(monkeypatch: pytest.MonkeyPatch) -> None:
    """Avoid silently changing the phase or parameter domain of a native gate."""
    operation = CompilerTarget.OperationCapability
    device = _device(monkeypatch, operation("rx", 1, 1))
    device.id = "amazon.braket.rigetti.ankaa-3"
    with pytest.raises(ValueError, match="fixed RX angles"):
        get_target_for_qdmi(device)
    with pytest.raises(ValueError, match="Unsupported fixed RX angle"):
        get_target_for_qdmi(_device(monkeypatch, operation("rx", 1, 1, fixed_parameters=[0.1])))
    with pytest.raises(ValueError, match="bounded rotations"):
        get_target_for_qdmi(_device(monkeypatch, operation("rx", 1, 1, parameter_bounds=[(0.0, pi / 2)])))
    with pytest.raises(ValueError, match="single free phase"):
        get_target_for_qdmi(_device(monkeypatch, operation("gpi", 1, 0)))
    for name, width in (("gpi", 1), ("ry", 1), ("rzz", 2)):
        with pytest.raises(ValueError, match="Unsupported fixed parameters"):
            get_target_for_qdmi(_device(monkeypatch, operation(name, width, 1, fixed_parameters=[pi / 2])))
