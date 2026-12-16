# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Test QDMI targets and the offline device catalog."""

from __future__ import annotations

import json
import runpy
from math import pi
from pathlib import Path
from typing import Literal, cast
from unittest.mock import Mock

import pytest
from mqt.core.qdmi import CustomProperty, Device
from mqt.core.qdmi.builtin_driver import open_device
from qiskit import QuantumCircuit

from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.synthetic import generate_routing_benchmark
from mqt.bench.targets import get_device, get_target_for_qdmi
from mqt.bench.targets.devices._qdmi import snapshot_device  # ruff:ignore[import-private-name]
from mqt.bench.targets.devices._snapshot import provider_snapshot, target_from_snapshot  # ruff:ignore[import-private-name]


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


def _operation(name: str, width: int, parameters: int) -> Mock:
    op = Mock(spec=Device.Operation)
    op.name.return_value = name
    op.qubits_num.return_value = width
    op.parameters_num.return_value = parameters
    op.duration.return_value = op.fidelity.return_value = None
    op.sites.return_value = None
    op.query_custom_property.return_value = None
    op.parameter_domain = Mock(return_value=[])
    op.is_applicable_everywhere = Mock(return_value=None)
    return op


def _device(device_id: str, *ops: Mock, width: int = 2) -> Mock:
    device = Mock(spec=Device, id=device_id)
    device.name.return_value = "Test QPU"
    device.version.return_value = device.library_version.return_value = "1.0"
    device.duration_unit.return_value = "us"
    device.duration_scale_factor.return_value = 0.001
    device.zones.return_value = []
    device.qubits_num.return_value = width
    sites = [Mock(spec=Device.Site) for _ in range(width)]
    for i, site in enumerate(sites):
        site.name.return_value = f"QB{i + 1}"
        site.index.return_value = i
        site.t1.return_value = 25000
        site.t2.return_value = None
    device.sites.return_value = sites
    device.coupling_map.return_value = None
    device.is_fully_connected = Mock(return_value=None)
    device.operations.return_value = ops
    device.query_custom_property.return_value = None
    return device


@pytest.mark.parametrize(("scale", "tick"), [(0.001, 1e-9), (None, 1e-6)])
def test_iqm_snapshot(scale: float | None, tick: float) -> None:
    """Preserve site labels, time scales, direction and missing calibration through JSON."""
    rotation = _operation("prx", 1, 2)
    cz = _operation("cz", 2, 0)
    device = _device("iqm.garnet", rotation, cz)
    device.duration_scale_factor.return_value = scale
    first, second = device.sites()
    device.query_custom_property.side_effect = lambda prop, _: (
        "calibration-id" if prop == CustomProperty.CUSTOM1 else None
    )
    rotation.sites.return_value = [second]
    rotation.duration.return_value = 0
    device.coupling_map.return_value = [(second, first)]
    cz.sites.return_value = [second, first]
    cz.duration.side_effect = lambda sites=(), _params=(): None if sites else 200
    cz.fidelity.side_effect = lambda sites=(), _params=(): 0.997 if sites else 0.99
    data = json.loads(json.dumps(snapshot_device(device)))
    assert data["source"]["calibration_set_id"] == "calibration-id"
    assert data["sites"][1]["name"] == "QB2"
    assert data["coupling_map"] == [[1, 0]]
    model = target_from_snapshot(data)
    assert model.qubit_properties[0].t1 == pytest.approx(25000 * tick)
    assert model.qubit_properties[0].t2 is None
    assert set(model["r"]) == {(1,)}
    assert model["r"][1,].duration == 0
    assert model["r"][1,].error is None
    assert set(model["cz"]) == {(1, 0), (0, 1)}
    assert data["operations"]["cz"]["placements"][0]["duration"] is None
    assert model["cz"][1, 0].duration == pytest.approx(200 * tick)
    assert model["cz"][1, 0].error == pytest.approx(0.003)

    device.id = "custom.qpu"
    assert set(get_target_for_qdmi(device)["cz"]) == {(1, 0)}
    assert get_target_for_qdmi(device, provider="iqm")["cz"][0, 1].error == pytest.approx(0.003)
    source = snapshot_device(device, provider="iqm")["source"]
    assert source["device_id"] == "custom.qpu"
    assert source["calibration_set_id"] == "calibration-id"


