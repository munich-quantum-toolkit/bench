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


# MQT Bench adapted the IonQ gates to use radians and added native gate definitions.

"""Custom gates and fixed rotations for native targets."""

from __future__ import annotations

from functools import cache
from math import pi
from typing import TYPE_CHECKING

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit import Gate, Parameter
from qiskit.circuit.library import RXGate
from qiskit.circuit.library.standard_gates import get_standard_gate_name_mapping

if TYPE_CHECKING:
    from qiskit.circuit import Instruction, ParameterExpression

FIXED_RX = {"rxpi": pi, "rxpidg": -pi, "rxpi2": pi / 2, "rxpi2dg": -pi / 2}


class GPIGate(Gate):
    """GPI(phi) = i * R(pi, phi), with phase in radians."""

    def __init__(self, phi: ParameterExpression | float, label: str | None = None) -> None:
        """Create new GPI gate."""
        super().__init__("gpi", 1, [phi], label=label)

    def _define(self) -> None:
        """Define the GPI gate."""
        qc = QuantumCircuit(1, global_phase=np.pi / 2)
        qc.r(np.pi, self.params[0], 0)
        self.definition = qc


class GPI2Gate(Gate):
    """GPI2(phi) = R(pi / 2, phi), with phase in radians."""

    def __init__(self, phi: ParameterExpression | float, label: str | None = None) -> None:
        """Create new GPI2 gate."""
        super().__init__("gpi2", 1, [phi], label=label)

    def _define(self) -> None:
        """Define the GPI2 gate."""
        qc = QuantumCircuit(1)
        qc.r(np.pi / 2, self.params[0], 0)
        self.definition = qc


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
