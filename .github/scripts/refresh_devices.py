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
from mqt.bench.targets.devices._snapshot import target_from_snapshot  # ruff:ignore[import-private-name]

if TYPE_CHECKING:
    from qiskit.transpiler import Target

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
    """A refresh would discard a known calibration without approval."""


def _validate_refresh(model: Target, expected: Target, *, allow_calibration_loss: bool) -> None:
    """Keep every registered placement, including the links that connect the full device."""
    if model.num_qubits != expected.num_qubits or not set(expected.operation_names) <= set(model.operation_names):
        msg = f"Review the width and native gates for {expected.description} before updating its snapshot."
        raise ValueError(msg)

    lost = set()
    for gate in expected.operation_names:
        before, after = expected[gate], model[gate]
        if not before.keys() <= after.keys():
            msg = f"Missing {gate} placements on {expected.description}."
            raise ValueError(msg)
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
        if summary := os.getenv("GITHUB_STEP_SUMMARY"):
            # Only the existing catalog supplies the names in this report.
            with Path(summary).open("a", encoding="utf-8") as file:
                print(msg, file=file)
        if not allow_calibration_loss:
            raise CalibrationLossError(msg)


def capture(name: str, device_id: str, *, allow_calibration_loss: bool = False) -> str:
    """Check that the refreshed model still supports the registered target."""
    iqm = device_id.startswith("iqm.")
    device = open_device(device_id, token=os.environ["IQM_TOKEN"]) if iqm else open_device(device_id)
    data = snapshot_device(device)
    data["name"] = name
    data["source"].update(
        captured_at=datetime.now(UTC).isoformat(timespec="seconds"),
        mqt_core=version("mqt-core"),
        provider_version=version("iqm-qdmi" if iqm else "amazon-braket-qdmi"),
    )
    if iqm:
        # MQT Bench allows classical control of IQM pulses.
        data["if_else"] = True
    payload = json.dumps(data, indent=2, allow_nan=False) + "\n"
    for key in ("IQM_TOKEN", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        secret = os.environ.get(key)
        if secret and json.dumps(secret)[1:-1] in payload:
            msg = "Refusing to export credentials."
            raise ValueError(msg)
    model = target_from_snapshot(json.loads(payload))
    _validate_refresh(model, get_device(name), allow_calibration_loss=allow_calibration_loss)
    get_benchmark("ghz", BenchmarkLevel.MAPPED, 3, target=model)
    return payload


def main() -> None:
    """Write only a complete, validated provider batch to the staging directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=_DEVICES)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--allow-calibration-loss", action="store_true", help="Allow known calibrations to become null."
    )
    args = parser.parse_args()
    batch = {}
    losses = []
    for name, device_id in _DEVICES[args.provider].items():
        try:
            batch[name] = capture(name, device_id, allow_calibration_loss=args.allow_calibration_loss)
        except CalibrationLossError as exc:
            losses.append(str(exc))
    if losses:
        parser.error("\n".join(losses))
    args.output.mkdir(parents=True, exist_ok=False)
    for name, payload in batch.items():
        (args.output / f"{name}.json").write_text(payload, encoding="utf-8")


if __name__ == "__main__":
    main()