def test_ibm_capabilities() -> None:
    """Keep control flow and require the fractional RZZ angle limits."""
    zz = _operation("rzz", 2, 1)
    device = _device("ibm.default", zz, _operation("if_else", 0, 0))
    device.is_fully_connected.return_value = True
    zz.sites.return_value = device.sites()
    with pytest.raises(ValueError, match="parameter domain"):
        get_target_for_qdmi(device)
    zz.query_custom_property.return_value = json.dumps({
        "schema": "mqt.operation-parameters.v1",
        "alternatives": [{"bounds": [[0, pi / 2]]}],
    }).encode()
    for device_id in ("ibm.default", "custom.qpu"):
        device.id = device_id
        target = get_target_for_qdmi(device)
        assert "if_else" in target.operation_names
        assert set(target["rzz"]) == {(0, 1)}
        assert target.instruction_supported("rzz", (0, 1), parameters=[pi / 2])
        assert not target.instruction_supported("rzz", (0, 1), parameters=[pi])


@pytest.mark.parametrize(
    ("device_id", "standard"),
    [
        ("amazon.braket.ionq.forte-1", True),
        ("amazon.braket.default", False),
        ("custom.qpu", True),
        ("custom.qpu", False),
    ],
)
def test_braket_ionq(device_id: str, *, standard: bool) -> None:
    """Keep the Forte frame convention when a manifest renames the Braket device."""
    zz = _operation("zz", 2, 1)
    device = _device(device_id, _operation("gpi", 1, 1), _operation("gpi2", 1, 1), zz, _operation("measure", 1, 0))
    device.duration_unit.return_value = device.duration_scale_factor.return_value = None
    for site in device.sites():
        site.t1.return_value = None
    if standard:
        device.is_fully_connected.return_value = True
        for op in device.operations():
            op.is_applicable_everywhere.return_value = True
        zz.parameter_domain.return_value = [[(0.0, pi / 2)]]
    else:
        device.query_custom_property.return_value = b"mqt.compiler-target.v1:all-to-all-homogeneous"
        zz.query_custom_property.return_value = json.dumps({
            "schema": "mqt.operation-parameters.v1",
            "alternatives": [{"bounds": [[0, pi / 2]]}],
        }).encode()
    model = get_target_for_qdmi(device)
    assert set(model["rzz"]) == {(0, 1), (1, 0)}
    assert model.gate_has_angle_bounds("rzz")
    assert model["rz"][0,].duration == model["rz"][0,].error == 0
    circuit = get_benchmark("ghz", BenchmarkLevel.MAPPED, 2, target=model)
    assert circuit.count_ops()["rzz"] == 1


@pytest.mark.parametrize("device_id", ["amazon.braket.aqt.ibex-q1", "custom.qpu"])
def test_braket_aqt(device_id: str) -> None:
    """IBEX virtual Z rotations take no time even if a manifest renames the device."""
    device = _device(device_id, _operation("prx", 1, 2), _operation("xx", 2, 1), _operation("rz", 1, 1))
    device.query_custom_property.return_value = b"mqt.compiler-target.v1:all-to-all-homogeneous"
    if device_id == "custom.qpu":
        assert get_target_for_qdmi(device)["rz"][0,].duration is None
        target = get_target_for_qdmi(device, provider="braket")
    else:
        target = get_target_for_qdmi(device)
    circuit = QuantumCircuit(1)
    circuit.rz(0.7, 0)
    assert circuit.estimate_duration(target, unit="s") == 0
    assert target["rz"][0,].error == 0


@pytest.mark.parametrize("standard", [True, False])
def test_braket_rigetti(*, standard: bool) -> None:
    """Preserve fixed RX angles and their device-wide and site-specific calibrations."""
    rx = _operation("rx", 1, 1)
    device = _device("amazon.braket.rigetti.cepheus-1-108q", rx, _operation("barrier", 0, 0))
    rx.sites.return_value = device.sites()
    with pytest.raises(ValueError, match="parameter domain"):
        get_target_for_qdmi(device)
    angles = (-pi, -pi / 2, pi / 2, pi)
    if standard:
        rx.sites.return_value = None
        rx.is_applicable_everywhere.return_value = True
        rx.parameter_domain.return_value = [[(angle, angle)] for angle in angles]
    else:
        rx.query_custom_property.return_value = json.dumps({
            "schema": "mqt.operation-parameters.v1",
            "alternatives": [{"fixed": [angle]} for angle in angles],
        }).encode()
    first, second = device.sites()
    durations = {((), pi): 50, ((first,), pi): 48, ((), pi / 2): 25}
    fidelities = {((), -pi): 0.99, ((second,), -pi): 0.98, ((), -pi / 2): 0.995}
    rx.duration.side_effect = lambda sites=(), params=(): durations.get((tuple(sites), *params))
    rx.fidelity.side_effect = lambda sites=(), params=(): fidelities.get((tuple(sites), *params))
    model = get_target_for_qdmi(device)
    assert "rx" not in model.operation_names
    assert "barrier" in model.operation_names
    assert model.instruction_supported("rxpi2dg", (1,), parameters=[-pi / 2])
    assert not model.instruction_supported("rxpi2dg", (1,), parameters=[0.1])
    assert model["rxpi"][0,].duration == pytest.approx(48e-9)
    assert model["rxpi"][1,].duration == pytest.approx(50e-9)
    assert model["rxpi2"][0,].duration == pytest.approx(25e-9)
    assert model["rxpidg"][0,].error == pytest.approx(0.01)
    assert model["rxpidg"][1,].error == pytest.approx(0.02)
    assert model["rxpi2dg"][1,].error == pytest.approx(0.005)
    assert model["rxpi"][0,].error is None


