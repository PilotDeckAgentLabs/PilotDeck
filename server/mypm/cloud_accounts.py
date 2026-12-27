"""Cloud identities, private library ownership and revocable browser sessions."""

from contextlib import closing, contextmanager
from hashlib import sha256
import hmac
from pathlib import Path
import secrets
import sqlite3
from time import time

from flask import current_app, session
from werkzeug.security import check_password_hash, generate_password_hash


# Local registrations can skip email proof. Never open their file in production.
PRODUCTION_ID = 0x50444341
LOCAL_ID = 0x50444C41
PASSWORD_METHOD = "scrypt:32768:8:3"
CODE_LIFETIME = 600
CODE_ATTEMPTS = 5
GOOGLE_WINDOW = 300
GOOGLE_ISSUER = "https://accounts.google.com"


class AccountError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _verify_schema(db: sqlite3.Connection, local: bool, version: int = 2) -> None:
    if (
        db.execute("PRAGMA application_id").fetchone()[0]
        != (LOCAL_ID if local else PRODUCTION_ID)
        or db.execute("PRAGMA user_version").fetchone()[0] != version
    ):
        raise RuntimeError("Invalid Cloud account database, version or deployment mode")


def initialize(root: Path, *, local: bool) -> None:
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / "accounts.db"
    if path.is_symlink():
        raise RuntimeError("Refusing linked Cloud account database")
    with closing(sqlite3.connect(path)) as db, db:
        # Serialize the first startup of multiple web workers, including mode selection.
        db.execute("BEGIN IMMEDIATE")
        if (
            not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
            and db.execute("PRAGMA application_id").fetchone()[0] == 0
            and db.execute("PRAGMA user_version").fetchone()[0] == 0
        ):
            db.execute("""CREATE TABLE libraries (
                id TEXT PRIMARY KEY NOT NULL, created_at INTEGER NOT NULL
            )""")
            db.execute("""CREATE TABLE accounts (
                id TEXT PRIMARY KEY NOT NULL, email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                library_id TEXT UNIQUE NOT NULL REFERENCES libraries(id),
                created_at INTEGER NOT NULL
            )""")
            db.execute("""CREATE TABLE browser_sessions (
                digest TEXT PRIMARY KEY NOT NULL,
                account_id TEXT NOT NULL REFERENCES accounts(id),
                expires_at INTEGER NOT NULL
            )""")
            db.execute(
                "CREATE INDEX sessions_by_account ON browser_sessions(account_id)"
            )
            db.execute("CREATE INDEX sessions_expiry ON browser_sessions(expires_at)")
            db.execute("""CREATE TABLE email_codes (
                email TEXT NOT NULL, purpose TEXT NOT NULL, digest TEXT NOT NULL,
                attempts INTEGER NOT NULL, expires_at INTEGER NOT NULL,
                PRIMARY KEY(email, purpose)
            )""")
            db.execute("""CREATE TABLE request_limits (
                bucket TEXT PRIMARY KEY NOT NULL, hits INTEGER NOT NULL, expires_at INTEGER NOT NULL
            )""")
            db.execute("CREATE INDEX limits_expiry ON request_limits(expires_at)")
            db.execute(f"PRAGMA application_id={LOCAL_ID if local else PRODUCTION_ID}")
            db.execute("PRAGMA user_version=1")
        if db.execute("PRAGMA user_version").fetchone()[0] == 1:
            _verify_schema(db, local, 1)
            # Only the identity store changes. Keep existing account, library and session IDs.
            db.execute(
                "ALTER TABLE browser_sessions ADD COLUMN google_authenticated_at INTEGER"
            )
            db.execute("""CREATE TABLE google_identities (
                issuer TEXT NOT NULL, subject TEXT NOT NULL,
                account_id TEXT UNIQUE NOT NULL REFERENCES accounts(id),
                linked_at INTEGER NOT NULL, PRIMARY KEY (issuer, subject)
            )""")
            db.execute("""CREATE TABLE google_flows (
                state_digest TEXT PRIMARY KEY NOT NULL, browser_digest TEXT NOT NULL,
                purpose TEXT NOT NULL CHECK (purpose IN ('login', 'register', 'link')),
                account_id TEXT REFERENCES accounts(id), nonce TEXT NOT NULL,
                verifier TEXT NOT NULL, expires_at INTEGER NOT NULL,
                CHECK ((purpose='link') = (account_id IS NOT NULL))
            )""")
            db.execute("CREATE INDEX google_expiry ON google_flows(expires_at)")
            db.execute("PRAGMA user_version=2")
        _verify_schema(db, local)
        required = {
            "accounts",
            "libraries",
            "browser_sessions",
            "email_codes",
            "request_limits",
            "google_identities",
            "google_flows",
        }
        tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        if not required.issubset(row[0] for row in tables):
            raise RuntimeError("Incomplete Cloud account database")
        db.commit()
        db.execute("PRAGMA journal_mode=WAL")


