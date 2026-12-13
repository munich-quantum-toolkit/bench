# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Offline Rigetti device models."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ._registry import register_device
from ._snapshot import load_snapshot

if TYPE_CHECKING:
    from qiskit.transpiler import Target


@register_device("rigetti_cepheus_108")
def get_rigetti_cepheus_108() -> Target:
    """Get the full 108-qubit Cepheus architecture with a 12-by-9 grid."""
    return load_snapshot("rigetti_cepheus_108")
