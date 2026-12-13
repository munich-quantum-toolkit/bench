# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Offline IonQ device models."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ._registry import register_device
from ._snapshot import load_snapshot

if TYPE_CHECKING:
    from qiskit.transpiler import Target


@register_device("ionq_forte_36")
def get_ionq_forte_36() -> Target:
    """Get the 36-qubit Forte target with virtual Z rotations."""
    return load_snapshot("ionq_forte_36")


@register_device("ionq_forte_enterprise_36")
def get_ionq_forte_enterprise_36() -> Target:
    """Get the 36-qubit Forte Enterprise target with bounded ZZ rotations."""
    return load_snapshot("ionq_forte_enterprise_36")
