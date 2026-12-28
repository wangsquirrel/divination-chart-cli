"""Command-line interface for divination chart generation."""

from importlib.metadata import PackageNotFoundError, version


def package_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "0+unknown"


__version__ = package_version("divination-chart-cli")
