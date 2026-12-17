# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Test offline provider refreshes without credentials or network access."""

from __future__ import annotations

import json
import runpy
from math import pi
from pathlib import Path
from sys import float_info
from unittest.mock import Mock

import pytest
from mqt.core.qdmi import CustomProperty, Device
from mqt.core.qdmi.builtin_driver import open_device
from qiskit import QuantumCircuit

from mqt.bench.synthetic import generate_routing_benchmark
from mqt.bench.targets import get_device
from mqt.bench.targets.devices._snapshot import (  # ruff:ignore[import-private-name]
    catalog,
    provider_snapshot,
    target_from_snapshot,
)


def _operation(name: str, width: int | None, parameters: int) -> Mock:
    op = Mock(spec=Device.Operation)
    op.name.return_value = name
    op.qubits_num.return_value = width
    op.parameters_num.return_value = parameters
    op.duration.return_value = op.fidelity.return_value = None
    op.sites.return_value = None
    op.query_custom_property.return_value = None
    op.parameter_domain.return_value = []
    op.is_applicable_everywhere.return_value = None
    return op


def _device(device_id: str, *ops: Mock, width: int) -> Mock:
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
    device.is_fully_connected.return_value = None
    device.operations.return_value = ops
    device.query_custom_property.return_value = None
    return device


_REFRESH = Path(__file__).parents[1] / ".github/scripts/refresh_devices.py"


