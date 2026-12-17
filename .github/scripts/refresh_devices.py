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
from pathlib import Path
from typing import TYPE_CHECKING

from mqt.core.qdmi.builtin_driver import open_device

from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.targets import get_device

# The release tool shares the internal catalog format with the package.
from mqt.bench.targets.devices._qdmi import snapshot_device  # ruff:ignore[import-private-name]
from mqt.bench.targets.devices._snapshot import (  # ruff:ignore[import-private-name]
    load_snapshot,
    provider_snapshot,
    target_from_snapshot,
)

if TYPE_CHECKING:
    from typing import Literal

    from qiskit.transpiler import Target

    from mqt.bench.targets.devices._snapshot import Snapshot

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


class CalibrationLossError(ValueError):
    """A refresh would discard a known calibration."""


def _report(message: str) -> None:
    """Report only catalog names and known changes, never provider output."""
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as file:
            print(f"- {message}", file=file)
    else:
        print(message)


def _validate_refresh(model: Target, expected: Target, *, report: Snapshot | None = None) -> None:
    """Keep every registered placement, including the links that connect the full device."""
    if model.num_qubits != expected.num_qubits or not set(expected.operation_names) <= set(model.operation_names):
        msg = f"Review the width and native gates for {expected.description} before updating its snapshot."
        _report(msg)
        raise ValueError(msg)

    if report is None and "rzz" in expected.operation_names:
        # The adapter accepts only one bounded RZZ domain.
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
        raise CalibrationLossError(msg)


def capture(name: str, provider: Literal["iqm", "braket"]) -> str:
    """Check that the refreshed model still supports the registered target."""
    device_id = _DEVICES[provider][name]
    iqm = provider == "iqm"
    device = open_device(device_id, token=os.environ["IQM_TOKEN"]) if iqm else open_device(device_id)
    data = snapshot_device(device)
    data["name"] = name
    data["source"].update(
        captured_at=datetime.now(UTC).isoformat(timespec="seconds"),
        mqt_core=version("mqt-core"),
        provider_version=version("iqm-qdmi" if iqm else "amazon-braket-qdmi"),
    )
    payload = json.dumps(data, indent=2, allow_nan=False) + "\n"
    for key in ("IQM_TOKEN", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        secret = os.environ.get(key)
        if secret and json.dumps(secret)[1:-1] in payload:
            msg = "Refusing to export credentials."
            raise ValueError(msg)
    model = load_snapshot(name, provider=data)
    _validate_refresh(model, get_device(name))
    previous = provider_snapshot(name)
    if previous is not None:
        # Catalog estimates and virtual rotations can hide lost measurements.
        # The offline targets already carry the provider's angle bounds.
        _validate_refresh(
            target_from_snapshot({**data, "virtual_rz": False}),
            target_from_snapshot({**previous, "virtual_rz": False}),
            report=data,
        )
    get_benchmark("ghz", BenchmarkLevel.MAPPED, 3, target=model)
    return payload


def main() -> None:
    """Write only a complete, validated provider batch to the staging directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=_DEVICES)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    batch = {}
    losses = []
    for name in _DEVICES[args.provider]:
        _report(f"Reading `{name}`.")
        try:
            batch[name] = capture(name, args.provider)
        except CalibrationLossError as exc:
            losses.append(str(exc))
    if losses:
        parser.error("\n".join(losses))
    args.output.mkdir(parents=True, exist_ok=False)
    for name, payload in batch.items():
        (args.output / f"{name}.qdmi.json").write_text(payload, encoding="utf-8")
    _report("Provider reports keep missing values as null. MQT Bench uses catalog estimates for missing gate data.")


if __name__ == "__main__":
    main()
