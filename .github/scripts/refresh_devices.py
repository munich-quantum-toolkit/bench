# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Capture the hardware models approved for a pre-release refresh."""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from importlib.metadata import version
from itertools import permutations
from math import perm
from pathlib import Path
from sys import float_info
from typing import TYPE_CHECKING

from mqt.core.qdmi import CustomProperty
from mqt.core.qdmi.builtin_driver import open_device

from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.targets import get_device

# The release tool shares the internal catalog format with the package.
from mqt.bench.targets.devices._snapshot import (  # ruff:ignore[import-private-name]
    Placement,
    load_snapshot,
    provider_snapshot,
    target_from_snapshot,
)
from mqt.bench.targets.gatesets._compilation import RZZ_INTERVAL  # ruff:ignore[import-private-name]
from mqt.bench.targets.gatesets._gates import FIXED_RX, target_instruction  # ruff:ignore[import-private-name]

if TYPE_CHECKING:
    from typing import Literal

    from mqt.core.qdmi import Device
    from qiskit.transpiler import Target

    from mqt.bench.targets.devices._snapshot import Operation, Snapshot

_DEVICES = {
    "iqm": {
        "iqm_crystal_20": "iqm.garnet",
        "iqm_crystal_54": "iqm.emerald",
    },
    "braket": {
        "aqt_ibex_12": "amazon.braket.aqt.ibex-q1",
        "ionq_forte_36": "amazon.braket.ionq.forte-1",
        "ionq_forte_enterprise_36": "amazon.braket.ionq.forte-enterprise-1",
    },
}
_ALIASES = {"prx": "r", "xx": "rxx", "zz": "rzz", "cnot": "cx", "i": "id"}


def _bounded_rzz(op: Device.Operation, name: str, free_params: int) -> bool:
    """Only Forte's ZZ interval is supported among restricted gates."""
    domain = op.parameter_domain()
    if domain:
        # A single fully open alternative admits every parameter tuple.
        if [(-float_info.max, float_info.max)] * free_params in domain:
            return False
        bounded = domain == [[RZZ_INTERVAL]]
    else:
        # Older drivers describe the same interval in CUSTOM2.
        raw = op.query_custom_property(CustomProperty.CUSTOM2, bytes)
        if not raw or b"mqt.operation-parameters" not in raw:
            return False
        metadata = json.loads(raw.rstrip(b"\0"))
        bounded = (
            isinstance(metadata, dict)
            and metadata.get("schema") == "mqt.operation-parameters.v1"
            and metadata.get("alternatives") == [{"bounds": [list(RZZ_INTERVAL)]}]
        )
    if name != "rzz" or not bounded:
        msg = f"Unsupported parameter domain for {op.name()!r}."
        raise ValueError(msg)
    return True


def _read_gate(
    op: Device.Operation, name: str, sites: list[Device.Site], *, all_to_all: bool | None, homogeneous: bool
) -> Operation:
    """Read gate defaults and each placement before applying catalog estimates."""
    gate = target_instruction(name, {})
    width = op.qubits_num()
    free_params = 0 if name in FIXED_RX else len(gate.params)
    if width not in (1, 2) or width != gate.num_qubits or op.parameters_num() != free_params:
        msg = f"Unsupported QDMI signature for {name!r}."
        raise ValueError(msg)
    reported = op.sites()
    everywhere = op.is_applicable_everywhere()
    if reported is None:
        complete = homogeneous if everywhere is None else everywhere
        if not complete:
            msg = f"Missing placement information for {name!r}."
            raise ValueError(msg)
        locations = permutations(sites, width)
    else:
        if not reported or len(reported) % width:
            msg = f"Incomplete placement for {name!r}."
            raise ValueError(msg)
        complete = len(reported) == width * perm(len(sites), width)
        if everywhere is not None and everywhere != complete:
            msg = f"Conflicting placement information for {name!r}."
            raise ValueError(msg)
        locations = (tuple(reported[i : i + width]) for i in range(0, len(reported), width))
    if width == 2 and complete and all_to_all is False:
        msg = f"Global placement for {name!r} requires full connectivity."
        raise ValueError(msg)

    operation: Operation = {"source_name": op.name(), "duration": op.duration(), "fidelity": op.fidelity()}
    if _bounded_rzz(op, name, free_params):
        operation["angle_bounds"] = [RZZ_INTERVAL]
    # Even globally supported gates can carry site-specific calibrations.
    placements = [
        Placement(sites=[s.index() for s in args], duration=op.duration(args), fidelity=op.fidelity(args))
        for args in locations
    ]
    if (
        reported is not None
        or (width == 2 and not all_to_all)
        or any(p["duration"] != operation["duration"] or p["fidelity"] != operation["fidelity"] for p in placements)
    ):
        operation["placements"] = placements
    return operation


