"""Stable launcher used by thin Codex/DSH MCP configs. No host-specific imports."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent; PLATFORM=HERE.parents[1]
for p in (HERE/"src",PLATFORM/"core"/"src",PLATFORM/"runtime"/"dsh_mvp"/"src"):
    if str(p) not in sys.path: sys.path.insert(0,str(p))
from ai3d_studio_mcp.server import main
if __name__=="__main__": main()
