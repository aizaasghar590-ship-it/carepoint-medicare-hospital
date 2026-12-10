from pathlib import Path
import sys

# Load the existing FastAPI application without moving or changing the user's project files.
PROJECT_ROOT = Path(__file__).resolve().parent
BACKEND_DIR = PROJECT_ROOT / "hospital-management-system" / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402