def read_snapshot(device: Device, expected: Target, *, iqm: bool) -> Snapshot:
    """Record the approved provider's raw values, including missing measurements."""
    width = device.qubits_num()
    if width != expected.num_qubits:
        msg = f"Review the width of {expected.description} before updating its snapshot."
        _report(msg)
        raise ValueError(msg)
    sites = sorted(device.sites(), key=lambda s: s.index())
    if not sites or len(sites) != width or device.zones():
        msg = "Only devices with one regular site per qubit are supported."
        raise ValueError(msg)
    # The legacy marker guarantees both connectivity and operation scope.
    all_to_all = device.is_fully_connected()
    homogeneous = False
    if all_to_all is None:
        metadata = device.query_custom_property(CustomProperty.CUSTOM2, bytes)
        homogeneous = (metadata or b"").rstrip(b"\0") == b"mqt.compiler-target.v1:all-to-all-homogeneous"
        if homogeneous:
            all_to_all = True
    edges = device.coupling_map()
    if edges is not None and all_to_all is not None and all_to_all != (len(edges) == perm(len(sites), 2)):
        msg = "The coupling map conflicts with the device's connectivity flag."
        raise ValueError(msg)
    data: Snapshot = {
        "schema_version": 1,
        "name": expected.description,
        "source": {
            "device_id": device.id,
            "name": device.name(),
            "version": device.version(),
            "library_version": device.library_version(),
            "captured_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "mqt_core": version("mqt-core"),
            "provider_version": version("iqm-qdmi" if iqm else "amazon-braket-qdmi"),
        },
        "num_qubits": len(sites),
        "sites": [{"index": s.index(), "name": s.name(), "t1": s.t1(), "t2": s.t2()} for s in sites],
        "duration_unit": device.duration_unit(),
        "duration_scale_factor": device.duration_scale_factor(),
        "coupling_map": [[a.index(), b.index()] for a, b in edges]
        if edges is not None
        else ("all-to-all" if all_to_all else None),
        "operations": {},
    }
    if iqm:
        data["source"]["calibration_set_id"] = device.query_custom_property(CustomProperty.CUSTOM1, str)
    operations = data["operations"]
    for op in device.operations():
        raw = op.name()
        if iqm and raw in {"cc_prx", "measure_ff"}:
            # MQT Core omits IQM feedback primitives from hardware targets.
            continue
        if raw in {"prx_12", "measure_012"}:
            msg = f"IQM operation {raw!r} uses a third energy level."
            raise ValueError(msg)
        if raw in ("if_else", "barrier"):
            width = op.qubits_num()
            if (
                raw in data
                or width
                or (width == 0 and op.parameters_num())
                or op.sites()
                or op.is_applicable_everywhere() is False
            ):
                msg = f"Unsupported or duplicate QDMI directive {raw!r}."
                raise ValueError(msg)
            data[raw] = True
            continue
        gate = _ALIASES.get(raw, raw)
        if gate in operations:
            msg = f"Duplicate QDMI operation {raw!r}."
            raise ValueError(msg)
        operations[gate] = _read_gate(op, gate, sites, all_to_all=all_to_all, homogeneous=homogeneous)
        if iqm and gate == "cz":
            operations[gate]["symmetric"] = True
    if not iqm and {"gpi", "gpi2", "rzz"} <= operations.keys() and "angle_bounds" not in operations["rzz"]:
        msg = f"Missing Forte ZZ parameter domain on {device.id!r}."
        raise ValueError(msg)
    return data


def _report(message: str) -> None:
    """Report only catalog names and known changes, never provider output."""
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as file:
            print(f"- {message}", file=file)
    else:
        print(message)


