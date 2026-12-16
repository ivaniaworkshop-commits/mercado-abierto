"""Local TLS fixture server; only disposable PostgreSQL, no provider."""
import os
import socket
import sys
import json
from pathlib import Path
import uvicorn
from h00_smoke_app import make_smoke_app

def main():
    if os.environ.get("H00_PG_TEST") != "1" or len(sys.argv) != 5:
        raise RuntimeError("explicit fixture only")
    schema, ready, cert, key = sys.argv[1:]
    app, _, close = make_smoke_app(enable_checkout=True, pg_test=True, resume_schema=schema)
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen(128)
            port = sock.getsockname()[1]
            ready = Path(ready)
            tmp = ready.with_suffix(".tmp")
            tmp.write_text(json.dumps({"pid":os.getpid(),"port":port,"schema":schema}))
            tmp.replace(ready)
            uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port,
                ssl_certfile=cert, ssl_keyfile=key, access_log=False,
                log_level="info", lifespan="off", timeout_graceful_shutdown=5)).run(sockets=[sock])
    finally:
        close()

if __name__ == "__main__":
    main()
