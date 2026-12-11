"""Run periodically to expire local drafts and submissions even while the app is idle."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
from backend.extraction import ROOT
from backend.storage import cleanup

load_dotenv(ROOT/'.env', override=False)
cleanup()
print('Expired local drafts and submissions removed.')
