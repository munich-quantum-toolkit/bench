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
from collections.abc import Callable
from importlib import import_module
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

_REFRESH = Path(__file__).parents[1] / ".github/scripts/refresh_devices.py"
with pytest.MonkeyPatch.context() as path:
    path.syspath_prepend(str(_REFRESH.parent))
    refresh = import_module(_REFRESH.stem)

_GARNET = "iqm_crystal_20"
_IBEX = "aqt_ibex_12"
_FORTE_IDS = {
    "ionq_forte_36": "amazon.braket.ionq.forte-1",
    "ionq_forte_enterprise_36": "amazon.braket.ionq.forte-enterprise-1",
}
_UNRESTRICTED = (-float_info.max, float_info.max)
_TOKEN = 'sample"token'
_Capture = Callable[[str, str], dict]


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
    # Exercise a scaled QDMI unit outside the usual microsecond and nanosecond range.
    device.duration_unit.return_value = "cs"
    device.duration_scale_factor.return_value = 1e-7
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


@pytest.fixture(autouse=True)
def _offline_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Stub provider versions for the release tool and isolate workflow output."""
    monkeypatch.setattr(refresh, "version", lambda _: "1.0")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))


@pytest.fixture
def capture(monkeypatch: pytest.MonkeyPatch) -> _Capture:
    """Use each successful capture as the previous report for that device."""
    reports = {}
    monkeypatch.setattr("mqt.bench.targets.devices._snapshot.provider_snapshot", reports.get)
    monkeypatch.setattr(refresh, "provider_snapshot", reports.get)

    def update(name: str, provider: str) -> dict:
        if payload := refresh.capture(name, provider):
            reports[name] = json.loads(payload)
        return reports[name]

    return update


def _gate(device: Mock, name: str) -> Mock:
    return next(op for op in device.operations() if op.name() == name)


@pytest.fixture
def garnet(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Give the local Garnet model a calibrated CZ in one direction per link."""
    local = open_device("mqt.sc.iqm.garnet")
    device = Mock(wraps=local, id="iqm.garnet")
    device.query_custom_property.side_effect = lambda prop, _: (
        "calibration-id" if prop == CustomProperty.CUSTOM1 else None
    )
    monkeypatch.setenv("IQM_TOKEN", _TOKEN)
    monkeypatch.setattr(refresh, "open_device", Mock(return_value=device))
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
    return device


@pytest.mark.usefixtures("garnet")
def test_iqm_refresh(capture: _Capture) -> None:
    """Keep raw measurements separate from estimates and preserve seeded routing."""
    baseline = get_device(_GARNET)
    data = capture(_GARNET, "iqm")
    assert data["source"]["calibration_set_id"] == "calibration-id"
    assert "if_else" not in data
    assert not {"cc_prx", "measure_ff"} & data["operations"].keys()
    assert data["operations"]["cz"]["placements"][0]["duration"] is None
    target = get_device(_GARNET)
    assert {"if_else", "store"} <= set(target.operation_names)
    assert target["cz"][0, 1].duration == baseline["cz"][0, 1].duration
    assert target["cz"][0, 1].error == pytest.approx(0.01)
    assert target["cz"][0, 1] is not target["cz"][1, 0]
    circuit, layout = generate_routing_benchmark(baseline, 10, seed=42)
    assert circuit.count_ops()["cz"] == 60
    assert generate_routing_benchmark(target, 10, seed=42) == (circuit, layout)

    # A uniform CZ calibration uses the coupling map for its placements.
    del data["operations"]["cz"]["placements"]
    assert get_device(_GARNET)["cz"].keys() == target["cz"].keys()


def test_iqm_directional_calibrations(garnet: Mock, capture: _Capture) -> None:
    """A symmetric CZ cannot replace a distinct reading for the reverse link."""
    cz = _gate(garnet, "cz")
    placements = capture(_GARNET, "iqm")["operations"]["cz"]["placements"]
    placements[0].update(duration=0, fidelity=0.0)
    placements.append({"sites": placements[0]["sites"][::-1], "duration": 230, "fidelity": 0.96})
    reported = get_device(_GARNET)["cz"][tuple(placements[0]["sites"])]
    assert reported.duration == 0
    assert reported.error == 1
    cz.duration.return_value = 200
    with pytest.raises(ValueError, match="cz error") as loss:
        capture(_GARNET, "iqm")
    assert "cz duration" in str(loss.value)
    cz.sites.return_value.extend(reversed(cz.sites.return_value[:2]))
    capture(_GARNET, "iqm")


