"""Score styles. Each module exposes build(sections, eng) -> {stem: PrettyMIDI}."""

import importlib


def get(name: str):
    return importlib.import_module(f"styles.{name}")
