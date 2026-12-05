"""Authenticated WSGI API adapter. Requires trusted upstream authentication.
REMOTE_USER must be set by the server, never by a client-supplied header.
"""
import json
import sqlite3
from .store import RevisionConflict
from urllib.parse import parse_qs

def create_app(store, origin, *, backup_catalog=None, schedule_monitor=None, admin_users=()):
    if isinstance(admin_users,str):
        raise ValueError('Use an explicit collection of authenticated admin identities')
    admins=frozenset(admin_users)
    if any(not isinstance(u,str) or not u.strip() or len(u)>200 for u in admins):
        raise ValueError('Invalid admin identity')
    if not origin.startswith("https://"):
        raise ValueError("Configure an explicit HTTPS origin")
    def app(env, start_response):
        def reply(code, data):
            payload=json.dumps(data).encode("utf-8")
            start_response(code,[("Content-Type","application/json"),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff"),("Content-Length",str(len(payload)))])
            return [payload]
        user=env.get("REMOTE_USER")
        if not isinstance(user,str) or not user.strip() or len(user)>200:
            return reply("401 Unauthorized",{"error":"authentication_required"})
        method=env.get("REQUEST_METHOD")
        path=env.get("PATH_INFO")
        try:
            if path in ("/api/protection/admin/backup-plan","/api/protection/admin/backup-interrupted"):
                if schedule_monitor is None:
                    return reply("404 Not Found",{"error":"not_found"})
                if user not in admins:
                    return reply("403 Forbidden",{"error":"admin_required"})
                if method!="GET":
                    return reply("405 Method Not Allowed",{"error":"read_only"})
                query=parse_qs(env.get("QUERY_STRING",""),keep_blank_values=True)
                if path.endswith("/backup-plan"):
                    if set(query)!={"start","end"} or any(len(v)!=1 for v in query.values()):
                        raise ValueError("Invalid schedule query")
                    return reply("200 OK",schedule_monitor.plan_actual(query["start"][0],query["end"][0]))
                if set(query)-{"stale_hours"} or any(len(v)!=1 for v in query.values()):
                    raise ValueError("Invalid interrupted query")
                hours=int(query.get("stale_hours",["24"])[0])
                rows=schedule_monitor.review_interrupted(stale_hours=hours)
                return reply("200 OK",{"stale_hours":hours,"records":rows,"returned_count":len(rows),"limit":1000})
            if path in ("/api/protection/admin/backup-summary","/api/protection/admin/backup-series"):
                if backup_catalog is None:
                    return reply("404 Not Found",{"error":"not_found"})
                if user not in admins:
                    return reply("403 Forbidden",{"error":"admin_required"})
                if method!="GET":
                    return reply("405 Method Not Allowed",{"error":"read_only"})
                query=parse_qs(env.get("QUERY_STRING",""),keep_blank_values=True)
                if path.endswith("/backup-series"):
                    if set(query)-{"start","end","period","kind"} or any(len(v)!=1 for v in query.values()):
                        raise ValueError("Invalid analytics query")
                    return reply("200 OK",backup_catalog.monitoring_series(
                        query.get("start",[""])[0],query.get("end",[""])[0],
                        query.get("period",["daily"])[0],query.get("kind",["all"])[0]))
                if set(query)-{"stale_hours"} or any(len(v)!=1 for v in query.values()):
                    raise ValueError("Invalid monitoring query")
                return reply("200 OK",backup_catalog.monitoring_summary(int(query.get("stale_hours",["24"])[0])))
            if method=="GET" and path=="/api/protection/status":
                return reply("200 OK",store.status(user))
            if method=="GET" and path=="/api/protection/history":
                limit=int(parse_qs(env.get("QUERY_STRING","")).get("limit",["100"])[0])
                return reply("200 OK",{"records":store.history(user,limit)})
            if method=="GET" and path=="/api/protection/commitments":
                query=parse_qs(env.get("QUERY_STRING",""))
                return reply("200 OK",{"records":store.commitment_history(user,query.get("start",[""])[0],query.get("end",[""])[0])})
            if method=="GET" and path=="/api/protection/daily":
                query=parse_qs(env.get("QUERY_STRING",""))
                return reply("200 OK",{"records":store.daily_history(user,query.get("start",[""])[0],query.get("end",[""])[0])})
            if method=="GET" and path=="/api/protection/notes":
                section=parse_qs(env.get("QUERY_STRING","")).get("section",[""])[0]
                return reply("200 OK",store.read_notes(user,section))
            if method=="POST" and path in ("/api/protection/assess","/api/protection/pause","/api/protection/notes","/api/protection/daily","/api/protection/commitments"):
                if env.get("HTTP_ORIGIN")!=origin:
                    return reply("403 Forbidden",{"error":"origin_rejected"})
                if env.get("CONTENT_TYPE","").split(";")[0].strip()!="application/json":
                    return reply("415 Unsupported Media Type",{"error":"json_required"})
                size=int(env.get("CONTENT_LENGTH","0"))
                if not 0<size<=65536:
                    return reply("400 Bad Request",{"error":"invalid_size"})
                data=json.loads(env["wsgi.input"].read(size))
                if not isinstance(data,dict):
                    raise ValueError("Invalid payload")
                if path.endswith("/commitments"):
                    if set(data)!={"record","revision"}:
                        raise ValueError("Invalid commitment request")
                    return reply("200 OK",store.save_commitment(user,data["record"],data["revision"]))
                if path.endswith("/daily"):
                    if set(data)!={"record","revision"}:
                        raise ValueError("Invalid daily request")
                    return reply("200 OK",store.save_daily(user,data["record"],data["revision"]))
                if path.endswith("/notes"):
                    if set(data)!={"section","text","revision"} or not isinstance(data["section"],str):
                        raise ValueError("Invalid notes")
                    return reply("200 OK",store.write_notes(user,data["section"],data["text"],data["revision"]))
                if path.endswith("/assess"):
                    if set(data)-{"answers","urge","custom","factor_ids"}:
                        raise ValueError("Unknown field")
                    return reply("200 OK",store.assess(user,data.get("answers"),data.get("urge"),data.get("custom",[]),data.get("factor_ids",[])))
                if set(data)-{"hours","extend"} or type(data.get("extend",False)) is not bool:
                    raise ValueError("Invalid pause")
                store.pause(user,data.get("hours",24),data.get("extend",False))
                return reply("200 OK",store.status(user))
            return reply("404 Not Found",{"error":"not_found"})
        except (ValueError,TypeError,UnicodeError):
            return reply("400 Bad Request",{"error":"invalid_request"})
        except RevisionConflict:
            return reply("409 Conflict",{"error":"revision_conflict"})
        except sqlite3.Error:
            return reply("503 Service Unavailable",{"error":"protection_state_unavailable"})
    return app
