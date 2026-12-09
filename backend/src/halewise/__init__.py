# SPDX-License-Identifier: AGPL-3.0-only

"""Halewise - self-hosted training, nutrition and body weight tracker with an AI personal trainer."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("halewise")
except PackageNotFoundError:  # pragma: no cover - source tree without installation
    __version__ = "0.0.0"
