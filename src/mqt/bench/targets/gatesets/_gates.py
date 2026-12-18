# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

# This code is part of Qiskit.
#
# (C) Copyright IBM 2017, 2018.
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at http://www.apache.org/licenses/LICENSE-2.0.
#
# Any modifications or derivative works of this code must retain this
# copyright notice, and modified files need to carry a notice indicating
# that they have been altered from the originals.

# Copyright 2024 IonQ, Inc. (www.ionq.com)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.


# MQT Bench uses radians and the gate definitions of MQT Core.

"""Custom gates and fixed rotations for native targets."""

from __future__ import annotations

from functools import cache
from math import pi
from typing import TYPE_CHECKING

from qiskit.circuit import Gate, Parameter, QuantumCircuit
from qiskit.circuit.library import RGate, RXGate
from qiskit.circuit.library.standard_gates import get_standard_gate_name_mapping

if TYPE_CHECKING:
    from qiskit.circuit import Instruction, ParameterExpression

FIXED_RX = {"rxpi": pi, "rxpidg": -pi, "rxpi2": pi / 2, "rxpi2dg": -pi / 2}
# The R angle and the global phase of each native gate in MQT Core.
_NATIVE_R = {"gpi": (pi, pi / 2), "gpi2": (pi / 2, 0.0)}


def gate_alias(name: str, gate: Gate) -> Gate:
    """Wrap a standard gate so Qiskit preserves the target's name through QPY."""
    alias = Gate(name, gate.num_qubits, gate.params)
    alias.definition = QuantumCircuit(gate.num_qubits)
    alias.definition.append(gate, range(gate.num_qubits))
    return alias


def native_gate(name: str, phi: ParameterExpression | float) -> Gate:
    """Build GPI or GPI2 as MQT Core exports the gate in a Qiskit target."""
    theta, phase = _NATIVE_R[name]
    gate = Gate(name, 1, [phi])
    gate.definition = QuantumCircuit(1, global_phase=phase)
    gate.definition.append(RGate(theta, phi), [0])
    return gate


class _NativeGate(Gate):
    def _define(self) -> None:
        """Use the same phase convention as QDMI targets in MQT Core."""
        self.definition = native_gate(self.name, *self.params).definition


class GPIGate(_NativeGate):
    """GPI(phi) = i * R(pi, phi), with phase in radians."""

    def __init__(self, phi: ParameterExpression | float, label: str | None = None) -> None:
        """Create new GPI gate."""
        super().__init__("gpi", 1, [phi], label=label)


class GPI2Gate(_NativeGate):
    """GPI2(phi) = R(pi / 2, phi), with phase in radians."""

    def __init__(self, phi: ParameterExpression | float, label: str | None = None) -> None:
        """Create new GPI2 gate."""
        super().__init__("gpi2", 1, [phi], label=label)


@cache
def _instructions() -> dict[str, Instruction]:
    phase = Parameter("alpha")
    return {
        **get_standard_gate_name_mapping(),
        "gpi": GPIGate(phase),
        "gpi2": GPI2Gate(phase),
        **{name: RXGate(angle) for name, angle in FIXED_RX.items()},
    }


def target_instruction(
    name: str, parameters: dict[str, Parameter], parameter_names: list[str] | None = None
) -> Instruction:
    """Copy a gate and share named parameters only within this target."""
    template = _instructions().get(name)
    if template is None:
        msg = f"Gate '{name}' not found in available custom gates."
        raise ValueError(msg)
    instruction = template.copy()
    if instruction.params and name not in FIXED_RX:
        names = parameter_names or [param.name for param in instruction.params]
        instruction.params = [parameters.setdefault(key, Parameter(key)) for key in names]
    return instruction
