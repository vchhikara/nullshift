"""Start the mock IGA process. Settings come from the environment. Binds 127.0.0.1 only."""
import os
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).parent))
from app import create_app

if __name__ == "__main__":
    app = create_app(
        db_path=os.environ["MOCK_IGA_DB"], push=os.environ["MOCK_IGA_PUSH_TOKEN"],
        readback=os.environ["MOCK_IGA_READBACK_TOKEN"], oracle=os.environ["MOCK_IGA_ORACLE_TOKEN"],
        control=os.environ["MOCK_IGA_CONTROL_TOKEN"], key=bytes.fromhex(os.environ["MOCK_IGA_MAC_KEY"]))
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["MOCK_IGA_PORT"]), log_level="warning")
