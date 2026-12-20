from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai3d_dsh_mvp.worker_entry import run
if __name__ == "__main__":
    run("mvp.rotor_hub_spinner")
