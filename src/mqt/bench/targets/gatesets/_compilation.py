# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Prepare native targets and compile gate aliases and fractional rotations."""

from __future__ import annotations

from copy import deepcopy
from math import atan, ceil, pi, remainder, tan
from typing import TYPE_CHECKING

from qiskit import QuantumCircuit
from qiskit.circuit import EquivalenceLibrary, Gate, Parameter
from qiskit.circuit.equivalence_library import StandardEquivalenceLibrary
from qiskit.circuit.library import RXGate, RZZGate, SXdgGate, SXGate, XGate
from qiskit.transpiler import InstructionProperties, PassManager, Target
from qiskit.transpiler.passes import BasisTranslator, WrapAngles

from ._gates import FIXED_RX, GPI2Gate, GPIGate, fixed_rx_angle, gate_alias, matches_gpi

if TYPE_CHECKING:
    from qiskit.dagcircuit import DAGCircuit
    from qiskit.passmanager import Task

    _Properties = dict[tuple[int, ...] | None, InstructionProperties | None]


RZZ_INTERVAL = (0.0, pi / 2)


def _copy_properties(placements: _Properties) -> _Properties:
    """Reuse immutable site tuples and copy only mutable calibration data."""
    return {
        sites: InstructionProperties(p.duration, p.error) if type(p) is InstructionProperties else deepcopy(p)
        for sites, p in placements.items()
    }


def _angle_bounds(target: Target) -> dict[str, list[tuple[float, float] | None]]:
    """Read the bounds when copying operations into a fresh Qiskit target."""
    if not target.has_angle_bounds():
        return {}
    # Qiskit exposes bounds only through its serialized target state.
    state = target.__getstate__()["base"]
    if "angle_bounds" in state:
        return state["angle_bounds"]
    return {
        name: entry["angle_bounds"] for name, entry in state["gate_map"].items() if target.gate_has_angle_bounds(name)
    }


def _gate_equivalence(target: Target, name: str) -> tuple[Gate, Gate, float] | None:
    """Return a standard gate, its native replacement and the phase correction."""
    operation = target.operation_from_name(name)
    if name in {"gpi", "gpi2"}:
        gate_type = GPIGate if name == "gpi" else GPI2Gate
        if type(operation) is not gate_type and not matches_gpi(operation, name):
            return None
        if not target.instruction_supported(name, parameters=[0.0]):
            return None
        return (XGate(), GPIGate(0.0), 0.0) if name == "gpi" else (SXGate(), GPI2Gate(0.0), pi / 4)

    if type(operation) is not RXGate or operation.is_parameterized():
        return None
    angle = fixed_rx_angle(operation.params[0])
    if angle is None or (name in FIXED_RX and operation.params != [FIXED_RX[name]]):
        return None
    if not target.instruction_supported(name, parameters=operation.params):
        return None
    standard = XGate() if abs(angle) == pi else SXGate() if angle > 0 else SXdgGate()
    gate = operation if name == "rx" else gate_alias(name, operation)
    return standard, gate, angle / 2


def prepare_target(target: Target, *, native_num_qubits: int | None = None) -> tuple[Target, PassManager | None]:
    """Optimize standard gates, then lower to IonQ or Rigetti native names.

    Local equivalences preserve global phase without changing Qiskit's session
    library. Set native_num_qubits to ignore hardware constraints and use that width.
    """
    native = native_num_qubits is not None
    # Qiskit's preset passes can emit unsupported angles for fixed R/RX targets.
    standard_gates = {}
    for name in target.operation_names:
        alias = _gate_equivalence(target, name)
        if alias is None:
            continue
        standard_gate = alias[0]
        if standard_gate.name in target.operation_names and (
            (native and name in {"gpi", "gpi2"}) or target.operation_from_name(standard_gate.name) != standard_gate
        ):
            continue
        standard_gates[name] = alias
    if not standard_gates and not native:
        return target, None

    standard_properties = {}
    if not native:
        for alias, (standard_gate, _, _) in standard_gates.items():
            if standard_gate.name not in standard_properties:
                standard_properties[standard_gate.name] = dict(target.get(standard_gate.name, {}))
            for qargs, calibration in target[alias].items():
                standard_properties[standard_gate.name].setdefault(qargs, calibration)

    limits = _angle_bounds(target)
    if native:
        compilation_target = Target(num_qubits=native_num_qubits, description=target.description)
    else:
        compilation_target = Target(
            num_qubits=target.num_qubits,
            description=target.description,
            dt=target.dt,
            granularity=target.granularity,
            min_length=target.min_length,
            pulse_alignment=target.pulse_alignment,
            acquire_alignment=target.acquire_alignment,
            qubit_properties=target.qubit_properties,
            concurrent_measurements=target.concurrent_measurements,
        )
    library = None
    for name in target.operation_names:
        alias = standard_gates.get(name)
        standard_name = alias[0].name if alias else name
        if standard_name not in compilation_target.operation_names:
            operation = alias[0] if alias else target.operation_from_name(name)
            properties = None
            if not native and not isinstance(operation, type):
                merged = standard_properties.get(standard_name)
                if merged is None:
                    properties = _copy_properties(target[name])
                elif None not in merged:
                    properties = _copy_properties(merged)
            bounds = {"angle_bounds": limits[standard_name]} if standard_name in limits else {}
            compilation_target.add_instruction(operation, properties, name=standard_name, **bounds)
        if alias is None:
            continue
        if library is None:
            library = EquivalenceLibrary(base=StandardEquivalenceLibrary)
        standard_gate, gate, phase = alias
        rule = QuantumCircuit(1, global_phase=phase)
        rule.append(gate, [0])
        library.add_equivalence(standard_gate, rule)
    if library is None:
        return compilation_target, None
    translator = BasisTranslator(library, list(target.operation_names), target=None if native else target)
    return compilation_target, PassManager(translator)