def _validate_refresh(model: Target, expected: Target, *, report: Snapshot | None = None) -> None:
    """Keep every registered placement, including the links that connect the full device."""
    if not set(expected.operation_names) <= set(model.operation_names):
        msg = f"Review the native gates for {expected.description} before updating its snapshot."
        _report(msg)
        raise ValueError(msg)

    if report is None and "rzz" in expected.operation_names:
        # The release tool accepts only one bounded RZZ domain.
        bounded = model.gate_has_angle_bounds("rzz")
        if bounded != expected.gate_has_angle_bounds("rzz"):
            if not bounded:
                msg = f"{expected.description} lost its RZZ angle limits."
                _report(msg)
                raise ValueError(msg)
            _report(f"{expected.description} now restricts RZZ to [0, π/2]. Folding angles can change gate counts.")

    lost = set()
    for gate in expected.operation_names:
        before, after = expected[gate], model[gate]
        if not before.keys() <= after.keys():
            msg = f"Missing {gate} placements on {expected.description}."
            _report(msg)
            raise ValueError(msg)
        operation = report["operations"].get(gate) if report is not None else None
        if operation and operation.get("symmetric"):
            # A mirrored link cannot replace a distinct reading for the reverse direction.
            reported = {tuple(p["sites"]) for p in operation.get("placements", [])}
            for pair in before.keys() - reported:
                old, reverse = before[pair], before[pair[::-1]]
                if old.duration is not None and old.duration != reverse.duration:
                    lost.add(f"{gate} duration")
                if old.error is not None and old.error != reverse.error:
                    lost.add(f"{gate} error")
        for sites, old in before.items():
            new = after[sites]
            if old is None:
                continue
            if old.duration is not None and (new is None or new.duration is None):
                lost.add(f"{gate} duration")
            if old.error is not None and (new is None or new.error is None):
                lost.add(f"{gate} error")

    new_sites = model.qubit_properties
    for index, old_site in enumerate(expected.qubit_properties or []):
        new_site = new_sites[index] if new_sites else None
        if old_site.t1 is not None and (new_site is None or new_site.t1 is None):
            lost.add("T1")
        if old_site.t2 is not None and (new_site is None or new_site.t2 is None):
            lost.add("T2")
    if lost:
        msg = f"{model.description} would lose calibration data for {', '.join(sorted(lost))}."
        _report(msg)
        raise ValueError(msg)


def capture(name: str, provider: Literal["iqm", "braket"]) -> str:
    """Check that the refreshed model still supports the registered target."""
    device_id = _DEVICES[provider][name]
    iqm = provider == "iqm"
    device = open_device(device_id, token=os.environ["IQM_TOKEN"]) if iqm else open_device(device_id)
    expected = get_device(name)
    data = read_snapshot(device, expected, iqm=iqm)
    payload = json.dumps(data, indent=2, allow_nan=False) + "\n"
    for key in ("IQM_TOKEN", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        secret = os.environ.get(key)
        if secret and json.dumps(secret)[1:-1] in payload:
            msg = "Refusing to export credentials."
            raise ValueError(msg)
    model = load_snapshot(name, provider=data)
    _validate_refresh(model, expected)
    previous = provider_snapshot(name)
    if previous is not None:
        # Compare raw reports because catalog estimates can hide lost measurements.
        _validate_refresh(target_from_snapshot(data), target_from_snapshot(previous), report=data)
    get_benchmark("ghz", BenchmarkLevel.MAPPED, 3, target=model)
    return payload


def main() -> None:
    """Stage changed reports only after the whole provider batch passes validation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=_DEVICES)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    batch = {}
    errors = {}
    for name in _DEVICES[args.provider]:
        _report(f"Reading `{name}`.")
        try:
            payload = capture(name, args.provider)
        except ValueError as exc:
            errors[name] = str(exc)
            continue
        previous = provider_snapshot(name)
        if previous is not None:
            # Compare JSON values so angle bounds use arrays in both reports.
            current = json.loads(payload)
            current["source"]["captured_at"] = previous["source"].get("captured_at")
            if current == previous:
                continue
        batch[name] = payload
    if errors:
        _report(f"Validation failed for {', '.join(errors)}. No reports were written.")
        parser.error("\n".join(f"{name}: {error}" for name, error in errors.items()))
    args.output.mkdir(parents=True, exist_ok=False)
    if not batch:
        _report("All provider reports are up to date.")
        return
    for name, payload in batch.items():
        (args.output / f"{name}.qdmi.json").write_text(payload, encoding="utf-8")
    _report("Provider reports keep missing values as null. MQT Bench uses catalog estimates for missing gate data.")


if __name__ == "__main__":
    main()
