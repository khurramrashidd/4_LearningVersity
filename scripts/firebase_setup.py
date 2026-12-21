"""One-command Firebase setup for the shared Ibtidaa Tech "sdg" project.

What it does (each step is skipped if it is already done, so you can re-run it):
  1. checks that the Firebase CLI and Google Cloud CLI are installed and signed in
  2. creates the Firebase project (or uses the one you name)
  3. creates the Firestore database (asia-south1, Mumbai) and locks it to servers only
  4. creates a web app for each SDG app (padhaidost, ...) and downloads its web config
  5. creates a service-account key for the server (Admin SDK)
  6. adds your Render domains to Firebase Authentication's authorised domains
  7. writes the Render environment variables to firebase-setup/render_env_<app>.txt

Run it from the repository folder (Windows CMD):
    npm install -g firebase-tools
    (install the Google Cloud CLI from https://cloud.google.com/sdk/docs/install)
    python scripts\\firebase_setup.py
    python scripts\\firebase_setup.py --project-id ibtidaasdg --apps padhaidost

One step cannot be done from a command line: turning on the Google sign-in
provider. The script prints the exact console link for that one click.

The firebase-setup folder holds a private key. It is in .gitignore: never commit it."""

from __future__ import annotations

import argparse
import base64
import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "firebase-setup"
DOMAINS = {
    "rotibank": "rotibank.onrender.com",
    "subsidysaathi": "one-subsidy-awareness-app.onrender.com",
    "sehatdost": "three-goodhealthhub.onrender.com",
    "padhaidost": "four-learningversity.onrender.com",
}


def say(msg: str) -> None:
    print(f"\n==> {msg}", flush=True)


def tool(name: str) -> str:
    path = shutil.which(name) or shutil.which(f"{name}.cmd")
    if not path:
        hint = {"firebase": "npm install -g firebase-tools",
                "gcloud": "install from https://cloud.google.com/sdk/docs/install"}[name]
        sys.exit(f"'{name}' was not found. Install it first: {hint}")
    return path


def run(args: list[str], capture: bool = True, check: bool = True) -> subprocess.CompletedProcess:
    res = subprocess.run(args, capture_output=capture, text=True, cwd=ROOT)
    if check and res.returncode != 0:
        out = (res.stderr or "") + (res.stdout or "")
        raise RuntimeError(f"{' '.join(args[1:4])} failed:\n{out.strip()[-1500:]}")
    return res


def fb_json(fb: str, args: list[str]) -> dict | list:
    res = run([fb, *args, "--json"], check=False)
    try:
        data = json.loads(res.stdout or "{}")
    except ValueError as exc:
        raise RuntimeError(f"firebase {' '.join(args)} gave no JSON:\n{res.stdout}\n{res.stderr}") from exc
    if data.get("status") != "success":
        raise RuntimeError(f"firebase {' '.join(args)}: {data.get('error') or data}")
    return data.get("result")


def ensure_logins(fb: str, gc: str) -> None:
    say("Checking Firebase sign-in")
    if run([fb, "projects:list", "--json"], check=False).returncode != 0:
        run([fb, "login"], capture=False)
    say("Checking Google Cloud sign-in")
    acct = run([gc, "auth", "list", "--filter=status:ACTIVE", "--format=value(account)"], check=False).stdout.strip()
    if not acct:
        run([gc, "auth", "login"], capture=False)
        acct = run([gc, "auth", "list", "--filter=status:ACTIVE", "--format=value(account)"]).stdout.strip()
    print(f"    signed in as {acct}")


def ensure_project(fb: str, project_id: str, name: str) -> None:
    say(f"Project '{project_id}'")
    projects = fb_json(fb, ["projects:list"]) or []
    if any(p.get("projectId") == project_id for p in projects):
        print("    already exists, using it")
        return
    print("    creating it (this takes about a minute)")
    res = run([fb, "projects:create", project_id, "--display-name", name], check=False, capture=False)
    if res.returncode != 0:
        sys.exit(f"Could not create '{project_id}'. Project IDs are global, so it may be taken. "
                 f"Run again with --project-id <another-id>, for example {project_id}-{name}26.")


def ensure_firestore(fb: str, project_id: str, location: str) -> None:
    say("Firestore database")
    try:
        dbs = fb_json(fb, ["firestore:databases:list", "--project", project_id]) or []
    except RuntimeError:
        dbs = []
    names = json.dumps(dbs)
    if "(default)" in names:
        print("    already exists")
    else:
        print(f"    creating the (default) database in {location}")
        run([fb, "firestore:databases:create", "(default)", "--location", location, "--project", project_id],
            capture=False)
    print("    locking it to servers only (firestore.rules)")
    run([fb, "deploy", "--only", "firestore:rules", "--project", project_id, "--non-interactive"], capture=False)


def ensure_web_app(fb: str, project_id: str, app: str) -> dict:
    say(f"Web app '{app}'")
    apps = fb_json(fb, ["apps:list", "WEB", "--project", project_id]) or []
    found = next((a for a in apps if a.get("displayName") == app), None)
    if found:
        app_id = found["appId"]
        print("    already exists")
    else:
        created = fb_json(fb, ["apps:create", "WEB", app, "--project", project_id])
        app_id = created["appId"]
        print("    created")
    sdk = fb_json(fb, ["apps:sdkconfig", "WEB", app_id, "--project", project_id])
    cfg = sdk.get("sdkConfig") if isinstance(sdk, dict) and "sdkConfig" in sdk else sdk
    if isinstance(cfg, dict) and "fileContents" in cfg:  # older CLI versions
        text = cfg["fileContents"]
        cfg = json.loads(text[text.index("{"): text.rindex("}") + 1])
    keep = ("apiKey", "authDomain", "projectId", "storageBucket", "messagingSenderId", "appId")
    return {k: cfg[k] for k in keep if k in cfg}


