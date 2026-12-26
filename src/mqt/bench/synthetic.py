# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Synthetic routing benchmarks with a known depth and initial layout."""

from __future__ import annotations

from itertools import chain, permutations
from math import pi
from random import Random
from typing import TYPE_CHECKING, NamedTuple

from qiskit.circuit import Gate, ParameterExpression, QuantumCircuit

from .targets.devices._qdmi import as_qiskit_target
from .targets.gatesets._gates import GateAlias

if TYPE_CHECKING:
    from mqt.core.qdmi import Device
    from qiskit.circuit import Instruction
    from qiskit.transpiler import Target


class RoutingBenchmark(NamedTuple):
    """A circuit and the physical qubit for each logical wire."""

    circuit: QuantumCircuit
    initial_layout: list[int]


def _placements(target: Target) -> dict[tuple[int, ...], list[Instruction]]:
    """Collect native operations by ordered placement without changing the target."""
    placements: dict[tuple[int, ...], list[Instruction]] = {}
    for name in sorted(target.operation_names):
        gate = target.operation_from_name(name)
        if not isinstance(gate, Gate) or gate.num_qubits not in (1, 2) or name == "id":
            continue
        # Qiskit's is_parameterized() can miss free angles in controlled gates.
        if any(isinstance(param, ParameterExpression) and param.parameters for param in gate.params):
            template = QuantumCircuit(gate.num_qubits)
            template.append(gate, range(gate.num_qubits))
            template.assign_parameters([pi / 4] * template.num_parameters, inplace=True)
            gate = template.data[0].operation
            if not target.instruction_supported(operation_name=name, parameters=gate.params):
                continue
        # MQT Core generates distinct target keys for fixed angles of the same native gate.
        if gate.name != name and name not in getattr(target, "variant_keys", ()):
            gate = GateAlias(name, gate)
        locations = target[name]
        for sites in permutations(range(target.num_qubits), gate.num_qubits) if None in locations else locations:
            placements.setdefault(sites, []).append(gate)
    return placements


def generate_routing_benchmark(target: Target | Device, depth: int, *, seed: int | None = 10) -> RoutingBenchmark:
    """Hide a native schedule behind a random permutation of the wires.

    Every layer touches a common wire. Its dependency chain proves a lower
    bound of `depth` for routing that preserves the operations and wire order.
    The returned initial layout realizes that depth without swaps.

    Args:
        target: Qiskit target or open QDMI device with a known width and at least one two-qubit gate.
            Free gate parameters use pi/4 when the target allows it.
        depth: Positive number of parallel layers.
        seed: Seed for gate, placement and wire choices.

    Returns:
        A logical circuit and a list suitable for Qiskit's initial_layout.
    """
    if depth < 1:
        msg = "Depth must be positive."
        raise ValueError(msg)
    target = as_qiskit_target(target)
    if target.num_qubits is None:
        msg = "The target must specify its width."
        raise ValueError(msg)
    placements = _placements(target)
    edges = [sites for sites in placements if len(sites) == 2]
    if not edges:
        msg = "The target needs a native two-qubit gate."
        raise ValueError(msg)

    rng = Random(seed)
    layout = list(range(target.num_qubits))
    rng.shuffle(layout)
    logical = {physical: wire for wire, physical in enumerate(layout)}
    circuit = QuantumCircuit(target.num_qubits, name="routing")
    first = rng.choice(edges)
    anchor = rng.choice(first)
    candidates = list(placements)
    anchored = [sites for sites in candidates if anchor in sites]
    for layer in range(depth):
        rng.shuffle(candidates)
        used: set[int] = set()
        start = first if layer == 0 else rng.choice(anchored)
        for sites in chain((start,), candidates):
            if used.isdisjoint(sites):
                circuit.append(rng.choice(placements[sites]).copy(), [logical[q] for q in sites])
                used.update(sites)
                if len(used) == target.num_qubits:
                    break
    return RoutingBenchmark(circuit, layout)