def test_unsupported_qdmi_data() -> None:
    """Do not infer missing placements, guess units or drop unknown operations."""
    cz = _operation("cz", 2, 0)
    device = _device("example", cz)
    device.is_fully_connected.return_value = True
    with pytest.raises(ValueError, match="placement"):
        get_target_for_qdmi(device)
    device.is_fully_connected.return_value = None
    device.query_custom_property.return_value = b"mqt.compiler-target.v1:all-to-all-homogeneous"
    for sites in ([], device.sites()[:1]):
        cz.sites.return_value = sites
        with pytest.raises(ValueError, match="placement"):
            get_target_for_qdmi(device)
    cz.sites.return_value = device.sites()
    device.duration_unit.return_value = None
    with pytest.raises(ValueError, match="duration unit"):
        get_target_for_qdmi(device)
    device.duration_unit.return_value = "us"
    device.duration_scale_factor.return_value = 0
    with pytest.raises(ValueError, match="duration unit"):
        get_target_for_qdmi(device)
    device.duration_scale_factor.return_value = 1
    cz.fidelity.return_value = 1.01
    with pytest.raises(ValueError, match="fidelity"):
        get_target_for_qdmi(device)
    for operations, reason in (
        ([cz, cz], "Duplicate"),
        ([_operation("rz", 1, 0)], "signature"),
        ([], "no supported operations"),
        ([_operation("move", 2, 0)], "move"),
    ):
        device.operations.return_value = operations
        with pytest.raises(ValueError, match=reason):
            get_target_for_qdmi(device)
    device.qubits_num.return_value = 1
    with pytest.raises(ValueError, match="one regular site"):
        get_target_for_qdmi(device)
    device.id = "iqm.sirius"
    with pytest.raises(ValueError, match="resonator MOVE"):
        get_target_for_qdmi(device)
    with pytest.raises(ValueError, match="Pulser"):
        get_target_for_qdmi(_device("pasqal.fresnel"))
    for name in ("prx_12", "measure_012"):
        with pytest.raises(ValueError, match=rf"{name}.*third energy level"):
            get_target_for_qdmi(_device("iqm.garnet", _operation(name, 1, 0)))
    with pytest.raises(ValueError, match="provider"):
        get_target_for_qdmi(_device("custom.qpu"), provider=cast('Literal["iqm", "braket"]', "unknown"))


def test_invalid_snapshot() -> None:
    """Reject incompatible schemas and broken links between sites and operations."""
    data = json.loads(json.dumps(snapshot_device(open_device("mqt.sc.default"))))
    with pytest.raises(ValueError, match="snapshot version"):
        target_from_snapshot({**data, "schema_version": 2})
    data["sites"][0]["index"] = 1
    with pytest.raises(ValueError, match="qubit indices"):
        target_from_snapshot(data)
    data["sites"][0]["index"] = 0
    for edge in ([0, 0], [0, data["num_qubits"]]):
        with pytest.raises(ValueError, match="coupling"):
            target_from_snapshot({**data, "coupling_map": [edge]})
    placements = data["operations"]["cz"]["placements"]
    placements.append(placements[0])
    with pytest.raises(ValueError, match="duplicate operation placement"):
        target_from_snapshot(data)
    placements.clear()
    with pytest.raises(ValueError, match="valid placement"):
        target_from_snapshot(data)


_REFRESH = Path(__file__).parents[1] / ".github/scripts/refresh_devices.py"