def test_iqm_refresh(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Preserve seeded routing and keep a later loss of provider measurements visible."""
    local = open_device("mqt.sc.iqm.garnet")
    device = Mock(wraps=local, id="iqm.garnet")
    device.query_custom_property.side_effect = lambda prop, _: (
        "calibration-id" if prop == CustomProperty.CUSTOM1 else None
    )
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
    cz.fidelity.side_effect = lambda sites=(): 0.99 if sites else None
    device.operations.return_value = [
        cz,
        *(op for op in local.operations() if op.name() != "cz"),
        _operation("cc_prx", 1, 2),
        _operation("measure_ff", 1, 0),
    ]
    name = "iqm_crystal_20"
    baseline = get_device(name)
    data = json.loads(capture(name, "iqm"))
    assert data["source"]["calibration_set_id"] == "calibration-id"
    assert "if_else" not in data
    assert not {"cc_prx", "measure_ff"} & data["operations"].keys()
    assert data["operations"]["cz"]["placements"][0]["duration"] is None
    reports[name] = data
    target = get_device(name)
    assert "if_else" in target.operation_names
    assert target["cz"][0, 1].duration == baseline["cz"][0, 1].duration
    assert target["cz"][0, 1].error == pytest.approx(0.01)
    circuit, layout = generate_routing_benchmark(baseline, 10, seed=42)
    assert circuit.count_ops()["cz"] == 60
    assert generate_routing_benchmark(target, 10, seed=42) == (circuit, layout)

    # A symmetric gate can have different calibrations in each direction.
    placements = data["operations"]["cz"]["placements"]
    placements[0]["duration"] = 200
    placements.append({"sites": placements[0]["sites"][::-1], "duration": 230, "fidelity": 0.96})
    cz.duration.return_value = 200
    with pytest.raises(ValueError, match="cz error") as loss:
        capture(name, "iqm")
    assert "cz duration" in str(loss.value)
    cz.sites.return_value.extend(reversed(cz.sites.return_value[:2]))
    reports[name] = json.loads(capture(name, "iqm"))
    del cz.sites.return_value[-2:]

    # A provider may reorder new links and the placements of a new gate between reports.
    first, second, third, fourth, fifth = local.sites()[:5]
    device.coupling_map.return_value = [
        *(local.coupling_map() or []),
        (first, third),
        (first, fifth),
        (second, first),
        (fourth, first),
    ]
    cz.sites.return_value.extend([first, third, first, fifth])
    cx = _operation("cx", 2, 0)
    cx.sites.return_value = [first, second, second, first, first, fourth, fourth, first]
    device.operations.return_value.append(cx)
    reports[name] = json.loads(capture(name, "iqm"))
    expanded = get_device(name)
    assert (0, 2) in expanded["cz"]
    expected = generate_routing_benchmark(expanded, 10, seed=42)
    cz.sites.return_value.reverse()
    cx.sites.return_value.reverse()
    reports[name] = json.loads(capture(name, "iqm"))
    assert generate_routing_benchmark(get_device(name), 10, seed=42) == expected

    cz.fidelity.side_effect = None
    cz.fidelity.return_value = None
    with pytest.raises(ValueError, match="cz error"):
        capture(name, "iqm")
    cz.sites.return_value = [first, second]
    with pytest.raises(ValueError, match="Missing cz placements"):
        capture(name, "iqm")
    device.operations.return_value = [op for op in local.operations() if op.name() != "measure"]
    with pytest.raises(ValueError, match="native gates"):
        capture(name, "iqm")
    report = summary.read_text(encoding="utf-8")
    assert "cz error" in report
    assert "Missing cz placements" in report
    assert "native gates" in report
    for gate in ("prx_12", "measure_012"):
        device.operations.return_value = [*local.operations(), _operation(gate, 1, 0)]
        with pytest.raises(ValueError, match="third energy level"):
            capture(name, "iqm")
    device.operations.return_value = local.operations()
    device.name.return_value = f"Model with {token}"
    with pytest.raises(ValueError, match="Refusing to export credentials"):
        capture(name, "iqm")


def test_braket_refresh(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep estimates out of raw data and report new angle limits on the first refresh."""
    measure = _operation("measure", 1, 0)
    unrestricted = (-float_info.max, float_info.max)
    prx = _operation("prx", 1, 2)
    prx.parameter_domain.return_value = [[unrestricted, unrestricted]]
    rz = _operation("rz", 1, 1)
    rz.parameter_domain.return_value = [[unrestricted]]
    rz.fidelity.return_value = 0.998
    ibex = _device(
        "amazon.braket.aqt.ibex-q1",
        prx,
        _operation("xx", 2, 1),
        _operation("x", 1, 0),
        rz,
        measure,
        width=12,
    )
    zz = _operation("zz", 2, 1)
    zz.query_custom_property.return_value = json.dumps({
        "schema": "mqt.operation-parameters.v1",
        "alternatives": [{"bounds": [[0, pi / 2]]}],
    }).encode()
    forte_ids = {
        "ionq_forte_36": "amazon.braket.ionq.forte-1",
        "ionq_forte_enterprise_36": "amazon.braket.ionq.forte-enterprise-1",
    }
    devices = {
        key: _device(key, _operation("gpi", 1, 1), _operation("gpi2", 1, 1), zz, measure, width=36)
        for key in forte_ids.values()
    }
    devices[ibex.id] = ibex
    for device in devices.values():
        device.query_custom_property.return_value = b"mqt.compiler-target.v1:all-to-all-homogeneous"
    summary = tmp_path / "summary.md"
    output = tmp_path / "snapshots"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr("mqt.core.qdmi.builtin_driver.open_device", devices.__getitem__)
    monkeypatch.setattr("importlib.metadata.version", Mock(return_value="1.0"))
    monkeypatch.setattr("sys.argv", [str(_REFRESH), "braket", str(output)])
    # Load the real catalog, then read each staged report without caching it.
    catalog()
    read_report = provider_snapshot.__wrapped__
    monkeypatch.setattr("mqt.bench.targets.devices._snapshot.files", lambda _: tmp_path)
    monkeypatch.setattr("mqt.bench.targets.devices._snapshot.provider_snapshot", read_report)
    assert set(get_device("aqt_ibex_12").operation_names) == {"r", "rz", "rxx", "measure"}
    for name in ("aqt_ibex_12", *forte_ids):
        assert all(p.duration == p.error == 0 for p in get_device(name)["rz"].values())

    # Reject a different device before querying calibrations for every ordered pair.
    devices[ibex.id] = devices[forte_ids["ionq_forte_36"]]
    with pytest.raises(ValueError, match="width"):
        runpy.run_path(str(_REFRESH), run_name="__main__")
    assert not zz.duration.called
    devices[ibex.id] = ibex

    # IBEX must advertise RZ even on the first refresh, before a prior report exists.
    ibex_gates = ibex.operations()
    ibex.operations.return_value = [op for op in ibex_gates if op is not rz]
    with pytest.raises(ValueError, match="native gates"):
        runpy.run_path(str(_REFRESH), run_name="__main__")
    ibex.operations.return_value = ibex_gates
    refresh = runpy.run_path(str(_REFRESH), run_name="__main__")
    data = read_report("aqt_ibex_12")
    assert data is not None
    assert data["operations"]["rxx"]["duration"] is None
    circuit = QuantumCircuit(2)
    circuit.rxx(0.7, 0, 1)
    target = get_device("aqt_ibex_12")
    assert "x" in target.operation_names
    assert target.qubit_properties[0].t1 == pytest.approx(25e-6)
    assert target["rz"][0,].error == pytest.approx(0.002)
    assert circuit.estimate_duration(target, unit="s") == pytest.approx(335e-6)
    for name, device_id in forte_ids.items():
        report = read_report(name)
        assert report is not None
        assert report["source"]["device_id"] == device_id
        assert "rz" not in report["operations"]
        forte = get_device(name)
        assert forte.gate_has_angle_bounds("rzz")
        assert all(p.duration == p.error == 0 for p in forte["rz"].values())
    assert "ionq_forte_36 now restricts RZZ to [0, π/2]" in summary.read_text(encoding="utf-8")

    # Explicit RZ placements must cover every site that had a virtual rotation.
    name = "ionq_forte_enterprise_36"
    enterprise = devices[forte_ids[name]]
    zz.query_custom_property.return_value = None
    for domain in ([], [[unrestricted]]):
        zz.parameter_domain.return_value = domain
        with pytest.raises(ValueError, match="Missing Forte ZZ"):
            refresh["capture"](name, "braket")
    zz.parameter_domain.return_value = [[(0.0, pi / 2)]]
    enterprise.operations.return_value = (*enterprise.operations(), rz)
    rz.sites.return_value = enterprise.sites()[:3]
    with pytest.raises(ValueError, match="Missing rz placements"):
        refresh["capture"](name, "braket")
    rz.sites.return_value = None
    payload = refresh["capture"](name, "braket")
    assert json.loads(payload)["operations"]["rz"]["duration"] is None
    (output / f"{name}.qdmi.json").write_text(payload, encoding="utf-8")
    rotation = get_device(name)["rz"][0,]
    assert rotation.duration == 0
    assert rotation.error == pytest.approx(0.002)

    # A virtual rotation must not hide a lost provider measurement.
    rz.fidelity.return_value = None
    with pytest.raises(ValueError, match="rz error"):
        refresh["capture"]("aqt_ibex_12", "braket")
    (output / "other.qdmi.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="Expected a snapshot for 'other'"):
        read_report("other")


def test_braket_placements(monkeypatch: pytest.MonkeyPatch) -> None:
    """Global gates can still have placement-specific data on a fully connected device."""
    monkeypatch.setattr("importlib.metadata.version", Mock(return_value="1.0"))
    snapshot = runpy.run_path(str(_REFRESH))["_snapshot"]
    expected = get_device("aqt_ibex_12")
    xx = _operation("xx", 2, 1)
    device = _device("amazon.braket.aqt.ibex-q1", xx, _operation("barrier", None, 0), width=12)
    device.is_fully_connected.return_value = True
    with pytest.raises(ValueError, match="Missing placement"):
        snapshot(device, expected, iqm=False)
    xx.is_applicable_everywhere.return_value = True
    first, second = device.sites()[:2]
    xx.fidelity.side_effect = lambda sites=(): 0.99 if sites == (first, second) else None
    target = target_from_snapshot(snapshot(device, expected, iqm=False))
    assert "barrier" in target.operation_names
    assert target["rxx"][0, 1].error == pytest.approx(0.01)
    assert target["rxx"][1, 0].error is None
    xx.sites.return_value = [first, second]
    with pytest.raises(ValueError, match="Conflicting placement"):
        snapshot(device, expected, iqm=False)
    xx.sites.return_value = [first]
    with pytest.raises(ValueError, match="Incomplete placement"):
        snapshot(device, expected, iqm=False)


def test_invalid_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject incompatible schemas and broken links between sites and operations."""
    monkeypatch.setattr("importlib.metadata.version", Mock(return_value="1.0"))
    snapshot = runpy.run_path(str(_REFRESH))["_snapshot"]
    data = snapshot(open_device("mqt.sc.iqm.garnet"), get_device("iqm_crystal_20"), iqm=True)
    with pytest.raises(ValueError, match="snapshot version"):
        target_from_snapshot({**data, "schema_version": 2})
    data["sites"][0]["index"] = 1
    with pytest.raises(ValueError, match="qubit indices"):
        target_from_snapshot(data)
    data["sites"][0]["index"] = 0
    for edge in ([0], [0, 0], [0, data["num_qubits"]]):
        with pytest.raises(ValueError, match="coupling"):
            target_from_snapshot({**data, "coupling_map": [edge]})
    with pytest.raises(ValueError, match="explicit connections"):
        target_from_snapshot({**data, "coupling_map": None, "operations": {"cz": {"duration": None}}})
    cz = data["operations"]["cz"]
    with pytest.raises(ValueError, match="timing"):
        target_from_snapshot({**data, "operations": {"cz": {**cz, "duration": -1}}})
    with pytest.raises(ValueError, match="fidelity"):
        target_from_snapshot({**data, "operations": {"cz": {**cz, "fidelity": 1.1}}})
    placements = cz["placements"]
    with pytest.raises(ValueError, match="coupling"):
        target_from_snapshot({**data, "coupling_map": data["coupling_map"][1:]})
    placements.append(placements[0])
    with pytest.raises(ValueError, match="duplicate operation placement"):
        target_from_snapshot(data)
    placements.clear()
    with pytest.raises(ValueError, match="valid placement"):
        target_from_snapshot(data)
