"""Print "IMPORT project module" for a project's main pure-Python package, read from metadata without importing it."""
import sys
from importlib import metadata

project = sys.argv[1]
sizes = {}
for file in metadata.files(project) or []:
    top = file.parts[0]
    if file.suffix == ".py" and not top.startswith(("_", "..", "test")) and ".dist-info" not in top:
        name = top.removesuffix(".py")
        if name.isidentifier():
            sizes[name] = sizes.get(name, 0) + (file.size or 0)
wanted = project.replace("-", "_").lower()
best = next((name for name in sizes if name.lower() == wanted), None) or max(sizes, key=sizes.get, default=None)
print(f"IMPORT {project} {best}" if best else f"SKIP no pure-Python module: {project}")
