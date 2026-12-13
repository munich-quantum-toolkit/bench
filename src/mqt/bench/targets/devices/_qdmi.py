# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Read the hardware properties of an open QDMI device."""

from __future__ import annotations

import json
from itertools import permutations
from math import pi
from typing import TYPE_CHECKING

from ._snapshot import Operation, Placement, Snapshot, device_instruction, target_from_snapshot

if TYPE_CHECKING:
    from mqt.core.qdmi import Device
    from qiskit.transpiler import Target

_ALIASES = {"prx": "r", "xx": "rxx", "zz": "rzz", "cnot": "cx", "i": "id"}
_FIXED_RX = {"rxpi": pi, "rxpidg": -pi, "rxpi2": pi / 2, "rxpi2dg": -pi / 2}


def _read_operation(op: Device.Operation, width: int, sites: list[Device.Site], *, all_to_all: bool) -> Operation:
    """Preserve ordered placements and omit only redundant uniform values."""
    singles = op.sites() if width == 1 else None
    locations = [(site,) for site in singles] if singles is not None else (op.site_pairs() if width == 2 else None)
    if locations is None and not all_to_all:
        msg = f"Missing placement information for {op.name()!r}."
        raise ValueError(msg)
    duration, fidelity = op.duration(), op.fidelity()
    operation: Operation = {"source_name": op.name(), "duration": duration, "fidelity": fidelity}
    placements: list[Placement] = [
        {"sites": [s.index() for s in args], "duration": op.duration(args), "fidelity": op.fidelity(args)}
        for args in (permutations(sites, width) if locations is None else locations)
    ]
    global_scope = locations is None or (width == 1 and singles == sites)
    if not global_scope or any(p["duration"] != duration or p["fidelity"] != fidelity for p in placements):
        operation["placements"] = placements
    return operation


def _gate_variants(op: Device.Operation, provider: str, name: str, operation: Operation) -> dict[str, Operation]:
    """Apply MQT parameter domains even when a manifest renames a device."""
    from mqt.core.qdmi import CustomProperty  # ruff:ignore[import-outside-top-level]

    # Other drivers can use the same custom slot for unrelated binary data.
    raw = op.query_custom_property(CustomProperty.CUSTOM2, bytes)
    required = (provider, name) in {("ibm", "rzz"), ("ionq", "rzz"), ("rigetti", "rx")}
    if not required and (not raw or b"mqt.operation-parameters" not in raw):
        return {name: operation}
    domain = json.loads(raw.rstrip(b"\0")) if raw else {}
    if isinstance(domain, dict) and domain.get("schema") == "mqt.operation-parameters.v1":
        alternatives = domain.get("alternatives")
        if (
            name == "rx"
            and isinstance(alternatives, list)
            and len(alternatives) == len(_FIXED_RX)
            and all({"fixed": [angle]} in alternatives for angle in _FIXED_RX.values())
        ):
            return dict.fromkeys(_FIXED_RX, operation)
        if name == "rzz" and alternatives == [{"bounds": [[0, pi / 2]]}]:
            operation["angle_bounds"] = [(0, pi / 2)]
            return {name: operation}
    msg = f"Missing or unsupported {provider} parameter domain for {op.name()!r}."
    raise ValueError(msg)


def snapshot_device(device: Device) -> Snapshot:
    """Read sites, placements and calibrations directly from a gate-model device."""
    from mqt.core.qdmi import CustomProperty  # ruff:ignore[import-outside-top-level]

    if device.id.startswith("pasqal."):
        msg = "Pasqal QDMI accepts Pulser sequences. MQT Bench requires a gate-model device."
        raise ValueError(msg)
    sites = sorted(device.sites(), key=lambda s: s.index())
    if device.id in {"iqm.sirius", "iqm.sirius.mock"} and len(sites) > device.qubits_num():
        msg = "Sirius requires resonator MOVE gates. Use get_device('iqm_sirius_16') for the logical CZ model."
        raise ValueError(msg)
    if not sites or len(sites) != device.qubits_num() or device.zones():
        msg = "Only devices with one regular site per qubit are supported."
        raise ValueError(msg)

    braket = device.id.startswith("amazon.braket.")
    provider = device.id.split(".")[2] if braket else device.id.partition(".")[0]
    metadata = device.query_custom_property(CustomProperty.CUSTOM2, bytes)
    all_to_all = (metadata or b"").rstrip(b"\0") == b"mqt.compiler-target.v1:all-to-all-homogeneous"
    edges = device.coupling_map()
    data: Snapshot = {
        "schema_version": 1,
        "name": device.id,
        "source": {
            "device_id": device.id,
            "name": device.name(),
            "version": device.version(),
            "library_version": device.library_version(),
        },
        "num_qubits": len(sites),
        "sites": [{"index": s.index(), "name": s.name(), "t1": s.t1(), "t2": s.t2()} for s in sites],
        "duration_unit": device.duration_unit(),
        "duration_scale_factor": device.duration_scale_factor(),
        "coupling_map": "all-to-all"
        if all_to_all
        else ([[a.index(), b.index()] for a, b in edges] if edges is not None else None),
        "operations": {},
    }
    if device.id.startswith("iqm."):
        data["source"]["calibration_set_id"] = device.query_custom_property(CustomProperty.CUSTOM1, str)
    operations = data["operations"]
    for op in device.operations():
        raw = op.name()
        if raw in {"prx_12", "measure_012"}:
            msg = f"IQM operation {raw!r} uses a third energy level. MQT Bench supports only qubit operations."
            raise ValueError(msg)
        if raw == "if_else":
            data["if_else"] = True
            continue
        if raw == "barrier":
            data["barrier"] = True
            continue
        name = _ALIASES.get(raw, raw)
        gate = device_instruction(name)
        width = op.qubits_num()
        if width is None or width != gate.num_qubits or op.parameters_num() != len(gate.params):
            msg = f"Unsupported QDMI operation or signature {raw!r}."
            raise ValueError(msg)
        operation = _read_operation(op, width, sites, all_to_all=all_to_all)
        if device.id.startswith("iqm.") and name == "cz":
            # Direct IQM lists each symmetric CZ link once.
            operation["symmetric"] = True
        variants = _gate_variants(op, provider, name, operation)
        if operations.keys() & variants.keys():
            msg = f"Duplicate QDMI operation {raw!r}."
            raise ValueError(msg)
        operations.update(variants)
    if not operations:
        msg = "Device has no supported operations."
        raise ValueError(msg)
    if braket and (provider == "ionq" or (provider == "aqt" and "rz" in operations)):
        # Record the MQT Bench frame convention separately from provider data.
        data["virtual_rz"] = True
    return data


def get_target_for_qdmi(device: Device) -> Target:
    """Build a fresh Qiskit target from an open QDMI device without submitting jobs.

    The device must report one site per qubit and placements for each one-
    and two-qubit operation. The caller owns the session and its credentials.
    """
    return target_from_snapshot(snapshot_device(device))
