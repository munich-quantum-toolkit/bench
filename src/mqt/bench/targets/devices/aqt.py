# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Offline AQT device models."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ._registry import register_device
from ._snapshot import load_snapshot

if TYPE_CHECKING:
    from qiskit.transpiler import Target


@register_device("aqt_ibex_12")
def get_aqt_ibex_12() -> Target:
    """Get the 12-qubit IBEX Q1 architecture with all-to-all RXX interactions."""
    return load_snapshot("aqt_ibex_12")
