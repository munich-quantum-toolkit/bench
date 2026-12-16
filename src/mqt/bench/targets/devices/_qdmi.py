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
from math import perm, pi
from typing import TYPE_CHECKING, Literal

from ..gatesets._gates import FIXED_RX, target_instruction
from ._snapshot import Operation, Placement, Snapshot, target_from_snapshot

if TYPE_CHECKING:
    from mqt.core.qdmi import Device
    from qiskit.transpiler import Target

_ALIASES = {"prx": "r", "xx": "rxx", "zz": "rzz", "cnot": "cx", "i": "id"}

# QDMI IDs are opaque. Apply conventions only to the corresponding packaged devices.
_IQM_DEVICES = {
    "iqm.default",
    "iqm.garnet",
    "iqm.garnet.mock",
    "iqm.emerald",
    "iqm.emerald.mock",
    "iqm.sirius",
    "iqm.sirius.mock",
}
_PASQAL_DEVICES = {
    "pasqal.default",
    "pasqal.emu-free",
    "pasqal.emu-fresnel",
    "pasqal.emu-mps",
    "pasqal.emu-sv",
    "pasqal.emu-tn",
    "pasqal.fresnel",
    "pasqal.fresnel-can1",
    "pasqal.fresnel-sa1",
}
_FORTE_DEVICES = {"amazon.braket.ionq.forte-1", "amazon.braket.ionq.forte-enterprise-1"}
_BRAKET_VIRTUAL_RZ = {"amazon.braket.default", "amazon.braket.aqt.ibex-q1", *_FORTE_DEVICES}
_REQUIRED_DOMAINS = {
    **dict.fromkeys({"ibm.default", "ibm.aachen", "ibm.berlin", *_FORTE_DEVICES}, "rzz"),
    "amazon.braket.rigetti.ankaa-3": "rx",
    "amazon.braket.rigetti.cepheus-1-108q": "rx",
}


def _applicable_everywhere(op: Device.Operation) -> bool | None:
    """Older QDMI drivers may omit the placement flag."""
    return getattr(op, "is_applicable_everywhere", lambda: None)()


def _read_operations(
    op: Device.Operation,
    raw: str,
    sites: list[Device.Site],
    *,
    device_id: str,
    all_to_all: bool | None,
    homogeneous: bool,
) -> dict[str, Operation]:
    """Share the placements across variants, but read each fixed angle's calibration."""
    name = _ALIASES.get(raw, raw)
    gate = target_instruction(name, {})
    width = op.qubits_num()
    free_params = 0 if name in FIXED_RX else len(gate.params)
    if width not in (1, 2) or width != gate.num_qubits or op.parameters_num() != free_params:
        msg = f"Unsupported QDMI operation or signature {raw!r}."
        raise ValueError(msg)

    # site_pairs() maps both an absent list and a malformed list to None.
    reported = op.sites()
    everywhere = _applicable_everywhere(op)
    if reported is not None:
        if not reported or len(reported) % width:
            msg = f"Incomplete placement for {raw!r}."
            raise ValueError(msg)
        locations = [tuple(reported[i : i + width]) for i in range(0, len(reported), width)]
        complete = len(locations) == perm(len(sites), width)
        if everywhere is not None and everywhere != complete:
            msg = f"Conflicting placement information for {raw!r}."
            raise ValueError(msg)
        global_scope = width == 1 and reported == sites
    else:
        complete = homogeneous if everywhere is None else everywhere
        if not complete:
            msg = f"Missing placement information for {raw!r}."
            raise ValueError(msg)
        locations = None
        global_scope = width == 1 or all_to_all
    if width == 2 and complete and all_to_all is False:
        msg = f"Global placement for {raw!r} requires full connectivity."
        raise ValueError(msg)

    def calibrated(params: tuple[float, ...] = ()) -> Operation:
        duration, fidelity = op.duration((), params), op.fidelity((), params)
        operation: Operation = {"source_name": raw, "duration": duration, "fidelity": fidelity}
        # An operation can apply everywhere and still have site-specific calibration.
        values = [
            (args, op.duration(args, params), op.fidelity(args, params))
            for args in locations or permutations(sites, width)
        ]
        if not global_scope or any(d != duration or f != fidelity for _, d, f in values):
            operation["placements"] = [
                Placement(sites=[s.index() for s in args], duration=d, fidelity=f) for args, d, f in values
            ]
        return operation

    domain = _parameter_domain(op, device_id, name)
    if domain == "fixed_rx":
        return {alias: calibrated((angle,)) for alias, angle in FIXED_RX.items()}
    operation = calibrated()
    if domain == "bounded_rzz":
        operation["angle_bounds"] = [(0, pi / 2)]
    return {name: operation}


