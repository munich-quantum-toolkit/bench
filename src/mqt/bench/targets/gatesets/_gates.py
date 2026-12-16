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


# MQT Bench adapted the IonQ gates to use radians and added native gate factories.

"""Custom gates and fixed rotations for native targets."""

from __future__ import annotations

from math import pi
from typing import TYPE_CHECKING

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit import Gate, Parameter
from qiskit.circuit.library import RXGate

if TYPE_CHECKING:
    from collections.abc import Callable

    from qiskit.circuit import ParameterExpression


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


def custom_gate_factories() -> dict[str, Callable[[], Gate]]:
    """Build fresh gate factories with a shared phase for GPI and GPI2."""
    phase = Parameter("alpha")
    return {
        "gpi": lambda: GPIGate(phase),
        "gpi2": lambda: GPI2Gate(phase),
        "rxpi": lambda: RXGate(pi),
        "rxpidg": lambda: RXGate(-pi),
        "rxpi2": lambda: RXGate(pi / 2),
        "rxpi2dg": lambda: RXGate(-pi / 2),
    }
