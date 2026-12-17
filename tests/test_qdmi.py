# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Map benchmarks to hardware snapshots without opening a remote session."""

from __future__ import annotations

from math import pi
from types import SimpleNamespace
from typing import Literal, cast
from unittest.mock import Mock

import pytest
from mqt.core.mlir import CompilerTarget
from mqt.core.qdmi import Device
from mqt.core.qdmi.builtin_driver import open_device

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


def _device(monkeypatch: pytest.MonkeyPatch, *operations: CompilerTarget.OperationCapability) -> Mock:
    """Supply provider-specific domains through an actual MQT Core hardware snapshot."""
    snapshot = CompilerTarget(
        2,
        connectivity=CompilerTarget.Connectivity.all_to_all(),
        native_operations=CompilerTarget.NativeOperations([
            *operations,
            CompilerTarget.OperationCapability("measure", 1, 0),
        ]),
    )
    monkeypatch.setattr(
        "mqt.bench.targets.devices._qdmi.CompilerTarget", SimpleNamespace(from_device=lambda _: snapshot)
    )
    device = Mock(spec=Device, id="custom")
    device.qubits_num.return_value = 2
    return device


def test_iqm_cz(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only direct IQM treats a reported CZ link as symmetric."""
    operation = CompilerTarget.OperationCapability
    device = _device(monkeypatch, operation("prx", 1, 2), operation("cz", 2, 0, [[1, 0]], fidelity=0.98))
    assert set(get_target_for_qdmi(device)["cz"]) == {(1, 0)}
    target = get_target_for_qdmi(device, provider="iqm")
    assert set(target["cz"]) == {(1, 0), (0, 1)}
    assert target["cz"][0, 1].error == pytest.approx(0.02)


def test_forte(monkeypatch: pytest.MonkeyPatch) -> None:
    """Lower IonQ gates, retain ZZ bounds and add virtual Z only for Braket."""
    operation = CompilerTarget.OperationCapability
    device = _device(
        monkeypatch,
        operation("gpi", 1, 1),
        operation("gpi2", 1, 1),
        operation("zz", 2, 1, parameter_bounds=[(0.0, pi / 2)]),
    )
    assert "rz" not in get_target_for_qdmi(device).operation_names
    target = get_target_for_qdmi(device, provider="braket")
    assert target["rz"][0,].duration == target["rz"][0,].error == 0
    assert not target.instruction_supported("rzz", (0, 1), parameters=[pi])
    circuit = get_benchmark("ghz", BenchmarkLevel.MAPPED, 2, target=target)
    assert set(circuit.count_ops()) <= {"gpi", "gpi2", "rzz", "rz", "measure", "barrier"}


def test_partial_virtual_rz(monkeypatch: pytest.MonkeyPatch) -> None:
    """IBEX gets zero-cost virtual rotations only at the advertised sites."""
    operation = CompilerTarget.OperationCapability
    device = _device(monkeypatch, operation("prx", 1, 2), operation("xx", 2, 1), operation("rz", 1, 1, [[1]]))
    target = get_target_for_qdmi(device, provider="braket")
    assert set(target["rz"]) == {(1,)}
    assert target["rz"][1,].duration == target["rz"][1,].error == 0


def test_rigetti(monkeypatch: pytest.MonkeyPatch) -> None:
    """A fixed RX gate cannot serve as an arbitrary rotation in a mapped benchmark."""
    operation = CompilerTarget.OperationCapability
    device = _device(
        monkeypatch,
        *(operation("rx", 1, 1, fixed_parameters=[angle]) for angle in (-pi, pi, pi / 2, -pi / 2)),
        operation("rz", 1, 1),
        operation("cz", 2, 0),
    )
    device.id = "amazon.braket.rigetti.cepheus-1-108q"
    target = get_target_for_qdmi(device)
    assert "rx" not in target.operation_names
    assert target.instruction_supported("rxpi2dg", (1,), parameters=[-pi / 2])
    circuit = get_benchmark("ghz", BenchmarkLevel.MAPPED, 2, target=target)
    assert set(circuit.count_ops()) <= set(target.operation_names) | {"barrier"}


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
    with pytest.raises(ValueError, match="single free phase"):
        get_target_for_qdmi(_device(monkeypatch, operation("gpi", 1, 1, fixed_parameters=[0.1])))
