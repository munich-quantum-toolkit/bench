# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Built-in and user-defined native gate sets."""

# ruff: file-ignore[non-empty-init-module]

from __future__ import annotations

from collections.abc import Callable
from math import pi
from typing import TYPE_CHECKING

from qiskit.circuit import BreakLoopOp, ContinueLoopOp, Parameter, get_control_flow_name_mapping
from qiskit.circuit.library.standard_gates import RXGate, get_standard_gate_name_mapping
from qiskit.transpiler import Target

if TYPE_CHECKING:
    from qiskit.circuit import Gate

__all__ = [
    "get_available_gateset_names",
    "get_gateset",
    "get_target_for_gateset",
    "register_gateset",
]

_CLIFFORD_T = (
    "id",
    "x",
    "y",
    "z",
    "h",
    "s",
    "sdg",
    "t",
    "tdg",
    "sx",
    "sxdg",
    "cx",
    "cy",
    "cz",
    "swap",
    "iswap",
    "dcx",
    "ecr",
)
_IBM = ("id", "x", "sx", "rz", "cz")
_GATESETS = {
    "aqt": ("r", "rz", "rxx", "measure"),
    "clifford+t": _CLIFFORD_T,
    "clifford+t+rotations": (*_CLIFFORD_T, "rx", "ry", "rz"),
    "ibm_heron": _IBM,
    "ibm_heron_fractional": (*_IBM, "rx", "rzz"),
    "ibm_nighthawk": _IBM,
    "ionq_forte": ("rz", "gpi", "gpi2", "rzz", "measure"),
    "iqm": ("r", "cz"),
    "quantinuum": ("rx", "ry", "rz", "rzz"),
    "rigetti": ("rxpi", "rxpidg", "rxpi2", "rxpi2dg", "rz", "cz", "measure"),
}
_GatesetFactory = Callable[[], list[str]]
_CUSTOM_GATESETS: dict[str, _GatesetFactory] = {}


def register_gateset(gateset_name: str) -> Callable[[_GatesetFactory], _GatesetFactory]:
    """Register a factory that returns a fresh basis-gate list on each lookup.

    Raises:
        ValueError: If a built-in or custom gate set already uses the name.
    """

    def register(factory: _GatesetFactory) -> _GatesetFactory:
        if gateset_name in _GATESETS or gateset_name in _CUSTOM_GATESETS:
            msg = f"Gateset name '{gateset_name}' already registered"
            raise ValueError(msg)
        _CUSTOM_GATESETS[gateset_name] = factory
        return factory

    return register


def get_available_gateset_names() -> list[str]:
    """Return all built-in and custom gate set names."""
    return sorted([*_GATESETS, *_CUSTOM_GATESETS])


def get_gateset(gateset_name: str) -> list[str]:
    """Return a fresh list of basis gates."""
    if gateset_name in _CUSTOM_GATESETS:
        return _CUSTOM_GATESETS[gateset_name]()
    if gateset_name not in _GATESETS:
        families = {name.partition("_")[0] for name in _GATESETS if "+" not in name}
        if gateset_name.partition("_")[0] not in families:
            msg = f"'{gateset_name}' is not a supported gateset. Known gate sets: {sorted(_GATESETS)}"
            raise ValueError(msg)
        raise KeyError(gateset_name)
    return list(_GATESETS[gateset_name])


def custom_gate_factories() -> dict[str, Callable[[], Gate]]:
    """Import custom gates only when needed."""
    from .ionq import GPI2Gate, GPIGate  # ruff:ignore[import-outside-top-level]

    phase = Parameter("alpha")
    return {
        "gpi": lambda: GPIGate(phase),
        "gpi2": lambda: GPI2Gate(phase),
        "rxpi": lambda: RXGate(pi),
        "rxpidg": lambda: RXGate(-pi),
        "rxpi2": lambda: RXGate(pi / 2),
        "rxpi2dg": lambda: RXGate(-pi / 2),
    }


def get_target_for_gateset(name: str, num_qubits: int) -> Target:
    """Return a native gate-set target without hardware constraints."""
    target = Target(description=name, num_qubits=num_qubits)
    standard_gates = get_standard_gate_name_mapping()
    custom_factory = custom_gate_factories()
    for gate_name in dict.fromkeys([*get_gateset(name), "reset", "delay", "measure"]):
        if name == "ibm_heron_fractional" and gate_name in {"rx", "rzz"}:
            continue
        if gate_name in standard_gates:
            instruction = standard_gates[gate_name]
        elif gate_name in custom_factory:
            instruction = custom_factory[gate_name]()
        else:
            msg = f"Gate '{gate_name}' not found in available custom gates."
            raise ValueError(msg)
        target.add_instruction(instruction, name=gate_name)

    if name == "ibm_heron_fractional":
        from .ibm import add_fractional_gates  # ruff:ignore[import-outside-top-level]

        add_fractional_gates(target)

    for name, instruction_class in get_control_flow_name_mapping().items():
        target.add_instruction(instruction_class, name=name)
    target.add_instruction(BreakLoopOp, name="break_loop")
    target.add_instruction(ContinueLoopOp, name="continue_loop")

    return target
