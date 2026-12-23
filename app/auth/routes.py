"""Preview sign-in page and authenticated identity endpoint."""

import json

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import HTMLResponse

from app.auth.neon import AuthenticatedUser, get_current_user
from app.core.config import settings

router = APIRouter(tags=["Authentication"])

_AUTH_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#101827">
  <title>Argentai | Sign in</title>
  <style>
    :root { color-scheme: dark; font-family: Inter, system-ui, sans-serif; }
    * { box-sizing: border-box; }
    body { margin: 0; min-height: 100vh; display: grid; place-items: center;
      padding: 24px; background: radial-gradient(circle at top, #1d3554, #101827 55%); }
    main { width: min(100%, 420px); padding: 32px; border: 1px solid #34445b;
      border-radius: 18px; background: #172235; box-shadow: 0 24px 80px #0006; }
    h1 { margin: 0 0 8px; letter-spacing: .04em; }
    .muted { color: #aab8ca; line-height: 1.5; }
    label { display: block; margin: 18px 0 7px; color: #dce6f3; font-size: 14px; }
    input { width: 100%; padding: 13px; border: 1px solid #45566e; border-radius: 9px;
      background: #101827; color: #fff; font: inherit; }
    button { width: 100%; margin-top: 20px; padding: 13px; border: 0;
      border-radius: 9px; background: #79b8ff; color: #101827; font-weight: 700;
      font-size: 15px; cursor: pointer; }
    button:disabled { opacity: .55; cursor: wait; }
    .switch { margin-top: 18px; text-align: center; color: #b8c7d9; font-size: 14px; }
    .switch button { width: auto; margin: 0; padding: 0; background: none; color: #91c5ff; }
    #message { min-height: 24px; margin-top: 16px; font-size: 14px; overflow-wrap: anywhere; }
    .error { color: #ff9b9b; } .success { color: #8de0b0; }
    #session { display: none; }
    .small { font-size: 12px; margin-top: 22px; }
  </style>
</head>
<body>
<main>
  <h1>ARGENTAI</h1>
  <p class="muted">Evidence first. No-trade is always an option.</p>
  <section id="form-panel">
    <h2 id="form-title">Sign in</h2>
    <form id="auth-form">
      <div id="name-field" hidden>
        <label for="name">Your name</label>
        <input id="name" name="name" autocomplete="name">
      </div>
      <label for="email">Email</label>
      <input id="email" name="email" type="email" autocomplete="email" required>
      <label for="password">Password</label>
      <input id="password" name="password" type="password"
        autocomplete="current-password" minlength="8" required>
      <button id="submit" type="submit">Sign in</button>
    </form>
    <div class="switch">
      <span id="switch-copy">New to Argentai?</span>
      <button id="switch-mode" type="button">Create account</button>
    </div>
  </section>
  <section id="session">
    <h2>You're signed in</h2>
    <p class="muted" id="identity"></p>
    <p class="success" id="backend-check">Checking Argentai identity endpoint…</p>
    <button id="sign-out" type="button">Sign out</button>
  </section>
  <p id="message" role="status" aria-live="polite"></p>
  <p class="muted small">Preview environment. Signing in does not authorize or execute trades.</p>
</main>
<script type="module">
  import { createAuthClient } from "https://esm.sh/@neon/auth@0.8.1";
  const authUrl = __AUTH_BASE_URL__;
  const authClient = createAuthClient(authUrl);
  const form = document.querySelector("#auth-form");
  const formPanel = document.querySelector("#form-panel");
  const sessionPanel = document.querySelector("#session");
  const message = document.querySelector("#message");
  const submit = document.querySelector("#submit");
  let mode = "sign-in";

  function showMessage(text, kind = "error") {
    message.textContent = text;
    message.className = kind;
  }
  function setMode(nextMode) {
    mode = nextMode;
    const signingUp = mode === "sign-up";
    document.querySelector("#form-title").textContent = signingUp ? "Create account" : "Sign in";
    document.querySelector("#name-field").hidden = !signingUp;
    document.querySelector("#password").autocomplete = signingUp\n      ? "new-password"\n      : "current-password";
    submit.textContent = signingUp ? "Create account" : "Sign in";
    document.querySelector("#switch-copy").textContent = signingUp\n      ? "Already registered?"\n      : "New to Argentai?";
    document.querySelector("#switch-mode").textContent = signingUp ? "Sign in" : "Create account";
    showMessage("");
  }
  document.querySelector("#switch-mode").addEventListener("click", () => {
    setMode(mode === "sign-in" ? "sign-up" : "sign-in");
  });

  async function showSignedInUser() {
    const sessionResult = await authClient.getSession();
    const user = sessionResult?.data?.user;
    if (!user) return false;

    formPanel.style.display = "none";
    sessionPanel.style.display = "block";
    document.querySelector("#identity").textContent =\n      user.email || user.name || "Authenticated user";

    const tokenResult = await authClient.token();
    const token = tokenResult?.data?.token;
    if (!token) throw new Error("Neon Auth did not return an access token.");

    const response = await fetch("/api/v1/auth/me", {
      headers: { Authorization: `Bearer ${token}` }
    });
    if (!response.ok) {\n      throw new Error(\n        "Argentai could not verify this session (HTTP " + response.status + ")."\n      );\n    }
    const identity = await response.json();
    document.querySelector("#backend-check").textContent =
      "Argentai verified your identity: " + identity.id;
    return true;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    submit.disabled = true;
    showMessage("Working…", "success");
    const email = document.querySelector("#email").value.trim();
    const password = document.querySelector("#password").value;
    try {
      if (mode === "sign-up") {
        const name = document.querySelector("#name").value.trim();
        if (!name) throw new Error("Please enter your name.");
        await authClient.signUp.email({ email, password, name });
      } else {
        await authClient.signIn.email({ email, password });
      }
      await showSignedInUser();
      showMessage("Authentication successful.", "success");
    } catch (error) {
      showMessage(error?.message || "Authentication failed. Please try again.");
    } finally {
      submit.disabled = false;
    }
  });

  document.querySelector("#sign-out").addEventListener("click", async () => {
    try {
      await authClient.signOut();
      sessionPanel.style.display = "none";
      formPanel.style.display = "block";
      form.reset();
      setMode("sign-in");
      showMessage("Signed out.", "success");
    } catch (error) {
      showMessage(error?.message || "Could not sign out.");
    }
  });

  try {
    await showSignedInUser();
  } catch (error) {
    showMessage(error?.message || "Could not restore the session.");
  }
</script>
</body>
</html>
"""


@router.get("/auth", response_class=HTMLResponse, include_in_schema=False)
async def auth_page() -> HTMLResponse:
    """Serve the lightweight Neon Auth page when this branch is configured."""
    auth_url = settings.neon_auth_base_url.strip()
    if not auth_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Neon Auth is not configured for this environment.",
        )

    page = _AUTH_PAGE.replace("__AUTH_BASE_URL__", json.dumps(auth_url))
    return HTMLResponse(
        content=page,
        headers={"Cache-Control": "no-store"},
    )


@router.get("/api/v1/auth/me", tags=["Authentication"])
async def current_identity(
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, str | None]:
    """Return the identity represented by a verified Neon Auth token."""
    return {"id": user.id, "email": user.email}