@contextmanager
def _database(*, write=False):
    path = Path(current_app.config["CLOUD_DIR"]) / "accounts.db"
    # Never create an empty identity database when a volume disappears.
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("Missing Cloud account database")
    uri = path.absolute().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        _verify_schema(db, current_app.config["CLOUD_LOCAL"])
        db.execute("PRAGMA foreign_keys=ON")
        if write:
            db.execute("BEGIN IMMEDIATE")
        yield db


def library_exists(library_id: str) -> bool:
    with _database() as db:
        return (
            db.execute("SELECT 1 FROM libraries WHERE id=?", (library_id,)).fetchone()
            is not None
        )


def _user(row: sqlite3.Row) -> dict:
    user = dict(
        id=row["id"],
        username=row["email"],
        email=row["email"],
        role="admin",
        libraryId=row["library_id"],
    )
    if current_app.extensions.get("google_oidc") or row["google_linked"]:
        user.update(
            hasPassword=bool(row["has_password"]),
            googleLinked=bool(row["google_linked"]),
        )
    return user


def _session_digest() -> str:
    return sha256(session.get("sid", "").encode()).hexdigest()


def _current_account(db: sqlite3.Connection) -> sqlite3.Row | None:
    if not session.get("sid") or not session.get("user_id"):
        return None
    return db.execute(
        """SELECT a.id, a.email, a.library_id, a.password_hash<>'' AS has_password,
                  i.subject IS NOT NULL AS google_linked, s.google_authenticated_at
           FROM accounts a
           JOIN browser_sessions s ON s.account_id=a.id
           JOIN libraries l ON l.id=a.library_id
           LEFT JOIN google_identities i ON i.account_id=a.id
           WHERE s.digest=? AND s.account_id=? AND s.expires_at>?""",
        (_session_digest(), session["user_id"], int(time())),
    ).fetchone()


def session_user() -> dict | None:
    if not session.get("sid"):
        return None
    with _database() as db:
        row = _current_account(db)
    return _user(row) if row else None


def _require_session(db: sqlite3.Connection, account_id: str) -> sqlite3.Row:
    account = _current_account(db)
    if not account or account["id"] != account_id:
        raise AccountError("会话已失效，请重新登录", 401)
    return account


def _new_session(db: sqlite3.Connection, account: sqlite3.Row, *, google=False) -> dict:
    now = int(time())
    lifetime = int(current_app.permanent_session_lifetime.total_seconds())
    db.execute("DELETE FROM browser_sessions WHERE expires_at<=?", (now,))
    db.execute("DELETE FROM browser_sessions WHERE digest=?", (_session_digest(),))
    session.clear()
    session.update(
        sid=secrets.token_urlsafe(32),
        user_id=account["id"],
        username=account["email"],
        role="admin",
    )
    db.execute(
        """INSERT INTO browser_sessions(digest,account_id,expires_at,google_authenticated_at)
           VALUES (?, ?, ?, ?)""",
        (_session_digest(), account["id"], now + lifetime, now if google else None),
    )
    return _user(_require_session(db, account["id"]))


def logout() -> None:
    with _database(write=True) as db:
        db.execute("DELETE FROM browser_sessions WHERE digest=?", (_session_digest(),))
    session.clear()


