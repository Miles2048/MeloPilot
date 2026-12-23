"""Include runtime license material in the portable directory, outside _internal."""
from importlib.metadata import distributions
from pathlib import Path
import shutil
import sysconfig

target = Path("dist/MeloPilot/Licenses")
target.mkdir(exist_ok=True)
shutil.copy("LICENSE", target / "apple-music-mcp-MIT.txt")
shutil.copy(Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", target / "Python.txt")
for dist in distributions():
    name = dist.metadata["Name"]
    for f in dist.files or []:
        if any(key in f.name.lower() for key in ("license", "copying", "notice")) and ".dist-info" in str(f):
            folder = target / name
            folder.mkdir(exist_ok=True)
            shutil.copy(dist.locate_file(f), folder / f.name)