def add_fractional_gates(target: Target) -> None:
    """Add fractional gates on Heron's existing sites and couplings."""
    theta = Parameter("theta")
    target.add_instruction(RXGate(theta), _copy_properties(target["sx"]))
    target.add_instruction(RZZGate(theta), _copy_properties(target["cz"]), angle_bounds=[RZZ_INTERVAL])


def configure_fractional_angles(manager: PassManager, target: Target) -> None:
    """Legalize numeric RZZ angles using Qiskit's local wrapping registry."""
    if (
        "rzz" not in target.operation_names
        or not isinstance(target.operation_from_name("rzz"), RZZGate)
        or not target.gate_has_angle_bounds("rzz")
        or not all(target.supported_angle_bound("rzz", [angle]) for angle in RZZ_INTERVAL)
    ):
        return

    def supports_rz_pi(site: int) -> bool:
        return target.instruction_supported("rz", (site,), parameters=[pi])

    def flips(qubits: list[int]) -> list[tuple[Gate, int]]:
        # Conjugating either endpoint reverses the sign. Prefer X over two SX gates.
        for index, site in enumerate(qubits):
            if target.instruction_supported("x", (site,)):
                return [(XGate(), index)]
        # Qiskit needs a local rotation basis to lower the inverse SX pair in a mirror.
        for index, site in enumerate(qubits):
            if target.instruction_supported("sx", (site,)) and supports_rz_pi(site):
                return [(SXGate(), index)] * 2
        return []

    def fold(angles: list[float], qubits: list[int]) -> DAGCircuit:
        # Reduce modulo 4*pi without losing precision for large angles.
        angle = 4 * atan(tan(angles[0] / 4))
        folded = remainder(angle, pi)
        turns = round((angle - folded) / pi)
        corrections = flips(qubits) if folded < 0 else []
        if (folded < 0 and not corrections) or (turns % 2 and not all(supports_rz_pi(site) for site in qubits)):
            # Without local corrections, split the positive angle into native rotations.
            # Adding 2*pi to an RZZ angle changes its global phase by pi.
            circuit = QuantumCircuit(2, global_phase=pi if angle < 0 else 0)
            angle %= 2 * pi
            parts = ceil(angle / RZZ_INTERVAL[1])
            for _ in range(parts):
                circuit.rzz(angle / parts, 0, 1)
            return circuit.to_dag()

        circuit = QuantumCircuit(2, global_phase=turns * pi / 2)
        for gate, index in corrections:
            circuit.append(gate, [index])
        if folded:
            circuit.rzz(abs(folded), 0, 1)
        for gate, index in corrections:
            circuit.append(gate, [index])
        if turns % 2:
            circuit.rz(pi, 0)
            circuit.rz(pi, 1)
        return circuit.to_dag()

    def configure(task: Task) -> None:
        if isinstance(task, WrapAngles):
            task.registry = deepcopy(task.registry)
            task.registry.add_wrapper("rzz", fold)
        for child in getattr(task, "tasks", ()):
            configure(child)

    configure(manager.to_flow_controller())
