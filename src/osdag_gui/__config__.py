from importlib.metadata import PackageNotFoundError, version

try:
    # Stamped into the installed package at build time from the release tag
    # (OSDAG_VERSION -> SETUPTOOLS_SCM_PRETEND_VERSION in conda-recipe/meta.yaml).
    VERSION = version("osdag")
except PackageNotFoundError:
    # Running from a source checkout that has not been installed
    VERSION = "0.0.0.dev0"
INSTALLATION_TYPE = "conda"
CAD_BACKEND = "pyside6"
