# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Build Qiskit targets from MQT Bench device snapshots."""

from __future__ import annotations

import json
from functools import cache
from importlib.resources import files
from itertools import permutations
from math import isfinite
from typing import TYPE_CHECKING, Literal, NotRequired, TypedDict

from qiskit.circuit import Barrier, IfElseOp, Parameter
from qiskit.circuit.library.standard_gates import get_standard_gate_name_mapping
from qiskit.transpiler import InstructionProperties, QubitProperties, Target

from ..gatesets import custom_gate_factories

if TYPE_CHECKING:
    from collections.abc import Iterable

    from qiskit.circuit import Instruction


class Site(TypedDict):
    """One physical site, with coherence times in device units."""

    index: int
    name: str | None
    t1: int | None
    t2: int | None


class Calibration(TypedDict):
    """Keep the original error or fidelity to avoid rounding recorded values."""

    duration: float | None
    error: NotRequired[float | None]
    fidelity: NotRequired[float | None]


class Placement(Calibration):
    """An ordered tuple of sites with its own calibration."""

    sites: list[int]


class Operation(Calibration):
    """Device-wide gate calibration and any placement-specific values."""

    placements: NotRequired[list[Placement]]
    angle_bounds: NotRequired[list[tuple[float, float]]]
    source_name: NotRequired[str]
    symmetric: NotRequired[bool]


class Snapshot(TypedDict):
    """Hardware facts for an offline device model."""

    schema_version: int
    name: str
    source: dict[str, str | None]
    num_qubits: int
    sites: list[Site] | None
    duration_unit: str | None
    duration_scale_factor: float | None
    coupling_map: list[list[int]] | Literal["all-to-all"] | None
    operations: dict[str, Operation]
    if_else: NotRequired[bool]
    barrier: NotRequired[bool]
    virtual_rz: NotRequired[bool]


_SECONDS = {"s": 1.0, "ms": 1e-3, "us": 1e-6, "ns": 1e-9, "ps": 1e-12, "fs": 1e-15}


@cache
def _instructions() -> dict[str, Instruction]:
    return {
        **get_standard_gate_name_mapping(),
        **{name: factory() for name, factory in custom_gate_factories().items()},
    }


def device_instruction(name: str) -> Instruction:
    """Return a fresh instruction for a supported gate-model operation."""
    instruction = _instructions().get(name)
    if instruction is None or instruction.num_qubits not in (1, 2):
        msg = f"Unsupported device operation {name!r}."
        raise ValueError(msg)
    return instruction.copy()


def _seconds(value: float | None, tick: float | None) -> float | None:
    if value is None:
        return None
    if tick is None or tick <= 0 or value < 0 or not isfinite(value * tick):
        msg = "Device timing requires nonnegative values and a supported duration unit and scale."
        raise ValueError(msg)
    return value * tick


def _properties(calibration: Calibration, tick: float | None) -> InstructionProperties:
    fidelity = calibration.get("fidelity")
    error = calibration.get("error") if fidelity is None else 1 - fidelity
    if error is not None and not 0 <= error <= 1:
        msg = "Operation error and fidelity must be in [0, 1]."
        raise ValueError(msg)
    return InstructionProperties(duration=_seconds(calibration["duration"], tick), error=error)


def _valid_sites(sites: tuple[int, ...], width: int, num_qubits: int) -> bool:
    return (
        len(sites) == width and all(type(q) is int and 0 <= q < num_qubits for q in sites) and len(set(sites)) == width
    )


def _uniform_sites(data: Snapshot, width: int) -> Iterable[tuple[int, ...]]:
    qubits = range(data["num_qubits"])
    if width == 1:
        return ((q,) for q in qubits)
    edges = data["coupling_map"]
    if edges == "all-to-all":
        return permutations(qubits, 2)
    if not edges:
        msg = "A two-qubit operation needs explicit connections or all-to-all connectivity."
        raise ValueError(msg)
    # Seeded routing samples CZ placements in target order. IQM lists the
    # reverse links last, while Cepheus enumerates ordered pairs by site.
    pairs = [(a, b) for a, b in edges] + [(b, a) for a, b in edges]
    return sorted(pairs) if data["name"] == "rigetti_cepheus_108" else pairs


