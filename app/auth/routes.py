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
  <meta name="theme-color" content="#080d18">
  <meta name="description" content="Argentai — evidence-led market intelligence.">
  <title>Argentai | Secure access</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <style>
    :root {
      color-scheme: dark;
      font-family: "Manrope", Inter, system-ui, sans-serif;
      background: #080d18;
      color: #edf3ff;
      font-synthesis: none;
      text-rendering: optimizeLegibility;
      --muted: #8492a9;
      --line: rgba(150, 174, 211, .15);
      --cyan: #70e1dc;
      --blue: #79aaff;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; min-height: 100vh; overflow-x: hidden;
      background:
        radial-gradient(ellipse at 16% 18%, rgba(39, 100, 142, .22), transparent 42%),
        radial-gradient(ellipse at 88% 82%, rgba(35, 76, 130, .16), transparent 38%),
        #080d18;
    }
    body::before {
      content: ""; position: fixed; inset: 0; pointer-events: none; opacity: .2;
      background-image: linear-gradient(rgba(127, 157, 197, .08) 1px, transparent 1px),
        linear-gradient(90deg, rgba(127, 157, 197, .08) 1px, transparent 1px);
      background-size: 54px 54px;
      mask-image: linear-gradient(to bottom, black, transparent 90%);
    }
    .shell { position: relative; width: min(1120px, calc(100% - 48px)); min-height: 100vh;
      margin: auto; display: grid; grid-template-columns: 1.05fr .95fr; align-items: center; gap: 76px; padding: 54px 0; }
    .brand { align-self: stretch; display: flex; flex-direction: column; justify-content: space-between; padding: 18px 0 8px; }
    .brand-top { display: flex; align-items: center; gap: 13px; }
    .mark { width: 42px; height: 42px; display: grid; place-items: center; border: 1px solid rgba(112,225,220,.55);
      border-radius: 13px; color: var(--cyan); background: rgba(112,225,220,.07); box-shadow: 0 0 32px rgba(112,225,220,.1); }
    .mark svg { width: 23px; height: 23px; }
    .wordmark { font-size: 15px; font-weight: 800; letter-spacing: .2em; }
    .eyebrow { color: var(--cyan); font: 500 10px "DM Mono", monospace; letter-spacing: .2em; text-transform: uppercase; }
    .hero { max-width: 520px; margin: 76px 0 60px; }
    .hero h1 { margin: 18px 0 20px; font-size: clamp(42px, 5vw, 66px); line-height: 1.04; letter-spacing: -.065em; font-weight: 700; }
    .hero h1 span { color: var(--cyan); }
    .hero-copy { max-width: 420px; color: #9baac0; font-size: 16px; line-height: 1.85; }
    .signal-line { display: flex; align-items: center; gap: 12px; margin-top: 34px; color: #c4d0e2; font: 11px "DM Mono", monospace; letter-spacing: .08em; }
    .signal-line::before { content: ""; width: 34px; height: 1px; background: var(--cyan); box-shadow: 0 0 12px var(--cyan); }
    .brand-bottom { display: flex; gap: 26px; flex-wrap: wrap; color: #718098; font: 10px "DM Mono", monospace; letter-spacing: .1em; text-transform: uppercase; }
    .brand-bottom span::before { content: "◆"; color: var(--cyan); font-size: 7px; margin-right: 8px; vertical-align: 1px; }
    .auth-wrap { width: 100%; max-width: 460px; justify-self: end; }
    .auth-card { position: relative; overflow: hidden; padding: 38px; border: 1px solid rgba(153,179,219,.2);
      border-radius: 22px; background: linear-gradient(145deg, rgba(23,35,55,.96), rgba(12,20,34,.97));
      box-shadow: 0 30px 100px rgba(0,0,0,.38), inset 0 1px rgba(255,255,255,.04); }
    .auth-card::before { content: ""; position: absolute; top: 0; left: 38px; right: 38px; height: 1px;
      background: linear-gradient(90deg, transparent, var(--cyan), transparent); opacity: .7; }
    .card-meta { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 34px; }
    .secure { color: #8b9bb3; font: 10px "DM Mono", monospace; letter-spacing: .12em; text-transform: uppercase; }
    .secure::before { content: "●"; color: var(--cyan); margin-right: 8px; font-size: 8px; }
    .card-index { color: #52627b; font: 10px "DM Mono", monospace; }
    h2 { margin: 0 0 9px; font-size: 27px; letter-spacing: -.04em; }
    .intro { margin: 0 0 28px; color: var(--muted); font-size: 13px; line-height: 1.7; }
    label { display: block; margin: 19px 0 8px; color: #c7d3e5; font-size: 12px; font-weight: 600; }
    input { width: 100%; height: 50px; padding: 0 15px; border: 1px solid #33445f; border-radius: 10px;
      outline: none; background: rgba(5,11,21,.55); color: #f2f6ff; font: 14px "Manrope", sans-serif;
      transition: border-color .2s, box-shadow .2s; }
    input::placeholder { color: #5e6d83; }
    input:focus { border-color: var(--cyan); box-shadow: 0 0 0 3px rgba(112,225,220,.1); }
    button { font: inherit; cursor: pointer; }
    .primary { width: 100%; min-height: 51px; margin-top: 26px; border: 0; border-radius: 10px;
      background: linear-gradient(105deg, #70e1dc, #83b8ff); color: #07111e; font-size: 13px; font-weight: 800;
      box-shadow: 0 8px 26px rgba(92,184,207,.17); transition: transform .2s, filter .2s; }
    .primary:hover { transform: translateY(-1px); filter: brightness(1.06); }
    button:disabled { opacity: .55; cursor: wait; transform: none; }
    .switch { margin-top: 23px; text-align: center; color: #8796ad; font-size: 12px; }
    .switch button { padding: 0 0 2px; border: 0; background: none; color: var(--cyan); font-weight: 700; }
    #message { min-height: 22px; margin: 17px 0 0; font-size: 12px; line-height: 1.6; overflow-wrap: anywhere; }
    .error { color: #ff9b9b; } .success { color: #86e5c2; }
    #session { display: none; }
    .identity-panel { margin: 22px 0; padding: 15px; border: 1px solid var(--line); border-radius: 10px; color: #b9c7db; font-size: 13px; overflow-wrap: anywhere; }
    .small { margin: 22px 0 0; color: #718098; font-size: 10px; line-height: 1.7; text-align: center; }
    .small strong { color: #aab8cc; font-weight: 600; }
    @media (max-width: 820px) {
      .shell { width: min(100% - 36px, 520px); display: flex; flex-direction: column; justify-content: center; gap: 34px; padding: 30px 0; }
      .brand { width: 100%; padding: 0; }
      .hero { margin: 34px 0 0; }
      .hero h1 { font-size: clamp(38px, 10vw, 54px); }
      .hero-copy { font-size: 14px; }
      .signal-line { margin-top: 20px; }
      .brand-bottom { display: none; }
      .auth-wrap { max-width: none; }
    }
    @media (max-width: 480px) {
      .shell { width: min(100% - 28px, 420px); gap: 25px; padding: 22px 0 30px; }
      .mark { width: 36px; height: 36px; border-radius: 11px; }
      .wordmark { font-size: 13px; }
      .hero { margin-top: 26px; }
      .hero h1 { margin: 12px 0; font-size: 39px; }
      .hero-copy { font-size: 13px; line-height: 1.65; }
      .signal-line { margin-top: 16px; font-size: 9px; }
      .auth-card { padding: 26px 22px; border-radius: 17px; }
      .card-meta { margin-bottom: 26px; }
      h2 { font-size: 24px; }
    }
    @media (prefers-reduced-motion: reduce) { *, *::before, *::after { transition: none !important; } }
  </style>
</head>
<body>
<div class="shell">
  <section class="brand" aria-label="Argentai">
    <div class="brand-top">
      <div class="mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6">
          <path d="M12 2.8 21 8v8l-9 5.2L3 16V8l9-5.2Z"/>
          <path d="m8 12 2.5 2.5L16.5 8"/>
        </svg>
      </div>
      <div class="wordmark">ARGENTAI</div>
    </div>
    <div class="hero">
      <div class="eyebrow">Market intelligence system</div>
      <h1>Think clearly.<br><span>Trade deliberately.</span></h1>
      <p class="hero-copy">A disciplined intelligence layer for the markets. Evidence-led analysis, independent strategy horizons, and human authority at every decision.</p>
      <div class="signal-line">EVIDENCE FIRST · NO-TRADE IS ALWAYS AN OPTION</div>
    </div>
    <div class="brand-bottom"><span>Human approval required</span><span>Execution disabled</span><span>Preview environment</span></div>
  </section>

  <main class="auth-wrap">
    <div class="auth-card">
      <div class="card-meta"><span class="secure">Secure access</span><span class="card-index">SYSTEM / 01</span></div>
      <section id="form-panel">
        <h2 id="form-title">Welcome back.</h2>
        <p class="intro" id="form-intro">Sign in to continue to your Argentai workspace.</p>
        <form id="auth-form">
          <div id="name-field" hidden>
            <label for="name">FULL NAME</label>
            <input id="name" name="name" autocomplete="name" placeholder="Your name">
          </div>
          <label for="email">EMAIL ADDRESS</label>
          <input id="email" name="email" type="email" autocomplete="email" placeholder="you@example.com" required>
          <label for="password">PASSWORD</label>
          <input id="password" name="password" type="password" autocomplete="current-password" placeholder="Enter your password" minlength="8" required>
          <button class="primary" id="submit" type="submit">Sign in securely <span aria-hidden="true">↗</span></button>
        </form>
        <div class="switch"><span id="switch-copy">New to Argentai?</span> <button id="switch-mode" type="button">Create account</button></div>
      </section>
      <section id="session">
        <h2>Access confirmed.</h2>
        <p class="intro">Your account is signed in. Argentai is checking your verified identity.</p>
        <div class="identity-panel" id="identity"></div>
        <p class="success" id="backend-check">Checking Argentai identity endpoint…</p>
        <a class="primary" id="open-workspace" href="/workspace" style="display:block;text-align:center;text-decoration:none;margin:18px 0 12px">Open Command Centre ↗</a>
        <button class="primary" id="sign-out" type="button">Sign out</button>
      </section>
      <p id="message" role="status" aria-live="polite"></p>
      <p class="small"><strong>Preview environment.</strong> Signing in does not authorize or execute trades. Your decisions remain yours.</p>
    </div>
  </main>
</div>
<script type="module">
  import { createAuthClient } from "https://esm.sh/@neon/auth@0.9.0";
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
    document.querySelector("#form-title").textContent = signingUp ? "Create your account." : "Welcome back.";
    document.querySelector("#form-intro").textContent = signingUp
      ? "Set up secure access to your Argentai workspace."
      : "Sign in to continue to your Argentai workspace.";
    document.querySelector("#name-field").hidden = !signingUp;
    document.querySelector("#password").autocomplete = signingUp ? "new-password" : "current-password";
    submit.textContent = signingUp ? "Create account  ↗" : "Sign in securely  ↗";
    document.querySelector("#switch-copy").textContent = signingUp ? "Already registered?" : "New to Argentai?";
    document.querySelector("#switch-mode").textContent = signingUp ? "Sign in" : "Create account";
    showMessage("");
  }
  document.querySelector("#switch-mode").addEventListener("click", () => {
    setMode(mode === "sign-in" ? "sign-up" : "sign-in");
  });

  async function showSignedInUser() {
    const sessionResult = await authClient.getSession();
    if (sessionResult?.error) {
      throw new Error(sessionResult.error.message || "Could not restore the Neon Auth session.");
    }
    const user = sessionResult?.data?.user;
    if (!user) return false;

    formPanel.style.display = "none";
    sessionPanel.style.display = "block";
    document.querySelector("#identity").textContent = user.email || user.name || "Authenticated user";

    const tokenResult = await authClient.token();
    if (tokenResult?.error) {
      throw new Error(tokenResult.error.message || "Neon Auth could not issue an access token.");
    }
    const token = tokenResult?.data?.token;
    if (!token) throw new Error("Neon Auth did not return an access token.");

    const response = await fetch("/api/v1/auth/me", {
      headers: { Authorization: `Bearer ${token}` }
    });
    if (!response.ok) {
      throw new Error("Argentai could not verify this session (HTTP " + response.status + ").");
    }
    const identity = await response.json();
    document.querySelector("#backend-check").textContent = "Argentai verified your identity: " + identity.id;
    return true;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    submit.disabled = true;
    showMessage("Connecting securely…", "success");
    const email = document.querySelector("#email").value.trim();
    const password = document.querySelector("#password").value;
    try {
      let authResult;
      if (mode === "sign-up") {
        const name = document.querySelector("#name").value.trim();
        if (!name) throw new Error("Please enter your name.");
        authResult = await authClient.signUp.email({ email, password, name });
      } else {
        authResult = await authClient.signIn.email({ email, password });
      }
      if (authResult?.error) {
        throw new Error(authResult.error.message || "Neon Auth rejected the request.");
      }
      const authenticated = await showSignedInUser();
      if (!authenticated) {
        throw new Error("Neon Auth did not establish a session. Please sign in again.");
      }
      window.location.replace("/workspace");
    } catch (error) {
      const detail = error?.message || "Authentication failed. Please try again.";
      showMessage(detail === "Failed to fetch"
        ? "Argentai could not reach Neon Auth. Check that you opened the trusted preview address and try again."
        : detail);
    } finally {
      submit.disabled = false;
    }
  });

  document.querySelector("#sign-out").addEventListener("click", async () => {
    try {
      const result = await authClient.signOut();
      if (result?.error) {
        throw new Error(result.error.message || "Neon Auth could not end the session.");
      }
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
    const restored = await showSignedInUser();
    if (restored) window.location.replace("/workspace");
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