def limit(action: str, target: str, maximum: int, seconds: int) -> None:
    """Share limits between workers and keep expired buckets bounded."""
    now = int(time())
    bucket = action + ":" + sha256(target.encode()).hexdigest()
    with _database(write=True) as db:
        db.execute("DELETE FROM request_limits WHERE expires_at<=?", (now,))
        db.execute(
            """INSERT INTO request_limits VALUES (?, 1, ?)
               ON CONFLICT(bucket) DO UPDATE SET hits=hits+1""",
            (bucket, now + seconds),
        )
        hits = db.execute(
            "SELECT hits FROM request_limits WHERE bucket=?", (bucket,)
        ).fetchone()[0]
        if hits > maximum:
            raise AccountError("请求过于频繁，请稍后再试", 429)


def _code_digest(email: str, purpose: str, code: str) -> str:
    secret = current_app.secret_key
    if not secret:
        raise RuntimeError("Missing Cloud signing key")
    key = secret.encode() if isinstance(secret, str) else secret
    return hmac.new(
        key, f"email:{email}:{purpose}:{code}".encode(), "sha256"
    ).hexdigest()


def send_code(email: str, purpose: str) -> None:
    mailer = current_app.extensions["cloud_mailer"]
    if mailer is None:
        raise AccountError("当前环境未启用邮件服务", 403)
    limit("email-minute", email, 1, 60)
    limit("email-hour", email, 6, 3600)
    code = f"{secrets.randbelow(1000000):06d}"
    now = int(time())
    digest = _code_digest(email, purpose, code)
    with _database(write=True) as db:
        db.execute("DELETE FROM email_codes WHERE expires_at<=?", (now,))
        db.execute(
            "INSERT OR REPLACE INTO email_codes VALUES (?, ?, ?, ?, ?)",
            (email, purpose, digest, CODE_ATTEMPTS, now + CODE_LIFETIME),
        )
    # Delivery follows the same path for existing and unknown addresses.
    try:
        mailer.send_code(email, purpose, code)
    except (OSError, ValueError):
        with _database(write=True) as db:
            db.execute("DELETE FROM email_codes WHERE digest=?", (digest,))
        raise AccountError("邮件暂时无法发送，请稍后再试", 503) from None


def _consume_code(db, email: str, purpose: str, code: str) -> None:
    row = db.execute(
        """SELECT digest FROM email_codes WHERE email=? AND purpose=?
           AND attempts>0 AND expires_at>?""",
        (email, purpose, int(time())),
    ).fetchone()
    if not row or not hmac.compare_digest(
        row["digest"], _code_digest(email, purpose, code)
    ):
        if row:
            db.execute(
                "UPDATE email_codes SET attempts=attempts-1 WHERE email=? AND purpose=?",
                (email, purpose),
            )
            db.commit()  # Failed attempts must survive the error response.
        raise AccountError("验证码无效或已过期")
    db.execute("DELETE FROM email_codes WHERE email=?", (email,))


def _create_account(db: sqlite3.Connection, email: str, encoded: str) -> sqlite3.Row:
    account_id, library_id = secrets.token_hex(16), secrets.token_hex(16)
    now = int(time())
    db.execute("INSERT INTO libraries VALUES (?, ?)", (library_id, now))
    db.execute(
        """INSERT INTO accounts(id,email,password_hash,library_id,created_at)
           VALUES (?, ?, ?, ?, ?)""",
        (account_id, email, encoded, library_id, now),
    )
    current_app.extensions["provision_library"](library_id)
    return db.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()


def register(email: str, password: str, code: str) -> dict:
    encoded = generate_password_hash(password, method=PASSWORD_METHOD)
    with _database(write=True) as db:
        if current_app.extensions["cloud_mailer"] is not None:
            _consume_code(db, email, "register", code)
        if db.execute("SELECT 1 FROM accounts WHERE email=?", (email,)).fetchone():
            db.commit()  # A valid email code can only be used once.
            raise AccountError("此邮箱已注册，请登录", 409)
        return _new_session(db, _create_account(db, email, encoded))


def _authenticate(email: str, password: str, *, changing=False) -> sqlite3.Row:
    with _database() as db:
        account = db.execute(
            "SELECT * FROM accounts WHERE email=?", (email,)
        ).fetchone()
    # Use the same KDF cost for an unknown email. Hold no write lock while hashing.
    if not account or not account["password_hash"]:
        generate_password_hash(password, method=PASSWORD_METHOD)
        raise AccountError("邮箱或密码错误", 401)
    if not check_password_hash(account["password_hash"], password):
        if changing:
            raise AccountError("当前密码错误")
        raise AccountError("邮箱或密码错误", 401)
    return account


