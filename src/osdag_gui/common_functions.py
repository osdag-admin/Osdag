import os
import sys
import subprocess
from importlib import resources

def design_examples(self):
    try:
        # Open the examples straight from the installed package: nothing is copied,
        # so it works on a read-only install and always matches the installed version.
        index_file = str(resources.files(
            "osdag_core.data.ResourceFiles.design_example._build.html"
        ).joinpath("index.html"))

        if sys.platform.startswith("win"):
            os.startfile(index_file)
        elif sys.platform == "darwin":
            subprocess.call(["open", index_file])
        else:
            subprocess.call(["xdg-open", index_file])

    except Exception as e:
        print("Error opening design examples:", e)