def test_iqm_routing_order(garnet: Mock, capture: _Capture) -> None:
    """Reordering new links or gates must preserve seeded routing."""
    cz = _gate(garnet, "cz")
    first, second, third, fourth, fifth = garnet.sites()[:5]
    garnet.coupling_map.return_value = [
        *(garnet.coupling_map() or []),
        (first, third),
        (first, fifth),
        (second, first),
        (fourth, first),
    ]
    cz.sites.return_value.extend([first, third, first, fifth])
    cx = _operation("cx", 2, 0)
    cx.sites.return_value = [first, second, second, first, first, fourth, fourth, first]
    garnet.operations.return_value.append(cx)
    capture(_GARNET, "iqm")
    expanded = get_device(_GARNET)
    assert (0, 2) in expanded["cz"]
    expected = generate_routing_benchmark(expanded, 10, seed=42)
    cz.sites.return_value.reverse()
    cx.sites.return_value.reverse()
    capture(_GARNET, "iqm")
    assert generate_routing_benchmark(get_device(_GARNET), 10, seed=42) == expected


@pytest.mark.parametrize("loss", ["cz error", "Missing cz placements", "native gates"])
def test_iqm_loss(garnet: Mock, capture: _Capture, tmp_path: Path, loss: str) -> None:
    """Report each loss, even if a catalog estimate can fill the gap."""
    capture(_GARNET, "iqm")
    cz = _gate(garnet, "cz")
    if loss == "cz error":
        cz.fidelity.side_effect = None
        cz.fidelity.return_value = None
    elif loss == "Missing cz placements":
        cz.sites.return_value = garnet.sites()[:2]
    else:
        garnet.operations.return_value = [op for op in garnet.operations() if op.name() != "measure"]
    with pytest.raises(ValueError, match=loss):
        capture(_GARNET, "iqm")
    assert loss in (tmp_path / "summary.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("gate", ["prx_12", "measure_012"])
def test_iqm_third_level(garnet: Mock, capture: _Capture, gate: str) -> None:
    """Reject operations that use a third energy level."""
    garnet.operations.return_value.append(_operation(gate, 1, 0))
    with pytest.raises(ValueError, match="third energy level"):
        capture(_GARNET, "iqm")


def test_iqm_credentials(garnet: Mock, capture: _Capture) -> None:
    """Reject credentials even when JSON escapes them."""
    garnet.name.return_value = f"Model with {_TOKEN}"
    with pytest.raises(ValueError, match="Refusing to export credentials"):
        capture(_GARNET, "iqm")


@pytest.fixture
def braket(monkeypatch: pytest.MonkeyPatch) -> dict[str, Mock]:
    """Expose the Braket devices through their QDMI identifiers."""
    prx = _operation("prx", 1, 2)
    prx.parameter_domain.return_value = [[_UNRESTRICTED, _UNRESTRICTED]]
    rz = _operation("rz", 1, 1)
    rz.parameter_domain.return_value = [[_UNRESTRICTED]]
    rz.fidelity.return_value = 0.998
    ibex = _device(
        "amazon.braket.aqt.ibex-q1",
        prx,
        _operation("xx", 2, 1),
        _operation("x", 1, 0),
        rz,
        _operation("measure", 1, 0),
        width=12,
    )
    devices = {_IBEX: ibex}
    for name, device_id in _FORTE_IDS.items():
        zz = _operation("zz", 2, 1)
        zz.query_custom_property.return_value = json.dumps({
            "schema": "mqt.operation-parameters.v1",
            "alternatives": [{"bounds": [[0, pi / 2]]}],
        }).encode()
        devices[name] = _device(
            device_id, _operation("gpi", 1, 1), _operation("gpi2", 1, 1), zz, _operation("measure", 1, 0), width=36
        )
    for device in devices.values():
        device.query_custom_property.return_value = b"mqt.compiler-target.v1:all-to-all-homogeneous"
    by_id = {device.id: device for device in devices.values()}
    monkeypatch.setattr(refresh, "open_device", by_id.__getitem__)
    return devices


def test_braket_refresh(braket: dict[str, Mock], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Round-trip the whole batch and report the new Forte angle restriction."""
    summary = tmp_path / "summary.md"
    output = tmp_path / "snapshots"
    monkeypatch.setattr("sys.argv", [str(_REFRESH), "braket", str(output)])
    # Load the real catalog, then read each staged report without caching it.
    catalog()
    read_report = provider_snapshot.__wrapped__
    monkeypatch.setattr("mqt.bench.targets.devices._snapshot.files", lambda _: tmp_path)
    monkeypatch.setattr("mqt.bench.targets.devices._snapshot.provider_snapshot", read_report)
    monkeypatch.setattr(refresh, "provider_snapshot", read_report)
    assert set(get_device(_IBEX).operation_names) == {"r", "rz", "rxx", "measure"}
    for name in (_IBEX, *_FORTE_IDS):
        assert all(p.duration == p.error == 0 for p in get_device(name)["rz"].values())

    refresh.main()
    data = read_report(_IBEX)
    assert data is not None
    assert data["operations"]["rxx"]["duration"] is None
    circuit = QuantumCircuit(2)
    circuit.rxx(0.7, 0, 1)
    target = get_device(_IBEX)
    assert "x" in target.operation_names
    assert target.qubit_properties[0].t1 == pytest.approx(25e-6)
    assert target["rz"][0,].error == pytest.approx(0.002)
    assert circuit.estimate_duration(target, unit="s") == pytest.approx(335e-6)
    for name, device_id in _FORTE_IDS.items():
        report = read_report(name)
        assert report is not None
        assert report["source"]["device_id"] == device_id
        assert "rz" not in report["operations"]
        report["source"]["captured_at"] = "2020-01-01T00:00:00+00:00"
        (output / f"{name}.qdmi.json").write_text(json.dumps(report), encoding="utf-8")
        forte = get_device(name)
        assert forte.gate_has_angle_bounds("rzz")
        assert all(p.duration == p.error == 0 for p in forte["rz"].values())
    assert "ionq_forte_36 now restricts RZZ to [0, π/2]" in summary.read_text(encoding="utf-8")

    (output / "other.qdmi.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="Expected a snapshot for 'other'"):
        read_report("other")

    # A new query time alone should leave the stored reports untouched.
    repeat = tmp_path / "repeat"
    monkeypatch.setattr("sys.argv", [str(_REFRESH), "braket", str(repeat)])
    refresh.main()
    assert not list(repeat.glob("*.qdmi.json"))

    braket[_IBEX].version.return_value = "2.0"
    changed = tmp_path / "changed"
    monkeypatch.setattr("sys.argv", [str(_REFRESH), "braket", str(changed)])
    refresh.main()
    assert list(changed.iterdir()) == [changed / f"{_IBEX}.qdmi.json"]


def test_invalid_batch(
    braket: dict[str, Mock], monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Report each invalid device and withhold the entire batch."""
    ibex = braket[_IBEX]
    xx = _gate(ibex, "xx")
    ibex.qubits_num.return_value = 36
    forte = braket["ionq_forte_36"]
    rz = _operation("rz", 1, 1)
    rz.sites.return_value = forte.sites()[:3]
    forte.operations.return_value = (*forte.operations(), rz)
    output = tmp_path / "snapshots"
    monkeypatch.setattr("sys.argv", [str(_REFRESH), "braket", str(output)])
    with pytest.raises(SystemExit):
        refresh.main()
    errors = capsys.readouterr().err
    assert "width of aqt_ibex_12" in errors
    assert "Missing rz placements on ionq_forte_36" in errors
    xx.duration.assert_not_called()
    braket["ionq_forte_enterprise_36"].operations.assert_called()
    assert not output.exists()


def test_ibex_requires_rz(braket: dict[str, Mock], capture: _Capture) -> None:
    """Require RZ even before the first IBEX report."""
    ibex = braket[_IBEX]
    ibex.operations.return_value = [op for op in ibex.operations() if op.name() != "rz"]
    with pytest.raises(ValueError, match="native gates"):
        capture(_IBEX, "braket")


def test_ibex_lost_calibration(braket: dict[str, Mock], capture: _Capture) -> None:
    """A virtual rotation must not hide a lost provider measurement."""
    capture(_IBEX, "braket")
    _gate(braket[_IBEX], "rz").fidelity.return_value = None
    with pytest.raises(ValueError, match="rz error"):
        capture(_IBEX, "braket")


@pytest.mark.parametrize("domain", [[], [[_UNRESTRICTED]]])
def test_forte_requires_bounds(braket: dict[str, Mock], capture: _Capture, domain: list) -> None:
    """Reject missing and unbounded ZZ domains."""
    name = "ionq_forte_enterprise_36"
    zz = _gate(braket[name], "zz")
    zz.query_custom_property.return_value = None
    zz.parameter_domain.return_value = domain
    with pytest.raises(ValueError, match="Missing Forte ZZ"):
        capture(name, "braket")


def test_forte_explicit_rz(braket: dict[str, Mock], capture: _Capture) -> None:
    """Explicit RZ placements must cover every site that had a virtual rotation."""
    name = "ionq_forte_enterprise_36"
    capture(name, "braket")
    enterprise = braket[name]
    zz = _gate(enterprise, "zz")
    zz.query_custom_property.return_value = None
    zz.parameter_domain.return_value = [[(0.0, pi / 2)]]
    rz = _operation("rz", 1, 1)
    rz.fidelity.return_value = 0.998
    enterprise.operations.return_value = (*enterprise.operations(), rz)
    rz.sites.return_value = enterprise.sites()[:3]
    with pytest.raises(ValueError, match="Missing rz placements"):
        capture(name, "braket")
    rz.sites.return_value = None
    assert capture(name, "braket")["operations"]["rz"]["duration"] is None
    rotation = get_device(name)["rz"][0,]
    assert rotation.duration == 0
    assert rotation.error == pytest.approx(0.002)


def test_braket_placements() -> None:
    """Global gates can still have placement-specific data on a fully connected device."""
    expected = get_device(_IBEX)
    xx = _operation("xx", 2, 1)
    device = _device("amazon.braket.aqt.ibex-q1", xx, _operation("barrier", None, 0), width=12)
    device.is_fully_connected.return_value = True
    with pytest.raises(ValueError, match="Missing placement"):
        refresh.read_snapshot(device, expected, iqm=False)
    xx.is_applicable_everywhere.return_value = True
    first, second = device.sites()[:2]
    xx.fidelity.side_effect = lambda sites=(): 0.99 if sites == (first, second) else None
    target = target_from_snapshot(refresh.read_snapshot(device, expected, iqm=False))
    assert "barrier" in target.operation_names
    assert target["rxx"][0, 1].error == pytest.approx(0.01)
    assert target["rxx"][1, 0].error is None
    xx.sites.return_value = [first, second]
    with pytest.raises(ValueError, match="Conflicting placement"):
        refresh.read_snapshot(device, expected, iqm=False)
    xx.sites.return_value = [first]
    with pytest.raises(ValueError, match="Incomplete placement"):
        refresh.read_snapshot(device, expected, iqm=False)


def test_invalid_snapshot() -> None:
    """Reject incompatible schemas and broken links between sites and operations."""
    data = refresh.read_snapshot(open_device("mqt.sc.iqm.garnet"), get_device(_GARNET), iqm=True)
    with pytest.raises(ValueError, match="snapshot version"):
        target_from_snapshot({**data, "schema_version": 2})
    site = data["sites"][0]
    site["index"] = 1
    with pytest.raises(ValueError, match="qubit indices"):
        target_from_snapshot(data)
    site["index"] = 0
    for field in ("t1", "t2"):
        site[field] = 0
        with pytest.raises(ValueError, match="coherence"):
            target_from_snapshot(data)
        site[field] = None
    for edge in ([0], [0, 0], [0, data["num_qubits"]]):
        with pytest.raises(ValueError, match="coupling"):
            target_from_snapshot({**data, "coupling_map": [edge]})
    with pytest.raises(ValueError, match="explicit connections"):
        target_from_snapshot({**data, "coupling_map": None, "operations": {"cz": {"duration": None}}})
    cz = data["operations"]["cz"]
    with pytest.raises(ValueError, match="timing"):
        target_from_snapshot({**data, "operations": {"cz": {**cz, "duration": -1}}})
    for fidelity in (1.1, -1e-17):  # The latter rounds to an error of exactly one.
        with pytest.raises(ValueError, match="fidelity"):
            target_from_snapshot({**data, "operations": {"cz": {**cz, "fidelity": fidelity}}})
    placements = cz["placements"]
    with pytest.raises(ValueError, match="coupling"):
        target_from_snapshot({**data, "coupling_map": data["coupling_map"][1:]})
    placements.append(placements[0])
    with pytest.raises(ValueError, match="duplicate operation placement"):
        target_from_snapshot(data)
    placements.clear()
    with pytest.raises(ValueError, match="valid placement"):
        target_from_snapshot(data)
