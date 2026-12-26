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
from copy import copy
from functools import cache
from importlib.resources import files
from itertools import permutations
from math import isfinite
from typing import TYPE_CHECKING, Literal, NotRequired, TypedDict, cast

from qiskit.circuit import Barrier, BreakLoopOp, ContinueLoopOp, IfElseOp, Parameter, Store
from qiskit.transpiler import CouplingMap, InstructionProperties, QubitProperties, Target

from ..gatesets import add_fractional_gates, get_gateset
from ..gatesets._gates import target_instruction

if TYPE_CHECKING:
    from collections.abc import Iterable
    from typing import TypeVar

    _Property = TypeVar("_Property", bound=InstructionProperties | None)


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
    parameter_names: NotRequired[list[str]]
    source_name: NotRequired[str]
    symmetric: NotRequired[bool]


class Snapshot(TypedDict):
    """Hardware facts for an offline device model."""

    schema_version: int
    name: str
    source: dict[str, str | None]
    num_qubits: int
    sites: NotRequired[list[Site] | None]
    duration_unit: str | None
    duration_scale_factor: NotRequired[float | None]
    coupling_map: list[list[int]] | Literal["all-to-all"] | None
    operations: dict[str, Operation]
    allow_missing_rz: NotRequired[bool]
    if_else: NotRequired[bool]
    barrier: NotRequired[bool]


def _tick(data: Snapshot) -> float | None:
    unit = data["duration_unit"]
    if unit is None:
        return None
    scale = data.get("duration_scale_factor")
    # Catalog entries already use seconds. Load the compiler only for conversions.
    if unit == "s" and scale is None:
        return 1.0

    from mqt.core.mlir import CompilerTarget  # ruff:ignore[import-outside-top-level]

    return CompilerTarget.DurationUnit(unit, 1.0 if scale is None else scale).seconds


def _seconds(value: float | None, tick: float | None) -> float | None:
    if value is None:
        return None
    if tick is None or value < 0 or not isfinite(value * tick):
        msg = "Device timing requires nonnegative values and a supported duration unit and scale."
        raise ValueError(msg)
    return value * tick


def _properties(
    calibration: Calibration, tick: float | None, defaults: InstructionProperties | None = None
) -> InstructionProperties:
    """Convert each source to seconds before filling gaps from the next source."""
    duration = _seconds(calibration["duration"], tick)
    fidelity = calibration.get("fidelity")
    probability = calibration.get("error") if fidelity is None else fidelity
    if probability is not None and not 0 <= probability <= 1:
        msg = "Operation error and fidelity must be in [0, 1]."
        raise ValueError(msg)
    error = probability if fidelity is None else 1 - fidelity
    if defaults is not None:
        if duration is None:
            duration = defaults.duration
        if error is None:
            error = defaults.error
    return InstructionProperties(duration, error)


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


def add_reverse_cz(properties: dict[tuple[int, ...], _Property]) -> None:
    """Mirror IQM CZ links without sharing calibration or replacing a reported direction."""
    properties.update({
        pair[::-1]: InstructionProperties(value.duration, value.error)
        if type(value) is InstructionProperties
        else copy(value)
        for pair, value in properties.items()
        if pair[::-1] not in properties
    })


def _instruction_properties(
    data: Snapshot, op: Operation, width: int, tick: float | None, estimate: InstructionProperties | None
) -> dict[tuple[int, ...], InstructionProperties]:
    defaults = _properties(op, tick, estimate)
    if "placements" not in op:
        duration, error = defaults.duration, defaults.error
        return {sites: InstructionProperties(duration, error) for sites in _uniform_sites(data, width)}

    result = {}
    for placement in op["placements"]:
        sites = tuple(placement["sites"])
        if not _valid_sites(sites, width, data["num_qubits"]) or sites in result:
            msg = f"Invalid or duplicate operation placement {sites}."
            raise ValueError(msg)
        result[sites] = _properties(placement, tick, defaults)
    if not result:
        msg = "An operation must have at least one valid placement."
        raise ValueError(msg)
    return result


def _check_version(version: int) -> None:
    if version != 1:
        msg = f"Unsupported device snapshot version {version}."
        raise ValueError(msg)


