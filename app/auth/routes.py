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
  <meta name="theme-color" content="#171719">
  <meta name="description" content="Argentai — evidence-led market intelligence.">
  <title>Argentai | Secure access</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <style>
*{box-sizing:border-box}
html,body{width:100%;height:100%;margin:0;overflow:hidden;background:#111}
body{font-family:Arial,Helvetica,sans-serif}
.stage{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);overflow:hidden;background-position:center;background-repeat:no-repeat;background-size:100% 100%}
#form-panel,#auth-form{position:absolute;inset:0;margin:0;padding:0}
#email,#password,#submit,#forgot,#signup{position:absolute;margin:0;padding:0;border:0;outline:0;background:transparent;border-radius:0;box-shadow:none;color:#fff}
#email,#password{font:500 clamp(11px,1.15vw,16px) Arial,Helvetica,sans-serif;padding:0 1%;caret-color:#fff}
#email::placeholder,#password::placeholder{color:transparent}
#email:focus,#password:focus{outline:1px solid rgba(255,255,255,.28);outline-offset:-1px;border-radius:8px}
#submit,#forgot,#signup{cursor:pointer}
#submit:focus-visible,#forgot:focus-visible,#signup:focus-visible{outline:2px solid #fff;outline-offset:2px}
#email,#password{left:38.5%;width:22.9%;height:5.1%}
#email{top:51.8%}#password{top:58.8%}
#submit{left:38.5%;top:66.8%;width:22.9%;height:4.9%}
#forgot{left:42%;top:73.5%;width:16%;height:3.2%}
#signup{left:43%;top:78%;width:14%;height:3.2%;pointer-events:none}
#message{position:absolute;left:34%;top:82%;width:32%;margin:0;text-align:center;color:#ffb4b4;font:11px Arial,Helvetica,sans-serif;line-height:1.35;overflow-wrap:anywhere;text-shadow:0 1px 4px #000}
#session{display:none;position:absolute;left:35.5%;top:23%;width:29%;height:62%;padding:8% 2% 2%;text-align:center;color:#fff;background:rgba(25,25,27,.86);border:1px solid rgba(255,255,255,.45);border-radius:16px;backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px)}
#session h2{font-size:clamp(18px,2vw,28px);margin:0 0 12px}
#session .intro,#identity,#backend-check{font-size:clamp(10px,1vw,14px);line-height:1.5}
#sign-out{margin-top:14px;padding:10px 18px;border:0;border-radius:8px;background:#eee;color:#111}
@media(orientation:landscape){
 .stage{width:max(100vw,177.7778vh);height:max(100vh,56.25vw);background-image:url("https://ic5psraopn4ouvjq.public.blob.vercel-storage.com/argentai-design/1798455417139-1000176545-4ypnFYfNdi4qE15dtLgg906dkPtGb6.jpg")}
}
@media(orientation:portrait){
 .stage{width:max(100vw,56.25vh);height:max(100vh,177.7778vw);background-image:url("https://ic5psraopn4ouvjq.public.blob.vercel-storage.com/argentai-design/1798455529159-1000176543-zu9TCMlqhfnPIXhsNTVaRcUtEK3h0D.jpg")}
 #email,#password{left:15%;width:70%;height:4.9%}
 #email{top:49.5%}#password{top:56.2%}
 #submit{left:15%;top:64%;width:70%;height:4.8%}
 #forgot{left:25%;top:71.8%;width:50%;height:3%}
 #signup{left:30%;top:75.5%;width:40%;height:3%;pointer-events:none}
 #message{left:12%;top:79.5%;width:76%;font-size:11px}
 #session{left:6%;top:17%;width:88%;height:66%;padding:35% 5% 5%}
}
@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important}}
</style>
</head>
<body>
<main class="stage" aria-label="Argentai secure login">
  <section id="form-panel" aria-label="Sign in">
    <form id="auth-form" autocomplete="on">
      <label for="email" style="position:absolute;left:-10000px">Username or email</label>
      <input id="email" name="email" type="email" autocomplete="username" aria-label="Username or email" placeholder="Username / Email" required>
      <label for="password" style="position:absolute;left:-10000px">Password</label>
      <input id="password" name="password" type="password" autocomplete="current-password" aria-label="Password" placeholder="Password" minlength="8" required>
      <button id="submit" type="submit" aria-label="Log in"></button>
      <button id="forgot" type="button" aria-label="Forgot password"></button>
      <button id="signup" type="button" aria-label="Sign up disabled for this private workspace" tabindex="-1"></button>
    </form>
  </section>
  <section id="session" aria-live="polite">
    <h2>Access confirmed.</h2>
    <p class="intro">Your account is signed in. Argentai is checking your verified identity.</p>
    <div id="identity"></div>
    <p id="backend-check">Checking Argentai identity endpoint…</p>
    <button id="sign-out" type="button">Sign out</button>
  </section>
  <p id="message" role="status" aria-live="polite"></p>
</main>
<script type="module">
  import { createAuthClient } from "https://esm.sh/@neon/auth@0.9.0";
  const authUrl = __AUTH_BASE_URL__;
  const authClient = createAuthClient(authUrl);
  const form = document.querySelector("#auth-form");
  const formPanel = document.querySelector("#form-panel");
  const sessionPanel = document.querySelector("#session");
  const message = document.querySelector("#message");
  const submit = document.querySelector("#submit");
  function showMessage(text, kind = "error") {
    message.textContent = text;
    message.className = kind;
  }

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
      const authResult = await authClient.signIn.email({ email, password });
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
