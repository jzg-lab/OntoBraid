"""A fresh system owned and constructed inside each upstream rollout worker."""

from pathlib import Path
from tempfile import mkdtemp
import importlib
from agent import Pilot


class Independent(Pilot):
    def __init__(self, configuration, tag, simulation=False):
        root = Path.cwd().parent
        out = root / tag
        folder = Path(mkdtemp(prefix="pending-", dir=out))
        solver = importlib.import_module(configuration["solver"])
        super().__init__(
            configuration["memory"], solver, root, folder, simulate=simulation
        )
