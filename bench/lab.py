"""Open both OntoBraid archives with the original read-only viewer and grader."""
import argparse
import os
from pathlib import Path
import signal
import sys

EXPERIMENTS = Path(__file__).resolve().parents[1] / "docs/experiments"
ARCHIVE = EXPERIMENTS / "clusterpilot"
sys.path.insert(0, str(ARCHIVE / "scripts"))
import cognition_dev
import admin
import protocol


class Archives:
    """Supply the viewer with original batch paths without merging evidence."""

    def __init__(self, *roots):
        self.roots = roots
        self.paths = {}
        for root in roots:
            if root.is_symlink() or not root.is_dir():
                raise ValueError(f"Expected an archive directory at {root}")
            for folder in root.iterdir():
                if folder.is_symlink():
                    raise ValueError(f"Unexpected link in {root}")
                if folder.is_dir():
                    if folder.name in self.paths:
                        raise ValueError(f"Duplicate batch name: {folder.name}")
                    self.paths[folder.name] = folder

    def exists(self):
        return all(root.is_dir() and not root.is_symlink() for root in self.roots)

    def iterdir(self):
        return self.paths.values()

    def __truediv__(self, tag):
        # protocol.directory validates the tag before this lookup.
        return self.paths[tag]


def check():
    library = admin.Library()
    index = library.index()
    if index["invalid"] or index["pending"]:
        raise ValueError((index["invalid"], index["pending"]))
    tags = {row["tag"] for row in index["runs"]}
    if not tags or tags != set(protocol.RUNS.paths):
        raise ValueError("Some archives are missing from the index")
    for tag in ("use-reviewed", "after-split"):
        library.request(f"/api/record/{tag}/B02/1")
    paired = library.request("/api/compare/before-ready/after-split")
    if paired["comparable"] != 408 or paired["incompatible"]:
        raise ValueError("The original 408-case host comparison is no longer reproducible")
    print(len(library.request("/api/bank")["cases"]), "cases,", len(tags), "batches,",
          sum(row["attempts"] for row in index["runs"]), "attempts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="verify both indexes without starting a server")
    mode.add_argument("--studio", action="store_true", help="read the temporary Studio URL from stdin")
    mode.add_argument("--workspace", action="store_true", help="read a private host workspace URL from stdin")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    protocol.RUNS = Archives(protocol.RUNS, EXPERIMENTS / "host-split/runs")
    if args.check:
        check()
    elif args.studio or args.workspace:
        os.umask(0o077)
        signal.signal(signal.SIGTERM, signal.default_int_handler)
        signal.signal(signal.SIGHUP, signal.default_int_handler)
        try:
            cognition_dev.launch(args.studio, not args.no_open)
        except KeyboardInterrupt:
            pass
        except ValueError as error:
            raise SystemExit(str(error))
    else:
        admin.serve(not args.no_open)
