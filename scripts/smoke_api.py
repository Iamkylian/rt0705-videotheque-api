#!/usr/bin/env python3
"""Live smoke test against a running RT0705 videotheque API (HTTPS + mTLS).

Stdlib only — no third-party HTTP clients. Intended for VM hosts without pip.
Never prints passwords, access tokens, MFA tokens, or TOTP codes.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import secrets
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

SENSITIVE_KEYS = frozenset(
    {
        "access_token",
        "mfa_jeton",
        "mot_de_passe",
        "ancien_mot_de_passe",
        "nouveau_mot_de_passe",
        "code",
        "password",
        "password_hash",
        "totp_secret_enc",
        "totp_pending_secret_enc",
    }
)

GREEN = "\033[32m"
RED = "\033[31m"
RESET = "\033[0m"


class SmokeStats:
    """Pass/fail counters for the final summary."""

    def __init__(self) -> None:
        self.passed = 0
        self.failed = 0


def build_parser() -> argparse.ArgumentParser:
    """CLI for the live smoke suite (no password / insecure flags)."""
    parser = argparse.ArgumentParser(
        description=(
            "Smoke-test the live RT0705 API over HTTPS+mTLS "
            "(stdlib only; never pass the admin password on the CLI)."
        )
    )
    parser.add_argument(
        "--base-url",
        default="https://127.0.0.1:5000",
        help="API base URL (default: https://127.0.0.1:5000)",
    )
    parser.add_argument(
        "--cacert",
        default="certs/lab-ca.crt",
        help="Lab CA certificate (default: certs/lab-ca.crt)",
    )
    parser.add_argument(
        "--cert",
        default="certs/frontend.crt",
        help="mTLS client certificate (default: certs/frontend.crt)",
    )
    parser.add_argument(
        "--key",
        default="certs/frontend.key",
        help="mTLS client private key (default: certs/frontend.key)",
    )
    parser.add_argument(
        "--admin-email",
        default=None,
        help="Admin email (prompted if omitted)",
    )
    parser.add_argument(
        "--tmdb",
        action="store_true",
        help="Also call the external TMDB search endpoint",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI colors in PASS/FAIL lines",
    )
    return parser


def make_ssl_context(
    cacert: str,
    cert: str | None = None,
    key: str | None = None,
) -> ssl.SSLContext:
    """Strict TLS context; hostname verification stays on (no insecure mode)."""
    ctx = ssl.create_default_context(cafile=cacert)
    if cert is not None and key is not None:
        ctx.load_cert_chain(certfile=cert, keyfile=key)
    return ctx


def error_code(body: Any) -> str | None:
    """Extract the business error code from an API error payload."""
    if not isinstance(body, dict):
        return None
    err = body.get("error")
    if isinstance(err, dict):
        code = err.get("code")
        if isinstance(code, str):
            return code
    return None


def contains_sensitive(value: str) -> bool:
    """Return True if *value* looks like it embeds a secret or token."""
    if value in SENSITIVE_KEYS:
        return True
    lowered = value.lower()
    markers = (
        "access_token",
        "mfa_jeton",
        "mot_de_passe",
        "password_hash",
        "totp_secret",
        "ancien_mot_de_passe",
        "nouveau_mot_de_passe",
    )
    return any(marker in lowered for marker in markers)


def format_check_line(
    ok: bool,
    method: str,
    path: str,
    status: int | None = None,
    biz: str | None = None,
    note: str | None = None,
    *,
    color: bool = True,
) -> str:
    """Build a one-line result. Never include tokens or secrets."""
    label = "PASS" if ok else "FAIL"
    if color:
        painted = f"{GREEN}[{label}]{RESET}" if ok else f"{RED}[{label}]{RESET}"
    else:
        painted = f"[{label}]"
    parts = [painted, f"{method} {path}"]
    if status is not None:
        parts.append(f"→ {status}")
    if biz:
        parts.append("(redacted)" if contains_sensitive(biz) else biz)
    if note:
        safe_note = "redacted" if contains_sensitive(note) else note
        parts.append(f"— {safe_note}")
    return " ".join(parts)


def record(
    stats: SmokeStats,
    ok: bool,
    method: str,
    path: str,
    status: int | None = None,
    biz: str | None = None,
    note: str | None = None,
    *,
    color: bool = True,
) -> None:
    """Print one check line and update counters."""
    if ok:
        stats.passed += 1
    else:
        stats.failed += 1
    print(
        format_check_line(
            ok, method, path, status=status, biz=biz, note=note, color=color
        )
    )


def request_json(
    method: str,
    url: str,
    ctx: ssl.SSLContext,
    *,
    token: str | None = None,
    payload: dict | None = None,
    timeout: float = 15.0,
) -> tuple[int | None, dict[str, str], Any, BaseException | None]:
    """Perform an HTTPS JSON request. Returns (status, headers, body, error)."""
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
            raw = resp.read()
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            body: Any = None
            if raw:
                try:
                    body = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    body = raw.decode("utf-8", errors="replace")
            return resp.status, hdrs, body, None
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        hdrs = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        body = None
        if raw:
            try:
                body = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                body = raw.decode("utf-8", errors="replace")
        return exc.code, hdrs, body, None
    except (ssl.SSLError, urllib.error.URLError, ConnectionResetError, OSError) as exc:
        return None, {}, None, exc


def join_url(base: str, path: str) -> str:
    """Join base URL and absolute API path."""
    return urllib.parse.urljoin(base.rstrip("/") + "/", path.lstrip("/"))


def login(
    base: str,
    ctx: ssl.SSLContext,
    email: str,
    password: str,
) -> tuple[str | None, int | None, Any, str | None]:
    """Login; if MFA is required, prompt for a TOTP code (hidden).

    Returns (access_token, http_status, body, business_error_code).
    """
    status, _hdrs, body, err = request_json(
        "POST",
        join_url(base, "/api/v1/auth/login"),
        ctx,
        payload={"email": email, "mot_de_passe": password},
    )
    if err is not None:
        return None, None, None, None
    if (
        status == 200
        and isinstance(body, dict)
        and body.get("mfa_requis") is True
        and isinstance(body.get("mfa_jeton"), str)
    ):
        code = getpass.getpass("Code TOTP : ")
        status, _hdrs, body, err = request_json(
            "POST",
            join_url(base, "/api/v1/auth/totp"),
            ctx,
            payload={"mfa_jeton": body["mfa_jeton"], "code": code},
        )
        if err is not None:
            return None, None, None, None
    if status == 200 and isinstance(body, dict):
        token = body.get("access_token")
        if isinstance(token, str) and token:
            return token, status, body, None
    return None, status, body, error_code(body)


def run_checks(args: argparse.Namespace) -> int:
    """Execute the ordered smoke checks and best-effort cleanup."""
    color = not args.no_color
    stats = SmokeStats()
    base = args.base_url.rstrip("/")
    # timezone.utc kept for Python 3.10+ hosts (datetime.UTC is 3.11+).
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")  # noqa: UP017
    stamp = str(int(time.time()))

    admin_email = args.admin_email
    if not admin_email:
        admin_email = input("E-mail admin : ").strip()
    admin_password = os.environ.get("SMOKE_ADMIN_PASSWORD")
    if not admin_password:
        admin_password = getpass.getpass("Mot de passe admin : ")

    try:
        ctx = make_ssl_context(args.cacert, args.cert, args.key)
    except PermissionError:
        print(
            f"Cannot read mTLS key/cert ({args.key} / {args.cert}): PermissionError. "
            "Fix ownership/mode (e.g. chmod 640 or chown) then retry. "
            "Do not paste private key contents.",
            file=sys.stderr,
        )
        return 1
    except OSError as exc:
        print(f"Cannot build TLS context: {exc}", file=sys.stderr)
        return 1

    ctx_no_client = make_ssl_context(args.cacert)

    admin_token: str | None = None
    user_token: str | None = None
    user_created = False
    user_email = f"smoke-{stamp}@test.invalid"
    user_password = secrets.token_urlsafe(18)
    user_password_new = secrets.token_urlsafe(18)
    film_id: str | None = None
    film_title = f"SMOKE-TEST {ts}"
    primary_support_id: str | None = None
    extra_support_id: str | None = None

    try:
        # 1. Health with mTLS
        status, _h, body, err = request_json("GET", join_url(base, "/health"), ctx)
        version = ""
        ok = (
            err is None
            and status == 200
            and isinstance(body, dict)
            and body.get("status") == "ok"
            and body.get("mongodb") == "up"
        )
        if ok and isinstance(body.get("version"), str):
            version = body["version"][:7]
        record(
            stats,
            ok,
            "GET",
            "/health",
            status,
            note=f"version={version}" if version else ("TLS/HTTP error" if err else None),
            color=color,
        )

        # 2. mTLS required: bare TLS client must fail
        status2, _h2, _b2, err2 = request_json(
            "GET", join_url(base, "/health"), ctx_no_client
        )
        if err2 is not None and status2 is None:
            mtls_ok = isinstance(
                err2,
                (ssl.SSLError, urllib.error.URLError, ConnectionResetError, OSError),
            )
            note = type(err2).__name__
        elif status2 == 200:
            mtls_ok = False
            note = "TLS_MTLS n'est pas actif"
        else:
            mtls_ok = False
            note = f"unexpected status={status2}"
        record(
            stats,
            mtls_ok,
            "GET",
            "/health (no client cert)",
            status2,
            note=note,
            color=color,
        )

        # 3. Films without token
        status, _h, body, err = request_json(
            "GET", join_url(base, "/api/v1/films"), ctx
        )
        biz = error_code(body)
        record(
            stats,
            err is None and status == 401 and biz == "UNAUTHORIZED",
            "GET",
            "/api/v1/films",
            status,
            biz,
            color=color,
        )

        # 4. Films with bogus token
        status, _h, body, err = request_json(
            "GET",
            join_url(base, "/api/v1/films"),
            ctx,
            token="not-a-real-token",
        )
        biz = error_code(body)
        record(
            stats,
            err is None and status == 401 and biz == "UNAUTHORIZED",
            "GET",
            "/api/v1/films (bogus token)",
            status,
            biz,
            color=color,
        )

        # 5. Login unknown email
        status, _h, body, err = request_json(
            "POST",
            join_url(base, "/api/v1/auth/login"),
            ctx,
            payload={
                "email": f"smoke-nobody-{stamp}@test.invalid",
                "mot_de_passe": secrets.token_urlsafe(18),
            },
        )
        biz = error_code(body)
        record(
            stats,
            err is None and status == 401 and biz == "INVALID_CREDENTIALS",
            "POST",
            "/api/v1/auth/login (unknown)",
            status,
            biz,
            color=color,
        )

        # 6. Admin login + /me
        admin_token, status, body, biz = login(base, ctx, admin_email, admin_password)
        login_ok = admin_token is not None and status == 200
        record(
            stats,
            login_ok,
            "POST",
            "/api/v1/auth/login (admin)",
            status,
            biz,
            color=color,
        )
        role_ok = False
        me_status: int | None = None
        me_biz: str | None = None
        if admin_token:
            me_status, _h, me_body, me_err = request_json(
                "GET", join_url(base, "/api/v1/auth/me"), ctx, token=admin_token
            )
            me_biz = error_code(me_body)
            role_ok = (
                me_err is None
                and me_status == 200
                and isinstance(me_body, dict)
                and me_body.get("role") == "admin"
            )
        record(
            stats,
            role_ok,
            "GET",
            "/api/v1/auth/me",
            me_status,
            me_biz,
            note="role=admin" if role_ok else None,
            color=color,
        )

        # 7. Invalid film create
        status, _h, body, err = request_json(
            "POST",
            join_url(base, "/api/v1/films"),
            ctx,
            token=admin_token,
            payload={"titre": film_title, "annee": 1500},
        )
        biz = error_code(body)
        record(
            stats,
            err is None and status == 422 and biz == "VALIDATION_ERROR",
            "POST",
            "/api/v1/films (invalid)",
            status,
            biz,
            color=color,
        )

        # 8. Valid film create
        status, hdrs, body, err = request_json(
            "POST",
            join_url(base, "/api/v1/films"),
            ctx,
            token=admin_token,
            payload={
                "titre": film_title,
                "annee": 2010,
                "genres": ["Test"],
                "supports": [
                    {
                        "type": "physique",
                        "format": "Blu-ray",
                        "emplacement": "Smoke",
                    }
                ],
            },
        )
        location = hdrs.get("location", "")
        create_ok = (
            err is None
            and status == 201
            and isinstance(body, dict)
            and isinstance(body.get("id"), str)
            and bool(location)
        )
        if create_ok:
            film_id = body["id"]
            supports = body.get("supports") or []
            if supports and isinstance(supports[0], dict):
                primary_support_id = supports[0].get("id")
        record(
            stats,
            create_ok,
            "POST",
            "/api/v1/films",
            status,
            note="Location" if location else "missing Location",
            color=color,
        )

        # 9. GET + PATCH synopsis
        get_ok = False
        patch_ok = False
        get_status: int | None = None
        patch_status: int | None = None
        if film_id:
            get_status, _h, gbody, gerr = request_json(
                "GET",
                join_url(base, f"/api/v1/films/{film_id}"),
                ctx,
                token=admin_token,
            )
            get_ok = (
                gerr is None
                and get_status == 200
                and isinstance(gbody, dict)
                and gbody.get("id") == film_id
            )
            synopsis = f"Smoke synopsis {ts}"
            patch_status, _h, pbody, perr = request_json(
                "PATCH",
                join_url(base, f"/api/v1/films/{film_id}"),
                ctx,
                token=admin_token,
                payload={"synopsis": synopsis},
            )
            patch_ok = (
                perr is None
                and patch_status == 200
                and isinstance(pbody, dict)
                and pbody.get("synopsis") == synopsis
            )
        record(
            stats,
            get_ok,
            "GET",
            f"/api/v1/films/{film_id or '?'}",
            get_status,
            color=color,
        )
        record(
            stats,
            patch_ok,
            "PATCH",
            f"/api/v1/films/{film_id or '?'}",
            patch_status,
            note="synopsis",
            color=color,
        )

        # 10. Supports add / delete / last-support
        add_ok = False
        del_ok = False
        last_ok = False
        add_status = del_status = last_status = None
        last_biz = None
        if film_id:
            add_status, _h, sbody, serr = request_json(
                "POST",
                join_url(base, f"/api/v1/films/{film_id}/supports"),
                ctx,
                token=admin_token,
                payload={
                    "type": "numerique",
                    "format": "MKV",
                    "emplacement": "Smoke/mkv",
                },
            )
            add_ok = (
                serr is None
                and add_status == 201
                and isinstance(sbody, dict)
                and isinstance(sbody.get("id"), str)
            )
            if add_ok:
                extra_support_id = sbody["id"]
            if extra_support_id:
                del_status, _h, _db, derr = request_json(
                    "DELETE",
                    join_url(
                        base,
                        f"/api/v1/films/{film_id}/supports/{extra_support_id}",
                    ),
                    ctx,
                    token=admin_token,
                )
                del_ok = derr is None and del_status == 204
                extra_support_id = None
            if primary_support_id:
                last_status, _h, lbody, lerr = request_json(
                    "DELETE",
                    join_url(
                        base,
                        f"/api/v1/films/{film_id}/supports/{primary_support_id}",
                    ),
                    ctx,
                    token=admin_token,
                )
                last_biz = error_code(lbody)
                last_ok = (
                    lerr is None and last_status == 409 and last_biz == "LAST_SUPPORT"
                )
        record(
            stats,
            add_ok,
            "POST",
            f"/api/v1/films/{film_id or '?'}/supports",
            add_status,
            color=color,
        )
        record(
            stats,
            del_ok,
            "DELETE",
            f"/api/v1/films/{film_id or '?'}/supports/extra",
            del_status,
            color=color,
        )
        record(
            stats,
            last_ok,
            "DELETE",
            f"/api/v1/films/{film_id or '?'}/supports/last",
            last_status,
            last_biz,
            color=color,
        )

        # 11. Search
        q = urllib.parse.urlencode({"q": "SMOKE-TEST"})
        status, _h, body, err = request_json(
            "GET",
            join_url(base, f"/api/v1/films?{q}"),
            ctx,
            token=admin_token,
        )
        found = False
        if err is None and status == 200 and isinstance(body, dict):
            items = body.get("items") or []
            found = any(
                isinstance(it, dict) and it.get("id") == film_id for it in items
            )
        record(
            stats,
            found,
            "GET",
            "/api/v1/films?q=SMOKE-TEST",
            status,
            note="film in items" if found else "film missing",
            color=color,
        )

        # 12. Create user + EMAIL_EXISTS
        status, _h, body, err = request_json(
            "POST",
            join_url(base, "/api/v1/admin/utilisateurs"),
            ctx,
            token=admin_token,
            payload={
                "email": user_email,
                "nom_affiche": "Smoke User",
                "mot_de_passe": user_password,
            },
        )
        user_created = bool(err is None and status == 201)
        record(
            stats,
            user_created,
            "POST",
            "/api/v1/admin/utilisateurs",
            status,
            error_code(body),
            color=color,
        )
        status, _h, body, err = request_json(
            "POST",
            join_url(base, "/api/v1/admin/utilisateurs"),
            ctx,
            token=admin_token,
            payload={
                "email": user_email,
                "nom_affiche": "Smoke User",
                "mot_de_passe": user_password,
            },
        )
        biz = error_code(body)
        record(
            stats,
            err is None and status == 409 and biz == "EMAIL_EXISTS",
            "POST",
            "/api/v1/admin/utilisateurs (dup)",
            status,
            biz,
            color=color,
        )

        # 13. User login
        user_token, status, body, biz = login(base, ctx, user_email, user_password)
        record(
            stats,
            user_token is not None and status == 200,
            "POST",
            "/api/v1/auth/login (user)",
            status,
            biz,
            color=color,
        )

        # 14. User forbidden on admin routes
        status, _h, body, err = request_json(
            "POST",
            join_url(base, "/api/v1/films"),
            ctx,
            token=user_token,
            payload={
                "titre": "Nope",
                "annee": 2010,
                "supports": [
                    {"type": "physique", "format": "DVD", "emplacement": "x"}
                ],
            },
        )
        biz = error_code(body)
        record(
            stats,
            err is None and status == 403 and biz == "FORBIDDEN",
            "POST",
            "/api/v1/films (user)",
            status,
            biz,
            color=color,
        )
        status, _h, body, err = request_json(
            "GET",
            join_url(base, "/api/v1/admin/statistiques"),
            ctx,
            token=user_token,
        )
        biz = error_code(body)
        record(
            stats,
            err is None and status == 403 and biz == "FORBIDDEN",
            "GET",
            "/api/v1/admin/statistiques (user)",
            status,
            biz,
            color=color,
        )

        # 15. Suivi note rules
        bad_ok = False
        good_ok = False
        bad_status = good_status = None
        bad_biz = None
        if film_id and user_token:
            bad_status, _h, bbody, berr = request_json(
                "PATCH",
                join_url(base, f"/api/v1/films/{film_id}/mon-suivi"),
                ctx,
                token=user_token,
                payload={"note": 4},
            )
            details = []
            if isinstance(bbody, dict):
                err_obj = bbody.get("error")
                if isinstance(err_obj, dict):
                    details = err_obj.get("details") or []
            has_issue = any(
                isinstance(d, dict) and d.get("issue") == "requires_vu_true"
                for d in details
            )
            bad_biz = error_code(bbody)
            bad_ok = (
                berr is None
                and bad_status == 422
                and bad_biz == "VALIDATION_ERROR"
                and has_issue
            )
            good_status, _h, gbody, gerr = request_json(
                "PATCH",
                join_url(base, f"/api/v1/films/{film_id}/mon-suivi"),
                ctx,
                token=user_token,
                payload={"vu": True, "note": 4},
            )
            good_ok = (
                gerr is None
                and good_status == 200
                and isinstance(gbody, dict)
                and gbody.get("vu") is True
                and gbody.get("note") == 4
            )
        record(
            stats,
            bad_ok,
            "PATCH",
            f"/api/v1/films/{film_id or '?'}/mon-suivi (note)",
            bad_status,
            bad_biz,
            note="requires_vu_true",
            color=color,
        )
        record(
            stats,
            good_ok,
            "PATCH",
            f"/api/v1/films/{film_id or '?'}/mon-suivi",
            good_status,
            note="vu+note",
            color=color,
        )

        # 16. moi suivis / stats / export
        suivis_ok = stats_ok = export_ok = False
        s_status = st_status = e_status = None
        if user_token:
            s_status, _h, sbody, serr = request_json(
                "GET", join_url(base, "/api/v1/moi/suivis"), ctx, token=user_token
            )
            if serr is None and s_status == 200 and isinstance(sbody, dict):
                items = sbody.get("items") or []
                suivis_ok = any(
                    isinstance(it, dict) and it.get("film_id") == film_id
                    for it in items
                )
            st_status, _h, stbody, sterr = request_json(
                "GET",
                join_url(base, "/api/v1/moi/statistiques"),
                ctx,
                token=user_token,
            )
            stats_ok = (
                sterr is None
                and st_status == 200
                and isinstance(stbody, dict)
                and isinstance(stbody.get("films_vus"), int)
                and stbody["films_vus"] >= 1
            )
            e_status, _h, ebody, eerr = request_json(
                "GET", join_url(base, "/api/v1/moi/export"), ctx, token=user_token
            )
            if eerr is None and e_status == 200 and ebody is not None:
                blob = json.dumps(ebody, ensure_ascii=False)
                export_ok = (
                    user_email in blob
                    and '"password_hash"' not in blob
                    and '"totp"' not in blob
                )
        record(
            stats,
            suivis_ok,
            "GET",
            "/api/v1/moi/suivis",
            s_status,
            color=color,
        )
        record(
            stats,
            stats_ok,
            "GET",
            "/api/v1/moi/statistiques",
            st_status,
            color=color,
        )
        record(
            stats,
            export_ok,
            "GET",
            "/api/v1/moi/export",
            e_status,
            note="no secrets",
            color=color,
        )

        # 17. Admin sees private suivi as false
        admin_suivi_ok = False
        a_status = None
        if film_id and admin_token:
            a_status, _h, abody, aerr = request_json(
                "GET",
                join_url(base, f"/api/v1/films/{film_id}"),
                ctx,
                token=admin_token,
            )
            mon = abody.get("mon_suivi") if isinstance(abody, dict) else None
            admin_suivi_ok = (
                aerr is None
                and a_status == 200
                and isinstance(mon, dict)
                and mon.get("vu") is False
            )
        record(
            stats,
            admin_suivi_ok,
            "GET",
            f"/api/v1/films/{film_id or '?'} (admin suivi)",
            a_status,
            note="mon_suivi.vu=false",
            color=color,
        )

        # 18. Change password + re-login
        ch_ok = False
        re_ok = False
        ch_status = re_status = None
        if user_token:
            ch_status, _h, _cb, cerr = request_json(
                "POST",
                join_url(base, "/api/v1/moi/mot-de-passe"),
                ctx,
                token=user_token,
                payload={
                    "ancien_mot_de_passe": user_password,
                    "nouveau_mot_de_passe": user_password_new,
                },
            )
            ch_ok = cerr is None and ch_status == 204
            if ch_ok:
                user_password = user_password_new
            new_token, re_status, _rb, _re_biz = login(
                base, ctx, user_email, user_password
            )
            re_ok = new_token is not None and re_status == 200
            if new_token:
                user_token = new_token
        record(
            stats,
            ch_ok,
            "POST",
            "/api/v1/moi/mot-de-passe",
            ch_status,
            color=color,
        )
        record(
            stats,
            re_ok,
            "POST",
            "/api/v1/auth/login (user new pwd)",
            re_status,
            color=color,
        )

        # 19. Admin stats + audit journal
        status, _h, body, err = request_json(
            "GET",
            join_url(base, "/api/v1/admin/statistiques"),
            ctx,
            token=admin_token,
        )
        record(
            stats,
            err is None and status == 200,
            "GET",
            "/api/v1/admin/statistiques",
            status,
            color=color,
        )
        jq = urllib.parse.urlencode({"evenement": "user_create"})
        status, _h, body, err = request_json(
            "GET",
            join_url(base, f"/api/v1/admin/journal?{jq}"),
            ctx,
            token=admin_token,
        )
        journal_ok = False
        if err is None and status == 200 and isinstance(body, dict):
            for item in body.get("items") or []:
                if not isinstance(item, dict):
                    continue
                cible = item.get("cible") or {}
                if isinstance(cible, dict) and cible.get("email") == user_email:
                    journal_ok = True
                    break
        record(
            stats,
            journal_ok,
            "GET",
            "/api/v1/admin/journal?evenement=user_create",
            status,
            note="cible.email match" if journal_ok else "email not in journal",
            color=color,
        )

        # 20. Optional TMDB
        if args.tmdb:
            tq = urllib.parse.urlencode({"q": "Inception"})
            status, _h, body, err = request_json(
                "GET",
                join_url(base, f"/api/v1/tmdb/recherche?{tq}"),
                ctx,
                token=admin_token,
            )
            if status == 503:
                record(
                    stats,
                    False,
                    "GET",
                    "/api/v1/tmdb/recherche?q=Inception",
                    status,
                    error_code(body),
                    note="TMDB indisponible",
                    color=color,
                )
            else:
                tmdb_ok = (
                    err is None
                    and status == 200
                    and isinstance(body, dict)
                    and isinstance(body.get("items"), list)
                    and len(body["items"]) > 0
                )
                record(
                    stats,
                    tmdb_ok,
                    "GET",
                    "/api/v1/tmdb/recherche?q=Inception",
                    status,
                    color=color,
                )

    finally:
        # 21. User self-delete (best effort — recover a session if needed)
        del_user_ok = False
        reuse_ok = False
        du_status = ru_status = None
        if user_token is None and user_created:
            recovered, _, _, _ = login(base, ctx, user_email, user_password)
            if recovered:
                user_token = recovered
        if user_token:
            du_status, _h, _db, derr = request_json(
                "DELETE",
                join_url(base, "/api/v1/moi"),
                ctx,
                token=user_token,
                payload={"mot_de_passe": user_password},
            )
            del_user_ok = derr is None and du_status == 204
            ru_status, _h, rbody, rerr = request_json(
                "GET",
                join_url(base, "/api/v1/auth/me"),
                ctx,
                token=user_token,
            )
            rbiz = error_code(rbody)
            reuse_ok = (
                rerr is None and ru_status == 401 and rbiz == "UNAUTHORIZED"
            )
        record(
            stats,
            del_user_ok,
            "DELETE",
            "/api/v1/moi",
            du_status,
            color=color,
        )
        record(
            stats,
            reuse_ok,
            "GET",
            "/api/v1/auth/me (deleted user token)",
            ru_status,
            color=color,
        )

        # 22. Admin delete film
        df_ok = False
        miss_ok = False
        df_status = miss_status = None
        if admin_token and film_id:
            df_status, _h, _db, derr = request_json(
                "DELETE",
                join_url(base, f"/api/v1/films/{film_id}"),
                ctx,
                token=admin_token,
            )
            df_ok = derr is None and df_status == 204
            miss_status, _h, mbody, merr = request_json(
                "GET",
                join_url(base, f"/api/v1/films/{film_id}"),
                ctx,
                token=admin_token,
            )
            mbiz = error_code(mbody)
            miss_ok = merr is None and miss_status == 404 and mbiz == "NOT_FOUND"
        record(
            stats,
            df_ok,
            "DELETE",
            f"/api/v1/films/{film_id or '?'}",
            df_status,
            color=color,
        )
        record(
            stats,
            miss_ok,
            "GET",
            f"/api/v1/films/{film_id or '?'} (gone)",
            miss_status,
            color=color,
        )

        # 23. Admin logout
        lo_ok = False
        dead_ok = False
        lo_status = dead_status = None
        if admin_token:
            lo_status, _h, _lb, lerr = request_json(
                "POST",
                join_url(base, "/api/v1/auth/logout"),
                ctx,
                token=admin_token,
            )
            lo_ok = lerr is None and lo_status == 204
            dead_status, _h, dbody, derr = request_json(
                "GET",
                join_url(base, "/api/v1/auth/me"),
                ctx,
                token=admin_token,
            )
            dbiz = error_code(dbody)
            dead_ok = (
                derr is None and dead_status == 401 and dbiz == "UNAUTHORIZED"
            )
        record(
            stats,
            lo_ok,
            "POST",
            "/api/v1/auth/logout",
            lo_status,
            color=color,
        )
        record(
            stats,
            dead_ok,
            "GET",
            "/api/v1/auth/me (after logout)",
            dead_status,
            color=color,
        )

    total_fail = stats.failed
    total_pass = stats.passed
    print(f"{total_pass} PASS / {total_fail} FAIL")
    return 1 if total_fail else 0


def main(argv: list[str] | None = None) -> int:
    """Entrypoint used by tests and ``python3 scripts/smoke_api.py``."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return run_checks(args)


if __name__ == "__main__":
    raise SystemExit(main())
