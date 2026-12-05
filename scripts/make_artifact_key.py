"""Create the artifact encryption key once (G5): uv run python scripts/make_artifact_key.py
Writes `artifact_key` (64 hex characters, mode 0600) in NS_SECRETS (default var/secrets). It refuses to replace one."""
import sys

from nullshift.artifacts import load_key

if __name__ == "__main__":
    load_key(create=True)
    print("artifact key ready")
    sys.exit(0)
