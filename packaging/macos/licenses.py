"""Include runtime license material in the portable directory, outside _internal."""
from importlib.metadata import distributions
from pathlib import Path
import shutil
import sysconfig

target = Path("dist/MeloPilot/Licenses")
target.mkdir(exist_ok=True)
shutil.copy("LICENSE", target / "apple-music-mcp-MIT.txt")
stdlib = Path(sysconfig.get_path("stdlib"))
license_file = next(p for p in (stdlib / "LICENSE.txt", stdlib.parent / "LICENSE.txt") if p.exists())
shutil.copy(license_file, target / "Python.txt")
for dist in distributions():
    name = dist.metadata["Name"]
    for f in dist.files or []:
        if any(key in f.name.lower() for key in ("license", "copying", "notice")) and ".dist-info" in str(f):
            folder = target / name
            folder.mkdir(exist_ok=True)
            shutil.copy(dist.locate_file(f), folder / f.name)
