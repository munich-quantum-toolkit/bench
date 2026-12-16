# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Built-in and user-defined device targets."""

# ruff: file-ignore[non-empty-init-module]

from __future__ import annotations

from collections.abc import Callable

from qiskit.transpiler import Target

from ._snapshot import catalog, load_snapshot

__all__ = ["get_available_device_names", "get_device", "register_device"]

_DeviceFactory = Callable[[], Target]
_CUSTOM_DEVICES: dict[str, _DeviceFactory] = {}


def register_device(device_name: str) -> Callable[[_DeviceFactory], _DeviceFactory]:
    """Register a custom device factory under a unique name.

    The factory must return a fresh target on every lookup.

    Raises:
        ValueError: If a built-in or custom factory already uses the name.
    """

    def register(factory: _DeviceFactory) -> _DeviceFactory:
        if device_name in catalog() or device_name in _CUSTOM_DEVICES:
            msg = f"Device name '{device_name}' already registered"
            raise ValueError(msg)
        _CUSTOM_DEVICES[device_name] = factory
        return factory

    return register


def get_available_device_names() -> list[str]:
    """Return all built-in and custom device names."""
    return sorted([*catalog(), *_CUSTOM_DEVICES])


def get_device(device_name: str) -> Target:
    """Return a fresh device target from the catalog or a custom factory."""
    if device_name in _CUSTOM_DEVICES:
        return _CUSTOM_DEVICES[device_name]()
    if device_name not in catalog():
        families = {name.partition("_")[0] for name in catalog()}
        if device_name.partition("_")[0] not in families:
            msg = f"'{device_name}' is not a supported device. Known families: {sorted(families)}"
            raise ValueError(msg)
        raise KeyError(device_name)
    return load_snapshot(device_name)