def test_iqm_refresh(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Preserve seeded routing and keep a later loss of provider measurements visible."""
    local = open_device("mqt.sc.iqm.garnet")
    device = Mock(wraps=local, id="iqm.garnet")
    token = 'sample"token'
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("IQM_TOKEN", token)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr("mqt.core.qdmi.builtin_driver.open_device", Mock(return_value=device))
    monkeypatch.setattr("importlib.metadata.version", Mock(return_value="1.0"))
    reports = {}
    monkeypatch.setattr("mqt.bench.targets.devices._snapshot.provider_snapshot", reports.get)
    refresh = runpy.run_path(str(_REFRESH))
    capture = refresh["capture"]

    cz = Mock(wraps=next(op for op in local.operations() if op.name() == "cz"))
    cz.sites.return_value = [site for a, b in reversed(local.coupling_map() or []) for site in (b, a)]
    cz.duration.return_value = None
    cz.fidelity.side_effect = lambda sites, _: 0.99 if sites else None
    device.operations.return_value = [cz, *(op for op in local.operations() if op.name() != "cz")]
    name = "iqm_crystal_20"
    catalog = get_device(name)
    data = json.loads(capture(name, "iqm.garnet"))
    assert "if_else" not in data
    assert data["operations"]["cz"]["placements"][0]["duration"] is None
    reports[name] = data
    target = get_device(name)
    assert "if_else" in target.operation_names
    assert target["cz"][0, 1].duration == catalog["cz"][0, 1].duration
    assert target["cz"][0, 1].error == pytest.approx(0.01)
    assert generate_routing_benchmark(target, 10, seed=42) == generate_routing_benchmark(catalog, 10, seed=42)

    cz.fidelity.side_effect = None
    cz.fidelity.return_value = None
    with pytest.raises(ValueError, match="cz error"):
        capture(name, "iqm.garnet")
    assert "cz error" in summary.read_text(encoding="utf-8")
    first, second, third = local.sites()[:3]
    cz.sites.return_value = [first, second, second, third]
    with pytest.raises(ValueError, match="Missing cz placements"):
        capture(name, "iqm.garnet")
    device.operations.return_value = [op for op in local.operations() if op.name() != "measure"]
    with pytest.raises(ValueError, match="width and native gates"):
        capture(name, "iqm.garnet")
    device.operations.return_value = local.operations()
    device.name.return_value = f"Model with {token}"
    with pytest.raises(ValueError, match="Refusing to export credentials"):
        capture(name, "iqm.garnet")


def test_braket_refresh(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep estimates out of raw data and report new angle limits on the first refresh."""
    measure = _operation("measure", 1, 0)
    rz = _operation("rz", 1, 1)
    rz.fidelity.return_value = 0.998
    ibex = _device(
        "amazon.braket.aqt.ibex-q1",
        _operation("prx", 1, 2),
        _operation("xx", 2, 1),
        rz,
        measure,
        width=12,
    )
    zz = _operation("zz", 2, 1)
    zz.parameter_domain.return_value = [[(0.0, pi / 2)]]
    forte = _device(
        "amazon.braket.ionq.forte-1", _operation("gpi", 1, 1), _operation("gpi2", 1, 1), zz, measure, width=36
    )
    for device in (ibex, forte):
        device.query_custom_property.return_value = b"mqt.compiler-target.v1:all-to-all-homogeneous"
    summary = tmp_path / "summary.md"
    output = tmp_path / "snapshots"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr("mqt.core.qdmi.builtin_driver.open_device", lambda key: ibex if key == ibex.id else forte)
    monkeypatch.setattr("importlib.metadata.version", Mock(return_value="1.0"))
    monkeypatch.setattr("sys.argv", [str(_REFRESH), "braket", str(output)])
    # Redirect only provider reports. Use the real catalog for the first refresh.
    get_device("aqt_ibex_12")
    monkeypatch.setattr("mqt.bench.targets.devices._snapshot.files", lambda _: tmp_path)
    provider_snapshot.cache_clear()
    try:
        for name in ("aqt_ibex_12", "ionq_forte_36", "ionq_forte_enterprise_36"):
            assert all(p.duration == p.error == 0 for p in get_device(name)["rz"].values())
        refresh = runpy.run_path(str(_REFRESH), run_name="__main__")
        provider_snapshot.cache_clear()
        data = provider_snapshot("aqt_ibex_12")
        assert data is not None
        assert data["operations"]["rxx"]["duration"] is None
        circuit = QuantumCircuit(2)
        circuit.rxx(0.7, 0, 1)
        target = get_device("aqt_ibex_12")
        assert target["rz"][0,].error == pytest.approx(0.002)
        assert circuit.estimate_duration(target, unit="s") == pytest.approx(335e-6)
        assert get_device("ionq_forte_36").gate_has_angle_bounds("rzz")
        assert "ionq_forte_36 now restricts RZZ to [0, π/2]" in summary.read_text(encoding="utf-8")
        # A virtual rotation must not hide a lost provider measurement.
        rz.fidelity.return_value = None
        with pytest.raises(ValueError, match="rz error"):
            refresh["capture"]("aqt_ibex_12", ibex.id)
        (output / "other.qdmi.json").write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(ValueError, match="Expected a snapshot for 'other'"):
            provider_snapshot("other")
    finally:
        provider_snapshot.cache_clear()
