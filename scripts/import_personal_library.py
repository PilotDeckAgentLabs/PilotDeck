"""Register a vetted single-owner export in a stopped PilotDeck Cloud instance.

Run as a module in the release root. Read the private owner metadata from stdin,
never from process arguments. An import is not an authenticated web session.
"""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
from time import time

from server.mypm import cloud_accounts
from server.mypm.api.cloud_auth import _email
from server.mypm.libraries import _library_path


def register_import(
    root: Path,
    library_id: str,
    *,
    owner_id: str,
    created_at: int,
    email: str,
    local: bool = False,
) -> None:
    root = root.resolve(strict=True)
    account_db = root / "accounts.db"
    library = _library_path(root, library_id)
    if account_db.is_symlink() or not account_db.is_file() or not library.is_file():
        raise ValueError("Expected existing private databases")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", owner_id):
        raise ValueError("Invalid owner ID")
    email = _email(email)
    now = int(time())
    if not isinstance(created_at, int) or not 0 < created_at <= now:
        raise ValueError("Invalid creation time")

    with closing(sqlite3.connect(library.as_uri() + "?mode=ro", uri=True)) as source:
        if (
            source.execute("PRAGMA user_version").fetchone() != (9,)
            or source.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or source.execute("PRAGMA foreign_key_check").fetchone()
            or source.execute("SELECT 1 FROM users").fetchone()
            or source.execute(
                "SELECT value FROM meta WHERE key='library_id'"
            ).fetchall()
            != [(library_id,)]
        ):
            raise ValueError("Invalid library export")
        routes = source.execute(
            "SELECT digest FROM agent_tokens WHERE revoked_at IS NULL"
        ).fetchall()
        if any(not re.fullmatch("[a-f0-9]{64}", digest) for (digest,) in routes):
            raise ValueError("Invalid Agent credential metadata")

    with closing(sqlite3.connect(account_db.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        cloud_accounts._verify_schema(db, local)
        db.execute("""CREATE TABLE IF NOT EXISTS imported_agent_tokens (
            digest TEXT PRIMARY KEY NOT NULL,
            library_id TEXT NOT NULL REFERENCES libraries(id)
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS pending_google_imports (
            account_id TEXT PRIMARY KEY NOT NULL REFERENCES accounts(id),
            library_id TEXT UNIQUE NOT NULL REFERENCES libraries(id),
            email_digest TEXT UNIQUE NOT NULL,
            approved_at INTEGER NOT NULL, expires_at INTEGER NOT NULL
        )""")
        db.execute(
            "INSERT INTO libraries(id,created_at) VALUES(?,?)", (library_id, now)
        )
        db.execute(
            """INSERT INTO accounts(id,email,password_hash,library_id,created_at)
               VALUES (?,?,'',?,?)""",
            (owner_id, email, library_id, created_at),
        )
        db.executemany(
            "INSERT INTO imported_agent_tokens(digest,library_id) VALUES(?,?)",
            [(digest, library_id) for (digest,) in routes],
        )
        # Require a new Google flow after the grant. No password is imported,
        # and the existing signed-in password setup policy still applies.
        db.execute(
            """INSERT INTO pending_google_imports
               (account_id,library_id,email_digest,approved_at,expires_at) VALUES(?,?,?,?,?)""",
            (
                owner_id,
                library_id,
                sha256(email.encode()).hexdigest(),
                now,
                now + 86400,
            ),
        )
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Account consistency check failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloud-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        owner = json.load(sys.stdin)
        register_import(
            args.cloud_dir,
            owner["library_id"],
            owner_id=owner["owner_id"],
            created_at=owner["created_at"],
            email=owner["email"],
        )
    except (
        OSError,
        KeyError,
        TypeError,
        ValueError,
        RuntimeError,
        sqlite3.Error,
        cloud_accounts.AccountError,
    ):
        print(
            "Cloud import rejected. Check the offline export and owner metadata.",
            file=sys.stderr,
        )
        return 1
    print("Imported one owner and library. Google verification pending.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
