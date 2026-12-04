"""Authenticated WSGI API adapter. Requires trusted upstream authentication.
REMOTE_USER must be set by the server, never by a client-supplied header.
"""
import json
import sqlite3
from urllib.parse import parse_qs

def create_app(store, origin):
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
            if method=="GET" and path=="/api/protection/status":
                return reply("200 OK",store.status(user))
            if method=="GET" and path=="/api/protection/history":
                limit=int(parse_qs(env.get("QUERY_STRING","")).get("limit",["100"])[0])
                return reply("200 OK",{"records":store.history(user,limit)})
            if method=="POST" and path in ("/api/protection/assess","/api/protection/pause"):
                if env.get("HTTP_ORIGIN")!=origin:
                    return reply("403 Forbidden",{"error":"origin_rejected"})
                if env.get("CONTENT_TYPE","").split(";")[0].strip()!="application/json":
                    return reply("415 Unsupported Media Type",{"error":"json_required"})
                size=int(env.get("CONTENT_LENGTH","0"))
                if not 0<size<=16384:
                    return reply("400 Bad Request",{"error":"invalid_size"})
                data=json.loads(env["wsgi.input"].read(size))
                if not isinstance(data,dict):
                    raise ValueError("Invalid payload")
                if path.endswith("/assess"):
                    if set(data)-{"answers","urge","custom"}:
                        raise ValueError("Unknown field")
                    return reply("200 OK",store.assess(user,data.get("answers"),data.get("urge"),data.get("custom",[])))
                if set(data)-{"hours","extend"} or type(data.get("extend",False)) is not bool:
                    raise ValueError("Invalid pause")
                store.pause(user,data.get("hours",24),data.get("extend",False))
                return reply("200 OK",store.status(user))
            return reply("404 Not Found",{"error":"not_found"})
        except (ValueError,TypeError,UnicodeError):
            return reply("400 Bad Request",{"error":"invalid_request"})
        except sqlite3.Error:
            return reply("503 Service Unavailable",{"error":"protection_state_unavailable"})
    return app