def _parameter_domain(op: Device.Operation, device_id: str, name: str) -> Literal["fixed_rx", "bounded_rzz"] | None:
    """Apply MQT parameter domains even when a manifest renames a device."""
    from mqt.core.qdmi import CustomProperty  # ruff:ignore[import-outside-top-level]

    domain = getattr(op, "parameter_domain", list)()
    if domain:
        fixed_rx = len(domain) == len(FIXED_RX) and all([(angle, angle)] in domain for angle in FIXED_RX.values())
        bounded_rzz = domain == [[(0, pi / 2)]]
    else:
        # MQT Core 4.2 and older drivers expose these limits only through CUSTOM2.
        raw = op.query_custom_property(CustomProperty.CUSTOM2, bytes)
        required = _REQUIRED_DOMAINS.get(device_id) == name
        if not required and (not raw or b"mqt.operation-parameters" not in raw):
            return None
        metadata = json.loads(raw.rstrip(b"\0")) if raw else {}
        alternatives = None
        if isinstance(metadata, dict) and metadata.get("schema") == "mqt.operation-parameters.v1":
            alternatives = metadata.get("alternatives")
        fixed_rx = (
            isinstance(alternatives, list)
            and len(alternatives) == len(FIXED_RX)
            and all({"fixed": [angle]} in alternatives for angle in FIXED_RX.values())
        )
        bounded_rzz = alternatives == [{"bounds": [[0, pi / 2]]}]
    if name == "rx" and fixed_rx:
        return "fixed_rx"
    if name == "rzz" and bounded_rzz:
        return "bounded_rzz"
    msg = f"Missing or unsupported parameter domain for {op.name()!r} on {device_id!r}."
    raise ValueError(msg)


def snapshot_device(device: Device, *, provider: Literal["iqm", "braket"] | None = None) -> Snapshot:
    """Read sites, placements and calibrations directly from a gate-model device."""
    from mqt.core.qdmi import CustomProperty  # ruff:ignore[import-outside-top-level]

    if provider is None:
        if device.id in _IQM_DEVICES:
            provider = "iqm"
        elif device.id in _BRAKET_VIRTUAL_RZ:
            provider = "braket"
    elif provider not in ("iqm", "braket"):
        msg = f"Unknown QDMI provider {provider!r}. Expected 'iqm' or 'braket'."
        raise ValueError(msg)

    if device.id in _PASQAL_DEVICES:
        msg = "Pasqal QDMI accepts Pulser sequences. MQT Bench requires a gate-model device."
        raise ValueError(msg)
    sites = sorted(device.sites(), key=lambda s: s.index())
    if device.id in {"iqm.sirius", "iqm.sirius.mock"} and len(sites) > device.qubits_num():
        msg = "Sirius requires resonator MOVE gates. Use get_device('iqm_sirius_16') for the logical CZ model."
        raise ValueError(msg)
    if not sites or len(sites) != device.qubits_num() or device.zones():
        msg = "Only devices with one regular site per qubit are supported."
        raise ValueError(msg)

    # Only the legacy marker guarantees both connectivity and operation scope.
    all_to_all = getattr(device, "is_fully_connected", lambda: None)()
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
        "coupling_map": [[a.index(), b.index()] for a, b in edges]
        if edges is not None
        else ("all-to-all" if all_to_all else None),
        "operations": {},
    }
    if provider == "iqm":
        data["source"]["calibration_set_id"] = device.query_custom_property(CustomProperty.CUSTOM1, str)
    operations = data["operations"]
    for op in device.operations():
        raw = op.name()
        if raw in {"prx_12", "measure_012"}:
            msg = f"IQM operation {raw!r} uses a third energy level. MQT Bench supports only qubit operations."
            raise ValueError(msg)
        if raw in ("if_else", "barrier"):
            # IBM and Braket omit both counts for variable-width directives.
            width = op.qubits_num()
            if (
                raw in data
                or width
                or (width == 0 and op.parameters_num())
                or op.sites()
                or _applicable_everywhere(op) is False
            ):
                msg = f"Unsupported or duplicate QDMI directive {raw!r}."
                raise ValueError(msg)
            data[raw] = True
            continue
        variants = _read_operations(op, raw, sites, device_id=device.id, all_to_all=all_to_all, homogeneous=homogeneous)
        if provider == "iqm" and raw == "cz":
            # Direct IQM lists each symmetric CZ link once.
            variants["cz"]["symmetric"] = True
        if operations.keys() & variants.keys():
            msg = f"Duplicate QDMI operation {raw!r}."
            raise ValueError(msg)
        operations.update(variants)
    if not operations:
        msg = "Device has no supported operations."
        raise ValueError(msg)
    # Infer a renamed Forte only from its full signature, including the ZZ limits.
    if (
        provider is None
        and all_to_all
        and operations.keys() == {"gpi", "gpi2", "rzz", "measure"}
        and operations["rzz"].get("source_name") == "zz"
        and "angle_bounds" in operations["rzz"]
    ):
        provider = "braket"
    if provider == "braket":
        forte = {"gpi", "gpi2", "rzz"} <= operations.keys()
        if forte and "angle_bounds" not in operations["rzz"]:
            msg = f"Missing Forte ZZ parameter domain on {device.id!r}."
            raise ValueError(msg)
        if forte or {"r", "rxx", "rz"} <= operations.keys():
            data["virtual_rz"] = True
    return data


def get_target_for_qdmi(device: Device, *, provider: Literal["iqm", "braket"] | None = None) -> Target:
    """Build a fresh Qiskit target from an open QDMI device without submitting jobs.

    The device must report one site per qubit and placements for each one-
    and two-qubit operation. The caller owns the session and its credentials.

    Args:
        device: An open gate-model device.
        provider: Set this to `"iqm"` or `"braket"` when a custom manifest
            replaces a packaged device ID for IQM or Amazon Braket.
    """
    return target_from_snapshot(snapshot_device(device, provider=provider))
