import html

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging


def _render_auth_test_page(google_client_id: str, api_prefix: str) -> str:
    safe_client_id = html.escape(google_client_id, quote=True)
    safe_prefix = html.escape(api_prefix, quote=True)
    warning = (
        ""
        if google_client_id
        else '<p style="color:#b91c1c;font-weight:600;">GOOGLE_CLIENT_ID is empty in .env — set it and restart uvicorn.</p>'
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Kanasu — Local Google Auth Test</title>
  <script src="https://accounts.google.com/gsi/client" async defer></script>
  <style>
    body {{ font-family: system-ui, sans-serif; max-width: 720px; margin: 40px auto; padding: 0 16px; color: #111827; }}
    pre {{ background: #f3f4f6; padding: 12px; border-radius: 8px; overflow-x: auto; }}
    button {{ padding: 8px 14px; border-radius: 6px; border: 1px solid #d1d5db; cursor: pointer; margin-right: 8px; }}
    .status {{ font-weight: 600; margin-top: 16px; }}
  </style>
</head>
<body>
  <h2>Kanasu — Local Google Sign-In Test (Dev Only)</h2>
  <p>Make sure <code>http://localhost:8000</code> is added under <strong>Authorized JavaScript origins</strong> on your Web OAuth Client ID in Google Cloud Console.</p>
  {warning}
  <div id="g_id_onload"
       data-client_id="{safe_client_id}"
       data-callback="handleCredentialResponse"
       data-auto_prompt="false">
  </div>
  <div class="g_id_signin" data-type="standard" data-size="large" data-theme="outline"></div>

  <div class="status" id="login-status">Waiting for Google Sign-In...</div>
  <pre id="login-output"></pre>

  <div style="margin-top: 12px;">
    <button id="copy-btn" disabled onclick="copyToken()">Copy Bearer Token for /docs</button>
    <button id="me-btn" disabled onclick="callMe()">Test GET {safe_prefix}/me</button>
  </div>
  <pre id="me-output"></pre>

  <script>
    let latestToken = "";
    const apiPrefix = "{safe_prefix}";

    async function handleCredentialResponse(response) {{
      document.getElementById("login-status").textContent = "Calling POST " + apiPrefix + "/auth/google ...";
      document.getElementById("me-output").textContent = "";
      try {{
        const res = await fetch(apiPrefix + "/auth/google", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{ id_token: response.credential }})
        }});
        const data = await res.json();
        document.getElementById("login-status").textContent = "POST " + apiPrefix + "/auth/google -> HTTP " + res.status;
        document.getElementById("login-output").textContent = JSON.stringify(data, null, 2);
        if (res.ok && data.access_token) {{
          latestToken = data.access_token;
          document.getElementById("copy-btn").disabled = false;
          document.getElementById("me-btn").disabled = false;
        }} else {{
          latestToken = "";
          document.getElementById("copy-btn").disabled = true;
          document.getElementById("me-btn").disabled = true;
        }}
      }} catch (err) {{
        document.getElementById("login-status").textContent = "Request failed";
        document.getElementById("login-output").textContent = String(err);
      }}
    }}

    async function copyToken() {{
      if (!latestToken) return;
      await navigator.clipboard.writeText(latestToken);
      document.getElementById("copy-btn").textContent = "Copied!";
      setTimeout(() => {{ document.getElementById("copy-btn").textContent = "Copy Bearer Token for /docs"; }}, 1500);
    }}

    async function callMe() {{
      if (!latestToken) return;
      const res = await fetch(apiPrefix + "/me", {{
        headers: {{ "Authorization": "Bearer " + latestToken }}
      }});
      const data = await res.json();
      document.getElementById("me-output").textContent = "GET " + apiPrefix + "/me -> HTTP " + res.status + "\\n" + JSON.stringify(data, null, 2);
    }}
  </script>
</body>
</html>
"""


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    if settings.app_env == "production" and (
        len(settings.secret_key) < 32 or "change-me" in settings.secret_key
    ):
        raise RuntimeError(
            "SECRET_KEY must be at least 32 characters and not a default placeholder in production."
        )
    configure_logging(debug=settings.debug)

    docs_url = None if settings.app_env == "production" else "/docs"
    redoc_url = None if settings.app_env == "production" else "/redoc"
    openapi_url = None if settings.app_env == "production" else "/openapi.json"

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )
    application.include_router(api_router, prefix=settings.api_v1_prefix)

    if settings.app_env != "production":
        @application.get("/auth-test", response_class=HTMLResponse, include_in_schema=False)
        def auth_test_page() -> HTMLResponse:
            cfg = get_settings()
            return HTMLResponse(
                content=_render_auth_test_page(cfg.google_client_id, cfg.api_v1_prefix)
            )

    return application


app = create_app()
