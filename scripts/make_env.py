"""Create .env with random secrets. Run once."""
import secrets
from pathlib import Path

path = Path(".env")
if path.exists():
    raise SystemExit(".env already exists; not overwriting it")
keys = ("POSTGRES_PASSWORD", "JWT_SECRET", "ADMIN_PASSWORD", "ANALYST_PASSWORD")
path.write_text("".join(f"{k}={secrets.token_hex(24)}\n" for k in keys) + "GEMINI_API_KEY=\n")
print("Created .env. Sign in as 'admin' with ADMIN_PASSWORD from that file.")
