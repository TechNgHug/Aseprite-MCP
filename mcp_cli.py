"""Local launch settings; credentials stay in the environment, never in arguments."""

import argparse
import hmac
import json
import os
from pathlib import Path

from aseprite_runner import resolve_aseprite_path

BASE_DIR = Path(__file__).resolve().parent


class BearerAuth:
    def __init__(self, app, token: str):
        self.app = app
        self.token = token.encode("utf-8")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            supplied = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(supplied, b"Bearer " + self.token):
                from starlette.responses import JSONResponse
                response = JSONResponse({"error": "Unauthorized"}, status_code=401,
                                        headers={"WWW-Authenticate": "Bearer"})
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def main(server=None, argv=None):
    parser = argparse.ArgumentParser(description="Aseprite MCP: fixed-version stdio or local Streamable HTTP")
    parser.add_argument("--profile", choices=["old", "new"])
    parser.add_argument("--profiles-file", type=Path, default=BASE_DIR / "config" / "aseprite-profiles.json")
    parser.add_argument("--aseprite-path", help="Explicit executable, overrides the selected profile")
    parser.add_argument("--workspace", help="Restrict all sprite paths to this directory")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--studio", action="store_true", help="Serve the standalone Studio at /studio")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if args.studio and args.transport != "streamable-http":
        parser.error("--studio requires --transport streamable-http")
    try:
        selected = args.aseprite_path
        if args.profile:
            profiles = json.loads(args.profiles_file.read_text(encoding="utf-8"))
            selected = selected or profiles[args.profile]
            os.environ["ASEPRITE_MCP_PROFILE"] = args.profile
        os.environ["ASEPRITE_PATH"] = str(resolve_aseprite_path(selected).resolve())
        root = args.workspace or os.environ.get("ASEPRITE_MCP_WORKSPACE")
        if root:
            root_path = Path(root).expanduser().resolve()
            root_path.mkdir(parents=True, exist_ok=True)
            os.environ["ASEPRITE_MCP_WORKSPACE"] = str(root_path)
        token = os.environ.get("ASEPRITE_MCP_TOKEN", "")
        if args.transport == "streamable-http" and (not root or not token.strip()):
            parser.error("HTTP requires --workspace and ASEPRITE_MCP_TOKEN in the environment")
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.error(str(exc))

    if server is None:
        from server import mcp as server
    if args.transport == "stdio":
        server.run()
    else:
        import uvicorn
        app = server.streamable_http_app(json_response=True, stateless_http=True)
        application = BearerAuth(app, token)
        if args.studio:
            from starlette.applications import Starlette
            from starlette.middleware.trustedhost import TrustedHostMiddleware
            from starlette.responses import FileResponse, PlainTextResponse
            from starlette.routing import Mount, Route

            bundle = BASE_DIR / "ui" / "dist" / "studio.html"

            async def studio_page(request):
                if not bundle.is_file():
                    return PlainTextResponse("Build the Studio with npm ci and npm run build in ui/.", status_code=503)
                return FileResponse(bundle, media_type="text/html", headers={
                    "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                    "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; "
                    "style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; "
                    "base-uri 'none'; form-action 'none'",
                })

            # Reuse MCP's lifespan and mount its authenticated endpoint at the same origin.
            studio = Starlette(
                routes=[Route("/studio", studio_page), Mount("/", app=application)],
                lifespan=app.router.lifespan_context,
            )
            application = TrustedHostMiddleware(studio, allowed_hosts=["127.0.0.1", "localhost"])
        uvicorn.run(application, host="127.0.0.1", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
