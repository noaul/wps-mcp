"""CLI: run the gateway or generate credentials.

    wps-mcp serve                # run the HTTP server
    wps-mcp hash-password        # prompt for the gateway login password, print argon2 hash
    wps-mcp gen-key [name]       # create a static API key, print key + config entry
    wps-mcp gen-secret           # print a random signing secret
    wps-mcp set-token            # store/replace the kdocs token in the data dir (hot-reloaded)
"""

from __future__ import annotations

import getpass
import logging
import secrets
import sys


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    cmd = args[0] if args else "serve"

    if cmd == "hash-password":
        from .idp import hash_password

        pw = getpass.getpass("Gateway password: ")
        if len(pw) < 10:
            sys.exit("password must be at least 10 characters")
        if getpass.getpass("Repeat: ") != pw:
            sys.exit("passwords do not match")
        print(hash_password(pw))
    elif cmd == "gen-key":
        from .auth import generate_key, hash_key

        name = args[1] if len(args) > 1 else "client"
        key = generate_key()
        print(f"API key (give to the client, shown once): {key}")
        print(f"Add to WPS_MCP_STATIC_KEYS:               {name}:{hash_key(key)}")
    elif cmd == "set-token":
        import os
        from pathlib import Path

        token = getpass.getpass("kdocs token (input hidden): ").strip() if sys.stdin.isatty() else sys.stdin.read().strip()
        if not token:
            sys.exit("empty token")
        data_dir = Path(os.environ.get("WPS_MCP_DATA_DIR", "./data"))
        data_dir.mkdir(parents=True, exist_ok=True)
        target = data_dir / "kdocs_token"
        tmp = target.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(token)
        os.replace(tmp, target)
        print(f"saved to {target}; the running gateway picks it up on the next call")
    elif cmd == "gen-secret":
        print(secrets.token_urlsafe(48))
    elif cmd == "serve":
        import uvicorn

        from .config import Settings
        from .server import create_app

        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        settings = Settings()  # type: ignore[call-arg]
        uvicorn.run(
            create_app(settings),
            host=settings.host,
            port=settings.port,
            proxy_headers=True,
            forwarded_allow_ips="*",
            log_level="info",
        )
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