def login(email: str, password: str) -> dict:
    account = _authenticate(email, password)
    with _database(write=True) as db:
        # A password reset during the KDF invalidates the login in flight.
        if not db.execute(
            "SELECT 1 FROM accounts WHERE id=? AND password_hash=?",
            (account["id"], account["password_hash"]),
        ).fetchone():
            raise AccountError("登录状态已变化，请重试", 401)
        return _new_session(db, account)


def _replace_password(db, account_id: str, encoded: str) -> None:
    db.execute("UPDATE accounts SET password_hash=? WHERE id=?", (encoded, account_id))
    db.execute("DELETE FROM browser_sessions WHERE account_id=?", (account_id,))
    db.execute(
        "DELETE FROM email_codes WHERE email=(SELECT email FROM accounts WHERE id=?)",
        (account_id,),
    )


def change_password(user: dict, current_password: str, password: str) -> dict:
    account = _authenticate(user["email"], current_password, changing=True)
    encoded = generate_password_hash(password, method=PASSWORD_METHOD)
    with _database(write=True) as db:
        _require_session(db, account["id"])
        _replace_password(db, account["id"], encoded)
        return _new_session(db, account)


def reset_password(email: str, password: str, code: str) -> None:
    if current_app.extensions["cloud_mailer"] is None:
        raise AccountError("当前环境未启用邮件服务", 403)
    encoded = generate_password_hash(password, method=PASSWORD_METHOD)
    with _database(write=True) as db:
        _consume_code(db, email, "reset", code)
        # Email recovery only replaces a password. A Google-only account must
        # first prove its linked subject, even if the email address was reassigned.
        row = db.execute(
            "SELECT id FROM accounts WHERE email=? AND password_hash<>''", (email,)
        ).fetchone()
        if not row:
            db.commit()
            raise AccountError("验证码无效或已过期")
        _replace_password(db, row["id"], encoded)


def set_password(user: dict, password: str) -> dict:
    encoded = generate_password_hash(password, method=PASSWORD_METHOD)
    with _database(write=True) as db:
        account = _require_session(db, user["id"])
        if account["has_password"] or not account["google_linked"]:
            raise AccountError("已有密码，请使用修改密码", 409)
        verified_at = account["google_authenticated_at"]
        if verified_at is None or not 0 <= int(time()) - verified_at < GOOGLE_WINDOW:
            raise AccountError(
                "请退出后重新使用 Google 登录，并在 5 分钟内设置密码", 403
            )
        _replace_password(db, user["id"], encoded)
        return _new_session(db, account)


def unlink_google(user: dict, password: str) -> dict:
    if not user.get("hasPassword"):
        raise AccountError("请先设置密码，再解除绑定", 409)
    account = _authenticate(user["email"], password, changing=True)
    with _database(write=True) as db:
        current = _require_session(db, account["id"])
        if not current["google_linked"]:
            raise AccountError("尚未绑定 Google", 409)
        db.execute("DELETE FROM google_identities WHERE account_id=?", (current["id"],))
        db.execute("DELETE FROM browser_sessions WHERE account_id=?", (current["id"],))
        return _new_session(db, current)


def _google_browser_digest() -> str:
    if session.get("sid"):
        return _session_digest()
    return sha256(session.get("google_browser", "").encode()).hexdigest()


