"""Responsive Neon Auth sign-in page and authenticated identity endpoint."""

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
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#171719">
  <meta name="description" content="Argentai — evidence-led market intelligence.">
  <title>Argentai | Secure access</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <style>
    :root{color-scheme:dark;--text:#f3f3f3;--muted:#b8b8ba;--line:rgba(255,255,255,.2);--panel:rgba(24,24,28,.54);--accent:#e4e4e4}
    *{box-sizing:border-box}
    html,body{min-height:100%;margin:0}
    body{min-height:100svh;display:grid;place-items:center;padding:24px 16px;background:#171719;color:var(--text);font-family:Manrope,Arial,sans-serif;overflow-x:hidden}
    body:before{content:"";position:fixed;inset:0;z-index:-2;background-image:url("https://ic5psraopn4ouvjq.public.blob.vercel-storage.com/argentai-design/1798455410240-1000176546-sbktoAxRmmOev7fsBZgURNoZUHbBgz.jpg");background-position:center;background-size:cover;background-repeat:no-repeat;filter:brightness(.7) saturate(.72);transform:scale(1.02)}
    body:after{content:"";position:fixed;inset:0;z-index:-1;background:linear-gradient(115deg,rgba(12,12,14,.58),rgba(18,18,20,.35) 48%,rgba(12,12,14,.68))}
    .login-card{width:min(100%,440px);padding:clamp(26px,5vw,42px);border:1px solid rgba(255,255,255,.34);border-radius:20px;background:var(--panel);box-shadow:0 24px 80px rgba(0,0,0,.48),inset 0 1px 0 rgba(255,255,255,.14);backdrop-filter:blur(28px) saturate(1.15);-webkit-backdrop-filter:blur(28px) saturate(1.15)}
    .brand{display:flex;align-items:center;gap:12px;margin-bottom:32px}
    .mark{width:42px;height:42px;border:1px solid rgba(255,255,255,.7);border-radius:50%;display:grid;place-items:center;box-shadow:inset 0 0 16px rgba(255,255,255,.1),0 0 22px rgba(255,255,255,.08)}
    .mark svg{width:25px;height:25px;stroke:#eee;fill:none;stroke-width:1.2}
    .brand-name{font-size:13px;font-weight:800;letter-spacing:.27em}
    .brand-sub{margin-top:4px;color:#b9b9ba;font:8px "DM Mono",monospace;letter-spacing:.18em}
    .eyebrow{margin:0 0 8px;color:#c5c5c6;font:9px "DM Mono",monospace;letter-spacing:.2em;text-transform:uppercase}
    h1{margin:0;font-size:clamp(25px,6vw,32px);font-weight:600;letter-spacing:-.04em}
    .intro{margin:10px 0 28px;color:#c7c7c8;font-size:13px;line-height:1.65}
    .field{margin:0 0 17px}
    label{display:block;margin:0 0 8px;color:#e1e1e1;font-size:11px;font-weight:650;letter-spacing:.04em}
    input{display:block;width:100%;height:52px;padding:0 15px;border:1px solid rgba(255,255,255,.27);border-radius:10px;outline:none;background:rgba(7,7,9,.42);color:#fff;font:500 16px Manrope,Arial,sans-serif;box-shadow:inset 0 1px 3px rgba(0,0,0,.22);-webkit-appearance:none;appearance:none}
    input::placeholder{color:#89898c}
    input:focus{border-color:rgba(255,255,255,.82);box-shadow:0 0 0 3px rgba(255,255,255,.1)}
    .password-wrap{position:relative}
    .password-wrap input{padding-right:68px}
    .show-password{position:absolute;right:8px;top:7px;height:38px;padding:0 9px;border:0;border-radius:7px;background:transparent;color:#c9c9ca;font-size:10px;font-weight:700}
    .show-password:focus-visible,.submit:focus-visible{outline:2px solid #fff;outline-offset:3px}
    .submit{width:100%;height:52px;margin-top:7px;border:1px solid #f1f1f1;border-radius:10px;background:linear-gradient(135deg,#f0f0f0,#bcbcbf);color:#222225;font-size:11px;font-weight:800;letter-spacing:.16em;box-shadow:0 8px 22px rgba(0,0,0,.22)}
    .submit:disabled{opacity:.62;cursor:wait}
    .message{min-height:20px;margin:14px 0 0;color:#ffb7b7;font-size:11px;line-height:1.5;overflow-wrap:anywhere}
    .message.success{color:#c6dfd0}
    .private-note{margin:23px 0 0;padding-top:17px;border-top:1px solid rgba(255,255,255,.13);color:#aaa;font:8px "DM Mono",monospace;letter-spacing:.09em;text-align:center;line-height:1.7}
    .session{display:none;text-align:center}
    .session h2{margin:0 0 9px;font-size:23px}
    .session p{color:#c7c7c8;font-size:13px;line-height:1.6}
    .session .identity{color:#fff;font-weight:700;overflow-wrap:anywhere}
    .session .sign-out{margin-top:12px;padding:12px 20px;border:1px solid #ddd;border-radius:9px;background:#e5e5e5;color:#222;font-weight:750}
    @media(max-width:380px){body{padding:14px 12px}.login-card{padding:24px 20px}.brand{margin-bottom:25px}}
    @media(orientation:landscape) and (max-height:520px){body{padding:14px}.login-card{padding:20px 28px}.brand{margin-bottom:15px}.intro{margin:7px 0 14px}.field{margin-bottom:10px}input{height:44px}.submit{height:45px}.private-note{margin-top:12px;padding-top:10px}}
    @media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important;transition:none!important}}
  </style>
</head>
<body>
  <main class="login-card" aria-label="Argentai secure sign in">
    <div id="login-view">
      <div class="brand">
        <div class="mark" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M12 2.8 20 7v10l-8 4.2L4 17V7z"/><path d="m8 15 4-8 4 8M9.5 12h5"/></svg></div>
        <div><div class="brand-name">ARGENTAI</div><div class="brand-sub">EVIDENCE FIRST · PRIVATE SYSTEM</div></div>
      </div>
      <p class="eyebrow">SECURE OWNER ACCESS</p>
      <h1>Welcome back.</h1>
      <p class="intro">Sign in to continue to your private Argentai Command Centre.</p>
      <form id="auth-form" autocomplete="on" novalidate>
        <div class="field">
          <label for="email">Email address</label>
          <input id="email" name="email" type="email" inputmode="email" autocomplete="username" autocapitalize="none" spellcheck="false" placeholder="you@example.com" required>
        </div>
        <div class="field">
          <label for="password">Password</label>
          <div class="password-wrap">
            <input id="password" name="password" type="password" autocomplete="current-password" placeholder="Enter your password" required>
            <button class="show-password" id="toggle-password" type="button" aria-label="Show password" aria-pressed="false">SHOW</button>
          </div>
        </div>
        <button class="submit" id="submit" type="submit">SIGN IN</button>
        <p class="message" id="message" role="status" aria-live="polite"></p>
      </form>
      <p class="private-note">PRIVATE WORKSPACE · OWNER ACCESS ONLY<br>NO PUBLIC REGISTRATION</p>
    </div>
    <section class="session" id="session-view" aria-live="polite">
      <div class="brand" style="justify-content:center">
        <div class="mark" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M12 2.8 20 7v10l-8 4.2L4 17V7z"/><path d="m8 15 4-8 4 8M9.5 12h5"/></svg></div>
        <div style="text-align:left"><div class="brand-name">ARGENTAI</div><div class="brand-sub">PRIVATE SYSTEM</div></div>
      </div>
      <h2>Access confirmed.</h2>
      <p class="identity" id="identity"></p>
      <p id="backend-check">Verifying your Argentai account…</p>
      <button class="sign-out" id="sign-out" type="button">Sign out</button>
    </section>
  </main>
<script type="module">
  import { createAuthClient } from "https://esm.sh/@neon/auth@0.9.0";
  const authClient = createAuthClient(__AUTH_BASE_URL__);
  const form = document.querySelector("#auth-form");
  const loginView = document.querySelector("#login-view");
  const sessionView = document.querySelector("#session-view");
  const message = document.querySelector("#message");
  const submit = document.querySelector("#submit");
  const emailInput = document.querySelector("#email");
  const passwordInput = document.querySelector("#password");

  function showMessage(text, kind = "error") {
    message.textContent = text;
    message.className = "message" + (kind === "success" ? " success" : "");
  }

  async function showSignedInUser() {
    const sessionResult = await authClient.getSession();
    if (sessionResult?.error) throw new Error(sessionResult.error.message || "Could not restore the Neon Auth session.");
    const user = sessionResult?.data?.user;
    if (!user) return false;

    loginView.style.display = "none";
    sessionView.style.display = "block";
    document.querySelector("#identity").textContent = user.email || user.name || "Authenticated account";

    const tokenResult = await authClient.token();
    if (tokenResult?.error) throw new Error(tokenResult.error.message || "Neon Auth could not issue an access token.");
    const token = tokenResult?.data?.token;
    if (!token) throw new Error("Neon Auth did not return an access token.");

    const response = await fetch("/api/v1/auth/me", {headers:{Authorization:"Bearer " + token}});
    if (!response.ok) throw new Error("Argentai could not verify this session (HTTP " + response.status + ").");
    const identity = await response.json();
    document.querySelector("#backend-check").textContent = "Argentai verified your account: " + identity.id;
    return true;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const email = emailInput.value.trim();
    const password = passwordInput.value;
    if (!email || !password) {
      showMessage("Enter both your email address and password.");
      (!email ? emailInput : passwordInput).focus();
      return;
    }
    submit.disabled = true;
    submit.textContent = "CONNECTING…";
    showMessage("Connecting securely to Neon Auth.", "success");
    try {
      const authResult = await authClient.signIn.email({email, password});
      if (authResult?.error) throw new Error(authResult.error.message || "Neon Auth rejected the sign-in request.");
      const authenticated = await showSignedInUser();
      if (!authenticated) throw new Error("Neon Auth did not establish a session. Please sign in again.");
      window.location.replace("/workspace");
    } catch (error) {
      const detail = error?.message || "Sign-in failed. Please try again.";
      showMessage(detail === "Failed to fetch"
        ? "Argentai could not reach Neon Auth. Check your connection and reload this page."
        : detail);
      passwordInput.focus();
    } finally {
      submit.disabled = false;
      submit.textContent = "SIGN IN";
    }
  });

  document.querySelector("#toggle-password").addEventListener("click", (event) => {
    const button = event.currentTarget;
    const showing = passwordInput.type === "text";
    passwordInput.type = showing ? "password" : "text";
    button.textContent = showing ? "SHOW" : "HIDE";
    button.setAttribute("aria-label", showing ? "Show password" : "Hide password");
    button.setAttribute("aria-pressed", String(!showing));
    passwordInput.focus();
  });

  document.querySelector("#sign-out").addEventListener("click", async () => {
    const button = document.querySelector("#sign-out");
    button.disabled = true;
    try {
      const result = await authClient.signOut();
      if (result?.error) throw new Error(result.error.message || "Neon Auth could not end the session.");
      sessionView.style.display = "none";
      loginView.style.display = "block";
      form.reset();
      showMessage("Signed out.", "success");
    } catch (error) {
      document.querySelector("#backend-check").textContent = error?.message || "Could not sign out.";
    } finally {
      button.disabled = false;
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
    """Serve the secure Neon Auth page when this environment is configured."""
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