def _instruction_properties(
    data: Snapshot, op: Operation, width: int, tick: float | None
) -> dict[tuple[int, ...], InstructionProperties]:
    defaults = _properties(op, tick)
    if "placements" not in op:
        duration, error = defaults.duration, defaults.error
        return {sites: InstructionProperties(duration=duration, error=error) for sites in _uniform_sites(data, width)}

    result = {}
    for placement in op["placements"]:
        sites = tuple(placement["sites"])
        if not _valid_sites(sites, width, data["num_qubits"]) or sites in result:
            msg = f"Invalid or duplicate operation placement {sites}."
            raise ValueError(msg)
        properties = _properties(placement, tick)
        if properties.duration is None:
            properties.duration = defaults.duration
        if properties.error is None:
            properties.error = defaults.error
        result[sites] = properties
    if op.get("symmetric"):
        for sites, properties in list(result.items()):
            if sites[::-1] not in result:
                result[sites[::-1]] = InstructionProperties(duration=properties.duration, error=properties.error)
    if not result:
        msg = "An operation must have at least one valid placement."
        raise ValueError(msg)
    return result


def target_from_snapshot(data: Snapshot, *, shared_angles: bool = False) -> Target:
    """Create a fresh Qiskit target with times in seconds."""
    if data["schema_version"] != 1:
        msg = f"Unsupported device snapshot version {data['schema_version']}."
        raise ValueError(msg)
    edges = data["coupling_map"]
    if isinstance(edges, list):
        seen = set()
        for edge in edges:
            pair = tuple(edge)
            if not _valid_sites(pair, 2, data["num_qubits"]) or pair in seen:
                msg = f"Invalid or duplicate coupling {pair}."
                raise ValueError(msg)
            seen.add(pair)
    scale = data["duration_scale_factor"]
    if scale is None:
        scale = 1.0
    unit = data["duration_unit"]
    tick = _SECONDS[unit] * scale if unit in _SECONDS else None
    sites = data["sites"]
    qubit_properties = None
    if sites is not None:
        if [site["index"] for site in sites] != list(range(data["num_qubits"])):
            msg = "Device sites must match the qubit indices from zero to num_qubits - 1."
            raise ValueError(msg)
        qubit_properties = [
            QubitProperties(t1=_seconds(site["t1"], tick), t2=_seconds(site["t2"], tick)) for site in sites
        ]
    target = Target(description=data["name"], num_qubits=data["num_qubits"], qubit_properties=qubit_properties)
    operations = data["operations"]
    if data.get("virtual_rz") and "rz" not in operations:
        operations = {**operations, "rz": Operation(duration=None, error=None)}
    # The bundled models share one rotation angle per target. R also has a phase.
    theta = Parameter("theta") if shared_angles else None
    for name, op in operations.items():
        instruction = device_instruction(name)
        if theta is not None and name in {"r", "rz", "rxx", "rzz", "gpi", "gpi2"}:
            instruction.params = [theta, Parameter("phi")] if name == "r" else [theta]
        properties = _instruction_properties(data, op, instruction.num_qubits, tick)
        if name == "rz" and data.get("virtual_rz"):
            for value in properties.values():
                if value.duration is None and value.error is None:
                    value.duration = value.error = 0
        target.add_instruction(instruction, properties, name=name, angle_bounds=op.get("angle_bounds"))
    if data.get("if_else"):
        target.add_instruction(IfElseOp, name="if_else")
    if data.get("barrier"):
        target.add_instruction(Barrier, name="barrier")
    return target


@cache
def _read_snapshot(name: str) -> Snapshot:
    path = files("mqt.bench.targets.devices").joinpath("snapshots", f"{name}.json")
    data: Snapshot = json.loads(path.read_text(encoding="utf-8"))
    if data["name"] != name:
        msg = f"Expected a snapshot for {name!r}."
        raise ValueError(msg)
    return data


def load_snapshot(name: str) -> Target:
    """Load a bundled model without opening a device session."""
    return target_from_snapshot(_read_snapshot(name), shared_angles=True)
