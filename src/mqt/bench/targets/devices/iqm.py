# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Offline IQM device models."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ._registry import register_device
from ._snapshot import load_snapshot

if TYPE_CHECKING:
    from qiskit.transpiler import Target


@register_device("iqm_crystal_5")
def get_iqm_crystal_5() -> Target:
    """Get the target for a 5-qubit IQM Crystal architecture."""
    return load_snapshot("iqm_crystal_5")


@register_device("iqm_crystal_20")
def get_iqm_crystal_20() -> Target:
    """Get the target for a 20-qubit IQM Crystal architecture."""
    return load_snapshot("iqm_crystal_20")


@register_device("iqm_crystal_54")
def get_iqm_crystal_54() -> Target:
    """Get the target for a 54-qubit IQM Crystal architecture."""
    return load_snapshot("iqm_crystal_54")


@register_device("iqm_sirius_16")
def get_iqm_sirius_16() -> Target:
    """Get the logical Sirius target before IQM inserts resonator MOVE gates."""
    return load_snapshot("iqm_sirius_16")