def begin_google(purpose: str, *, user: dict | None = None, password: str = "") -> dict:
    if purpose == "link":
        if not user:
            raise AccountError("请先登录", 401)
        _authenticate(user["email"], password, changing=True)
    elif session_user():
        raise AccountError("已登录，请在我的账号中绑定 Google", 409)
    elif session.get("sid") or not session.get("google_browser"):
        # Tabs share the anonymous browser binding, but each has a separate state.
        session.clear()
        session["google_browser"] = secrets.token_urlsafe(32)

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    now = int(time())
    with _database(write=True) as db:
        if user and _require_session(db, user["id"])["google_linked"]:
            raise AccountError("已绑定 Google", 409)
        db.execute("DELETE FROM google_flows WHERE expires_at<=?", (now,))
        db.execute(
            """INSERT INTO google_flows
               (state_digest,browser_digest,purpose,account_id,nonce,verifier,expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                sha256(state.encode()).hexdigest(),
                _google_browser_digest(),
                purpose,
                user["id"] if user else None,
                nonce,
                verifier,
                now + GOOGLE_WINDOW,
            ),
        )
    return dict(state=state, nonce=nonce, verifier=verifier)


def consume_google_flow(state: str) -> sqlite3.Row | None:
    # Commit consumption before token exchange, including denial and provider failures.
    if not state or not (session.get("sid") or session.get("google_browser")):
        return None
    digest = sha256(state.encode()).hexdigest()
    with _database(write=True) as db:
        flow = db.execute(
            """SELECT * FROM google_flows
               WHERE state_digest=? AND browser_digest=? AND expires_at>?""",
            (digest, _google_browser_digest(), int(time())),
        ).fetchone()
        if flow:
            db.execute("DELETE FROM google_flows WHERE state_digest=?", (digest,))
            if flow["account_id"] and not _current_account(db):
                return None
        return flow


def _claim_imported_account(
    db: sqlite3.Connection, flow: sqlite3.Row, email: str
) -> sqlite3.Row | None:
    # Only a fresh, authoritative login for an explicitly imported, locked
    # account may consume the offline grant. A matching email alone never links.
    if (
        flow["purpose"] != "login"
        or current_app.config["CLOUD_REGISTRATION"] != "closed"
        or not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='pending_google_imports'"
        ).fetchone()
    ):
        return None
    account = db.execute(
        """SELECT a.id, a.email FROM pending_google_imports p
           JOIN accounts a ON a.id=p.account_id AND a.library_id=p.library_id
           JOIN libraries l ON l.id=a.library_id
           WHERE a.email=? AND p.email_digest=? AND a.password_hash=''
           AND p.approved_at<=? AND p.expires_at>?
           AND NOT EXISTS (SELECT 1 FROM google_identities WHERE account_id=a.id)
           AND NOT EXISTS (SELECT 1 FROM browser_sessions WHERE account_id=a.id)""",
        (
            email,
            sha256(email.encode()).hexdigest(),
            flow["expires_at"] - GOOGLE_WINDOW,
            int(time()),
        ),
    ).fetchone()
    if account:
        db.execute(
            "DELETE FROM pending_google_imports WHERE account_id=?", (account["id"],)
        )
    return account


def complete_google(
    flow: sqlite3.Row, subject: str, email: str, authoritative: bool
) -> str:
    with _database(write=True) as db:
        if flow["expires_at"] <= int(time()):
            return "expired"
        linked = db.execute(
            """SELECT a.id, a.email FROM accounts a
               JOIN google_identities i ON i.account_id=a.id
               WHERE i.issuer=? AND i.subject=?""",
            (GOOGLE_ISSUER, subject),
        ).fetchone()
        if flow["purpose"] == "link":
            account = _current_account(db)
            if not account or account["id"] != flow["account_id"]:
                return "expired"
            if linked or account["google_linked"]:
                return "conflict"
            if account["email"] != email:
                return "email-mismatch"
        elif linked:
            # Email is mutable. Only the verified Google subject selects a linked account.
            _new_session(db, linked, google=True)
            return "signed-in"
        elif authoritative and (imported := _claim_imported_account(db, flow, email)):
            account = imported
        else:
            if db.execute("SELECT 1 FROM accounts WHERE email=?", (email,)).fetchone():
                return "password-required"
            if flow["purpose"] != "register":
                return "not-linked"
            if current_app.config["CLOUD_REGISTRATION"] != "open":
                return "closed"
            if not authoritative:
                return "email-unverified"
            # Empty hash means no local password. It can never pass _authenticate.
            account = _create_account(db, email, "")

        db.execute(
            "INSERT INTO google_identities (issuer,subject,account_id,linked_at) VALUES (?,?,?,?)",
            (GOOGLE_ISSUER, subject, account["id"], int(time())),
        )
        _new_session(db, account, google=True)
        return "linked" if flow["purpose"] == "link" else "signed-in"