def ensure_service_account_key(gc: str, project_id: str) -> dict:
    say("Server key (service account)")
    path = OUT / "service-account.json"
    if path.exists():
        print(f"    reusing {path.relative_to(ROOT)}")
        return json.loads(path.read_text(encoding="utf-8"))
    rows = json.loads(run([gc, "iam", "service-accounts", "list", "--project", project_id, "--format=json"]).stdout)
    email = next((r["email"] for r in rows if "firebase-adminsdk" in r["email"]), None)
    if not email:
        sys.exit("The firebase-adminsdk service account was not found yet. Wait a minute and run the script again.")
    OUT.mkdir(exist_ok=True)
    run([gc, "iam", "service-accounts", "keys", "create", str(path), "--iam-account", email, "--project", project_id])
    print(f"    saved {path.relative_to(ROOT)} (private: never commit or share it)")
    return json.loads(path.read_text(encoding="utf-8"))


def add_authorised_domains(gc: str, project_id: str, domains: list[str]) -> bool:
    say("Authorised domains for Google sign-in")
    try:
        run([gc, "services", "enable", "identitytoolkit.googleapis.com", "--project", project_id])
        token = run([gc, "auth", "print-access-token"]).stdout.strip()
        url = f"https://identitytoolkit.googleapis.com/admin/v2/projects/{project_id}/config"
        headers = {"Authorization": f"Bearer {token}", "x-goog-user-project": project_id,
                   "Content-Type": "application/json"}
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
            current = json.loads(r.read()).get("authorizedDomains", [])
        wanted = sorted(set(current) | set(domains))
        if wanted != sorted(current):
            body = json.dumps({"authorizedDomains": wanted}).encode()
            req = urllib.request.Request(url + "?updateMask=authorizedDomains", data=body, headers=headers,
                                         method="PATCH")
            urllib.request.urlopen(req, timeout=30).read()
        print("    " + ", ".join(wanted))
        return True
    except (RuntimeError, urllib.error.URLError, ValueError) as exc:
        print(f"    could not set them automatically ({str(exc)[:200]})")
        print("    Open Authentication > Settings > Authorised domains in the console and add: " + ", ".join(domains))
        return False


def write_env(app: str, sa: dict, web: dict, admin: str) -> Path:
    OUT.mkdir(exist_ok=True)
    sa_b64 = base64.b64encode(json.dumps(sa).encode()).decode()
    web_b64 = base64.b64encode(json.dumps(web, separators=(",", ":")).encode()).decode()  # base64: safe in .env and CMD
    prefix = app.upper()
    lines = [f"FIREBASE_SERVICE_ACCOUNT={sa_b64}", f"FIREBASE_WEB_CONFIG={web_b64}",
             f"{prefix}_ADMIN_EMAILS={admin}"]
    env_file = OUT / f"render_env_{app}.txt"
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cmd_file = OUT / f"local_env_{app}.cmd"
    cmd_file.write_text("@echo off\r\nrem Run this in CMD before 'python app.py' to test with Firestore locally.\r\n"
                        + "".join(f'set "{line}"\r\n' for line in lines), encoding="utf-8")
    return env_file


def main() -> None:
    ap = argparse.ArgumentParser(description="Set up the shared 'sdg' Firebase project for the Ibtidaa Tech SDG apps.")
    ap.add_argument("--project-id", default="ibtidaasdg", help="Firebase project ID (default ibtidaasdg, the shared IbtidaaSDG project)")
    ap.add_argument("--name", default="sdg", help="display name (default sdg)")
    ap.add_argument("--apps", nargs="+", default=["padhaidost"], help="SDG apps to create web apps for")
    ap.add_argument("--location", default="asia-south1", help="Firestore location (default asia-south1, Mumbai)")
    ap.add_argument("--admin", default="khurramrashid0786@gmail.com", help="admin Google account")
    args = ap.parse_args()

    fb, gc = tool("firebase"), tool("gcloud")
    ensure_logins(fb, gc)
    ensure_project(fb, args.project_id, args.name)
    ensure_firestore(fb, args.project_id, args.location)
    sa = ensure_service_account_key(gc, args.project_id)
    domains = ["localhost", "127.0.0.1"] + [DOMAINS[a] for a in args.apps if a in DOMAINS]
    add_authorised_domains(gc, args.project_id, domains)
    files = []
    for app in args.apps:
        web = ensure_web_app(fb, args.project_id, app)
        files.append(write_env(app, sa, web, args.admin))

    say("Done")
    print(f"""
ONE manual click (no command line can do it): turn on Google sign-in
    https://console.firebase.google.com/project/{args.project_id}/authentication/providers
    -> Get started (if shown) -> Google -> Enable -> support email {args.admin} -> Save

Then, for each app, open Render -> the service -> Environment -> Add from .env
and paste the lines from:""")
    for f in files:
        print(f"    {f.relative_to(ROOT)}")
    print("""Render redeploys by itself and the app switches from SQLite to Firestore.
Keep the firebase-setup folder private (it is in .gitignore).""")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        sys.exit(f"\nStopped: {exc}")