def target_from_snapshot(data: Snapshot, *, model: Snapshot | None = None) -> Target:
    """Create a fresh Qiskit target with times in seconds."""
    _check_version(data["schema_version"])
    edges = data["coupling_map"]
    couplings = None
    if isinstance(edges, list):
        couplings = set()
        for edge in edges:
            pair = tuple(edge)
            if not _valid_sites(pair, 2, data["num_qubits"]) or pair in couplings:
                msg = f"Invalid or duplicate coupling {pair}."
                raise ValueError(msg)
            couplings.add(pair)
    tick = _tick(data)
    sites = data.get("sites")
    qubit_properties = None
    if sites is not None:
        if [site["index"] for site in sites] != list(range(data["num_qubits"])):
            msg = "Device sites must match the qubit indices from zero to num_qubits - 1."
            raise ValueError(msg)
        if any(time is not None and time <= 0 for site in sites for time in (site["t1"], site["t2"])):
            msg = "Device coherence times must be positive when present."
            raise ValueError(msg)
        qubit_properties = [
            QubitProperties(t1=_seconds(site["t1"], tick), t2=_seconds(site["t2"], tick)) for site in sites
        ]
    target = Target(description=data["name"], num_qubits=data["num_qubits"], qubit_properties=qubit_properties)
    operations = data["operations"]
    if model is not None and model.get("allow_missing_rz") and "rz" not in operations:
        # Use the catalog's virtual RZ calibration when the provider omits the gate.
        operations = {**operations, "rz": Operation(duration=None)}
    parameters: dict[str, Parameter] = {}
    model_tick = _tick(model) if model is not None else None
    for name, op in operations.items():
        definition = model["operations"].get(name) if model is not None else None
        instruction = target_instruction(name, parameters, (definition or op).get("parameter_names"))
        estimate = _properties(definition, model_tick) if definition is not None else None
        properties = _instruction_properties(data, op, instruction.num_qubits, tick, estimate)
        if couplings is not None and instruction.num_qubits == 2 and "placements" in op:
            for pair in properties:
                if pair not in couplings and not (op.get("symmetric") and pair[::-1] in couplings):
                    msg = f"The placement {pair} for {name!r} is absent from the coupling map."
                    raise ValueError(msg)
        if op.get("symmetric"):
            add_reverse_cz(properties)
        if model is not None and (
            definition is None or "placements" in op or data["coupling_map"] != model["coupling_map"]
        ):
            # Keep seeded routing independent of the order in each provider report.
            order = _uniform_sites(model, instruction.num_qubits) if definition is not None else ()
            ordered = {qargs: properties.pop(qargs) for qargs in order if qargs in properties}
            ordered.update(sorted(properties.items()))
            properties = ordered
        target.add_instruction(instruction, properties, name=name, angle_bounds=op.get("angle_bounds"))
    if data.get("if_else") or (model is not None and model.get("if_else")):
        target.add_instruction(IfElseOp, name="if_else")
        # MQT Core stores earlier measurement results for use in later conditions.
        target.add_instruction(Store, name="store")
    if data.get("barrier"):
        target.add_instruction(Barrier, name="barrier")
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


@cache
def provider_snapshot(name: str) -> Snapshot | None:
    """Read a provider report without substituting catalog estimates."""
    path = files("mqt.bench.targets.devices").joinpath("snapshots", f"{name}.qdmi.json")
    if not path.is_file():
        return None
    data: Snapshot = json.loads(path.read_text(encoding="utf-8"))
    if data["name"] != name:
        msg = f"Expected a snapshot for {name!r}."
        raise ValueError(msg)
    return data


def load_snapshot(name: str, *, provider: Snapshot | None = None) -> Target:
    """Build a fresh target from its catalog entry."""
    model = catalog()[name]
    if "fractional_base" in model:
        target = load_snapshot(model["fractional_base"])
        add_fractional_gates(target)
    elif "generic_backend" in model:
        target = _generic_target(model)
    else:
        snapshot = cast("Snapshot", {**model, "schema_version": 1, "name": name})
        if provider is None:
            provider = provider_snapshot(name)
        if provider is not None:
            return target_from_snapshot(provider, model=snapshot)
        return target_from_snapshot(snapshot)
    target.description = name
    return target
