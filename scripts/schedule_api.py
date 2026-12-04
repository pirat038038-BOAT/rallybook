"""Mount at /api/schedule in the existing authenticated local application.
No standalone server, login, CORS, or public deployment is provided.
resolve_owner(environ) MUST verify the existing session.
verify_csrf(environ) MUST verify a session-bound CSRF token.
"""
import json
import hashlib
import hmac
import sqlite3
from schedule_store import ConflictError, MAX_BYTES

def make_schedule_api(store, resolve_owner, verify_csrf, scope_secret):
    # Supply a stable, randomly generated secret of at least 32 bytes from
    # private server configuration; never commit it or send it to clients.
    if not isinstance(scope_secret, bytes) or len(scope_secret) < 32:
        raise ValueError('Private scope secret of at least 32 bytes required')
    def app(environ, start_response):
        def reply(status, data):
            body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
            start_response(status, [
                ("Content-Type", "application/json; charset=utf-8"),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ])
            return [body]
        if environ.get("PATH_INFO") not in ("", "/", "/api/schedule"):
            return reply("404 Not Found", {"error": "not_found"})
        try:
            owner = resolve_owner(environ)
            if not isinstance(owner, str) or not owner.strip() or len(owner) > 200:
                return reply("401 Unauthorized", {"error": "authentication_required"})
            scope = hmac.new(scope_secret, b"rallybook-schedule-v1:" + owner.encode("utf-8"), hashlib.sha256).hexdigest()
            method = environ.get("REQUEST_METHOD", "")
            if method == "GET":
                return reply("200 OK", {**store.load(owner), "scope": scope})
            if method != "PUT":
                return reply("405 Method Not Allowed", {"error": "method_not_allowed"})
            if not verify_csrf(environ):
                return reply("403 Forbidden", {"error": "csrf_failed"})
            if environ.get("CONTENT_TYPE", "").split(";")[0].strip().lower() != "application/json":
                return reply("415 Unsupported Media Type", {"error": "json_required"})
            try:
                size = int(environ.get("CONTENT_LENGTH", ""))
            except (TypeError, ValueError):
                return reply("411 Length Required", {"error": "length_required"})
            if size < 1 or size > MAX_BYTES + 1024:
                return reply("413 Payload Too Large", {"error": "size_limit"})
            raw = environ["wsgi.input"].read(size)
            if len(raw) != size:
                return reply("400 Bad Request", {"error": "incomplete_body"})
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict) or set(data) != {"revision", "payload"}:
                return reply("400 Bad Request", {"error": "invalid_envelope"})
            supplied = environ.get("HTTP_X_SCHEDULE_SCOPE", "")
            if not isinstance(supplied, str) or not supplied.isascii() or not hmac.compare_digest(supplied, scope):
                return reply("403 Forbidden", {"error": "workspace_scope_mismatch"})
            revision = store.save(owner, data["payload"], data["revision"])
            return reply("200 OK", {"revision": revision, "scope": scope})
        except ConflictError:
            return reply("409 Conflict", {"error": "revision_conflict"})
        except (ValueError, TypeError, UnicodeError, RecursionError):
            return reply("400 Bad Request", {"error": "invalid_data"})
        except sqlite3.Error:
            return reply("503 Service Unavailable", {"error": "storage_unavailable"})
    return app
