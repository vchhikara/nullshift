"""Start the mock HR process. Settings come from the environment. Binds 127.0.0.1 only."""
import os
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).parent))
from app import create_app  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(
        create_app(os.environ["MOCK_HR_TOKEN"], os.environ["MOCK_HR_CONTROL_TOKEN"]),
        host="127.0.0.1", port=int(os.environ["MOCK_HR_PORT"]), log_level="warning",
    )
