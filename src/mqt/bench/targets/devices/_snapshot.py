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
from typing import TYPE_CHECKING, Literal, NotRequired, TypedDict, cast

from qiskit.circuit import BreakLoopOp, ContinueLoopOp, IfElseOp, Parameter, Store
from qiskit.transpiler import CouplingMap, InstructionProperties, Target

from ..gatesets import add_fractional_gates, get_gateset
from ..gatesets._gates import target_instruction

if TYPE_CHECKING:
    from collections.abc import Iterable


class Operation(TypedDict):
    """Gate calibration and parameter names in the offline model."""

    duration: float | None
    error: NotRequired[float | None]
    angle_bounds: NotRequired[list[tuple[float, float]]]
    parameter_names: NotRequired[list[str]]


class Snapshot(TypedDict):
    """Hardware facts for an offline device model."""

    schema_version: int
    name: str
    source: dict[str, str | None]
    num_qubits: int
    duration_unit: str | None
    coupling_map: list[list[int]] | Literal["all-to-all"] | None
    operations: dict[str, Operation]
    if_else: NotRequired[bool]
    virtual_rz: NotRequired[bool]


def _seconds(value: float | None, tick: float | None) -> float | None:
    if value is None:
        return None
    if tick is None or tick <= 0 or value < 0 or not isfinite(value * tick):
        msg = "Device timing requires nonnegative values and a supported duration unit and scale."
        raise ValueError(msg)
    return value * tick


def _properties(calibration: Operation, tick: float | None) -> InstructionProperties:
    error = calibration.get("error")
    if error is not None and not 0 <= error <= 1:
        msg = "Operation error must be in [0, 1]."
        raise ValueError(msg)
    return InstructionProperties(duration=_seconds(calibration["duration"], tick), error=error)


def _valid_sites(sites: tuple[int, ...], width: int, num_qubits: int) -> bool:
    """Check a single site or a pair of distinct sites."""
    if len(sites) != width:
        return False
    for q in sites:
        if type(q) is not int or not 0 <= q < num_qubits:
            return False
    return width == 1 or sites[0] != sites[1]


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
    return ((a, b) for a, b in edges)


def _instruction_properties(
    data: Snapshot, op: Operation, width: int, tick: float | None
) -> dict[tuple[int, ...], InstructionProperties]:
    defaults = _properties(op, tick)
    return {
        sites: InstructionProperties(duration=defaults.duration, error=defaults.error)
        for sites in _uniform_sites(data, width)
    }


def _check_version(version: int) -> None:
    if version != 1:
        msg = f"Unsupported device snapshot version {version}."
        raise ValueError(msg)


def target_from_snapshot(data: Snapshot) -> Target:
    """Create a fresh Qiskit target with times in seconds."""
    _check_version(data["schema_version"])
    edges = data["coupling_map"]
    if isinstance(edges, list):
        seen = set()
        for edge in edges:
            pair = tuple(edge)
            if not _valid_sites(pair, 2, data["num_qubits"]) or pair in seen:
                msg = f"Invalid or duplicate coupling {pair}."
                raise ValueError(msg)
            seen.add(pair)
    tick = 1.0 if data["duration_unit"] == "s" else None
    target = Target(description=data["name"], num_qubits=data["num_qubits"])
    operations = data["operations"]
    parameters: dict[str, Parameter] = {}
    for name, op in operations.items():
        instruction = target_instruction(name, parameters, op.get("parameter_names"))
        properties = _instruction_properties(data, op, instruction.num_qubits, tick)
        if name == "rz" and data.get("virtual_rz"):
            for value in properties.values():
                if value.duration is None and value.error is None:
                    value.duration = value.error = 0
        target.add_instruction(instruction, properties, name=name, angle_bounds=op.get("angle_bounds"))
    if data.get("if_else"):
        target.add_instruction(IfElseOp, name="if_else")
        # MQT Core stores earlier measurement results for use in later conditions.
        target.add_instruction(Store, name="store")
    return target


@cache
def catalog() -> dict[str, dict]:
    """Read the built-in model definitions once, keyed by device name."""
    path = files("mqt.bench.targets.devices").joinpath("catalog.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    _check_version(data["schema_version"])
    # Placement order determines seeded routing and synthetic calibrations.
    # Keep grid order or list reverse links last unless the model uses site order.
    for model in data["devices"].values():
        if "grid" in model:
            model["coupling_map"] = [list(edge) for edge in CouplingMap.from_grid(*model["grid"]).get_edges()]
        elif "links" in model:
            links = model["links"]
            model["coupling_map"] = links + [link[::-1] for link in links]
        if model.get("sort_couplings"):
            model["coupling_map"].sort()
    return data["devices"]


def _generic_target(model: dict) -> Target:
    """Reproduce Qiskit synthetic calibrations with a fixed seed and ordered edges."""
    from qiskit.providers.fake_provider import GenericBackendV2  # ruff:ignore[import-outside-top-level]

    backend = model["generic_backend"]
    target = GenericBackendV2(
        num_qubits=model["num_qubits"],
        coupling_map=model["coupling_map"],
        basis_gates=get_gateset(backend["gateset"]),
        noise_info=True,
        seed=backend["seed"],
        control_flow=True,
    ).target
    # GenericBackendV2 can register loop jumps as 'break' and 'continue'.
    for name, operation in (("break_loop", BreakLoopOp), ("continue_loop", ContinueLoopOp), ("store", Store)):
        if name not in target.operation_names:
            target.add_instruction(operation, name=name)
    return target


def load_snapshot(name: str) -> Target:
    """Build a fresh target from its catalog entry."""
    model = catalog()[name]
    if "fractional_base" in model:
        target = load_snapshot(model["fractional_base"])
        add_fractional_gates(target)
    elif "generic_backend" in model:
        target = _generic_target(model)
    else:
        snapshot = cast("Snapshot", {**model, "schema_version": 1, "name": name})
        return target_from_snapshot(snapshot)
    target.description = name
    return target
