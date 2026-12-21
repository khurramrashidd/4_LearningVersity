"""Start the PadhaiDost MCP server.

    python mcp_server.py                 # stdio (Claude Desktop, Claude Code, VS Code, Cursor)
    python mcp_server.py --http          # Streamable HTTP on http://127.0.0.1:8000/mcp
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from padhaidost.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    main()
