"""Create ignored local configuration; never overwrite existing credentials."""
from pathlib import Path
from urllib.parse import quote

root = Path.cwd()
path = root / ".env"
if path.exists():
    raise SystemExit(".env already exists; keeping existing configuration")
path.write_text(f"DATABASE_URL=postgresql+psycopg:///astropaperhub?host={quote(str(root / '.local/socket'))}&port=55432\n")
path.chmod(0o600)
