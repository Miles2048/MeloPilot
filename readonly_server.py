"""Backward-compatible entry for existing read-only clients."""
from server import OfflineLibrary, build_server, main

__all__ = ["OfflineLibrary", "build_server", "main"]

if __name__ == "__main__":
    main(readonly=True)
