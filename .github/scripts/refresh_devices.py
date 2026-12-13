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

from mqt.core.qdmi.builtin_driver import open_device

from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.targets import get_device

# The release tool shares the internal catalog format with the package.
from mqt.bench.targets.devices._qdmi import snapshot_device  # ruff:ignore[import-private-name]
from mqt.bench.targets.devices._snapshot import target_from_snapshot  # ruff:ignore[import-private-name]

_DEVICES = {
    "iqm": {
        "iqm_crystal_20": "iqm.garnet",
        "iqm_crystal_54": "iqm.emerald",
    },
    "braket": {
        "aqt_ibex_12": "amazon.braket.aqt.ibex-q1",
        "ionq_forte_36": "amazon.braket.ionq.forte-1",
        "ionq_forte_enterprise_36": "amazon.braket.ionq.forte-enterprise-1",
        "rigetti_cepheus_108": "amazon.braket.rigetti.cepheus-1-108q",
    },
}


def capture(name: str, device_id: str) -> str:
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
    expected = get_device(name)
    if model.num_qubits != expected.num_qubits or not set(expected.operation_names) <= set(model.operation_names):
        msg = f"Review the width and native gates for {name} before updating its snapshot."
        raise ValueError(msg)
    get_benchmark("ghz", BenchmarkLevel.MAPPED, 3, target=model)
    return payload


def main() -> None:
    """Write only a complete, validated provider batch to the staging directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=_DEVICES)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    batch = {name: capture(name, device_id) for name, device_id in _DEVICES[args.provider].items()}
    args.output.mkdir(parents=True, exist_ok=False)
    for name, payload in batch.items():
        (args.output / f"{name}.json").write_text(payload, encoding="utf-8")


if __name__ == "__main__":
    main()
