#!/usr/bin/env python3
"""Posts videos to Instagram, Facebook Pages, YouTube and TikTok, and pulls
per-post metrics. Standard library only (runs on macOS's Python 3.9).

Commands. All take --app (e.g. --app anglers-log) except the three that only
edit video (add-music, voiceover and captions). For inbox it's optional and
defaults to every app.
  setup-meta     One-time: turns a short-lived user token into a Page token.
  setup-youtube  One-time: OAuth in the browser, saves a refresh token.
  setup-tiktok   One-time: OAuth in the browser, saves a refresh token.
  check          Confirms every platform's login still works.
  add-music      Puts a music track under a silent video.
  voiceover      Times a voiceover to a video, with music underneath.
  captions       Burns timed captions into a video.
  validate       Checks a video and caption against each platform's limits.
  post           Posts one video now to the chosen platforms.
  run-due        Posts every queue item whose time has come.
  metrics        Pulls metrics for logged posts and prints a table.
  inbox          Lists recent messages and comments, and marks the DMs as seen.
                 Never replies.

Secrets live in iCloud Drive (projects/keys), never in the repo.
"""
import argparse
import array
import base64
import datetime
import getpass
import hashlib
import http.server
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

GRAPH_VERSION = "v25.0"
GRAPH = "https://graph.facebook.com/" + GRAPH_VERSION
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
YT_API = "https://www.googleapis.com/youtube/v3"
YT_UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
YT_ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
YT_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    # Needed to read comments (inbox). It also allows editing; nothing here does.
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

YT_LIKE_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"

TT_API = "https://open.tiktokapis.com/v2"
TT_AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
# Uploads go to the creator's TikTok inbox (video.upload): TikTok only lets an
# unaudited app post directly as private.
TT_SCOPES = ["user.info.basic", "video.upload", "video.list"]
TT_REDIRECT_PORT = 3455
TT_REDIRECT = "http://localhost:%d/callback/" % TT_REDIRECT_PORT
TT_MAX_WHOLE_BYTES = 64 * 1000 * 1000
TT_CHUNK_BYTES = 10 * 1000 * 1000
TT_MAX_SECONDS = 10 * 60
TT_INBOX_NOTE = ("Sent to your TikTok inbox, not published yet: open the notification "
                 "in TikTok, paste the caption and tap Post.")

SCRIPTS = Path(__file__).resolve().parent
REPO = SCRIPTS.parents[3]
KEYS = Path.home() / "Library/Mobile Documents/com~apple~CloudDocs/projects/keys"

# Platform limits checked by `validate`.
IG_CAPTION_MAX = 2200
IG_HASHTAG_MAX = 30
YT_TITLE_MAX = 100
YT_DESCRIPTION_MAX = 5000
REEL_MIN_SECONDS = 3
REEL_MAX_SECONDS = 15 * 60
SHORT_MAX_SECONDS = 3 * 60

POLL_SECONDS = 5
IG_UPLOAD_RETRY_WAITS = (30, 60, 120)  # seconds
POLL_TIMEOUT_SECONDS = 15 * 60


class ApiError(Exception):
    pass


# ---------------------------------------------------------------- utilities


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)


def iso(dt):
    return dt.replace(microsecond=0).isoformat()


def load_json(path, default):
    if not path.exists():
        return default
    with open(path) as f:
        return json.load(f)


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def app_config(app):
    apps = load_json(SCRIPTS / "apps.json", {})
    if app not in apps:
        sys.exit("Unknown app '%s'. Known: %s" % (app, ", ".join(apps)))
    return apps[app]


def data_dir(app):
    return REPO / "marketing" / app


def key_path(kind, app):
    names = {
        "meta": "meta-page-token-%s-social-posts-skill.json",
        "google-client": "google-oauth-client-%s-social-posts-skill.json",
        "google-token": "google-oauth-token-%s-social-posts-skill.json",
        # The user's personal Google account, only used to like the app's Shorts.
        "google-like-token": "google-oauth-token-%s-social-posts-skill-personal-like.json",
        "tiktok-client": "tiktok-client-%s-social-posts-skill.json",
        "tiktok-token": "tiktok-token-%s-social-posts-skill.json",
    }
    return KEYS / (names[kind] % app)


def request(method, url, params=None, data=None, headers=None, raw=False):
    """Sends a request. Returns (json_body, response_headers)."""
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    body = data
    if isinstance(data, dict):
        body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            text = resp.read().decode("utf-8", "replace")
            hdrs = dict(resp.headers)
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        raise ApiError("%s %s -> HTTP %s: %s" % (method, redact(url), e.code, text[:2000]))
    except urllib.error.URLError as e:
        raise ApiError("%s %s -> %s" % (method, redact(url), e.reason))
    if raw:
        return text, hdrs
    return (json.loads(text) if text.strip() else {}), hdrs


def redact(url):
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query)
    safe = [(k, "REDACTED" if "token" in k or "secret" in k else v) for k, v in query]
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(safe)))


def probe(video):
    """Returns (width, height, seconds) using ffprobe, or None if unavailable."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height:format=duration",
             "-of", "json", str(video)],
            capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    info = json.loads(out)
    stream = info["streams"][0]
    return stream["width"], stream["height"], float(info["format"]["duration"])


# ---------------------------------------------------------------- Meta


def meta_keys(app):
    path = key_path("meta", app)
    if not path.exists():
        raise ApiError("No Meta token at %s. Run setup-meta first." % path)
    return load_json(path, {})


def graph(method, path, token, **params):
    params["access_token"] = token
    if method == "GET":
        body, _ = request("GET", GRAPH + path, params=params)
    else:
        body, _ = request(method, GRAPH + path, data=params)
    return body


def rupload(url, token, video):
    size = video.stat().st_size
    with open(video, "rb") as f:
        payload = f.read()
    body, _ = request("POST", url, data=payload, headers={
        "Authorization": "OAuth " + token,
        "offset": "0",
        "file_size": str(size),
        "Content-Type": "application/octet-stream",
    })
    return body


def upload_instagram_reel(ig, token, video, caption):
    """Creates a container and uploads the video into it. Returns its ID.

    Meta's upload server sometimes refuses a good video (ProcessingFailedError),
    so that error is retried with a new container. Nothing is published yet, so
    a retry can't post twice.
    """
    for wait in IG_UPLOAD_RETRY_WAITS + (None,):
        container = graph("POST", "/%s/media" % ig, token,
                          media_type="REELS", upload_type="resumable",
                          caption=caption, share_to_feed="true")
        try:
            rupload(container["uri"], token, video)
            return container["id"]
        except ApiError as e:
            if wait is None or "ProcessingFailedError" not in str(e):
                raise
            print("  upload refused, retrying in %ss" % wait, flush=True)
            time.sleep(wait)


def post_instagram_reel(cfg, keys, video, caption):
    token = keys["page_token"]
    ig = cfg["ig_user_id"]
    container_id = upload_instagram_reel(ig, token, video, caption)

    deadline = time.time() + POLL_TIMEOUT_SECONDS
    while True:
        status = graph("GET", "/" + container_id, token, fields="status_code,status")
        code = status.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise ApiError("Instagram processing failed: %s" % status)
        if time.time() > deadline:
            raise ApiError("Instagram processing timed out: %s" % status)
        time.sleep(POLL_SECONDS)

    published = graph("POST", "/%s/media_publish" % ig, token, creation_id=container_id)
    media_id = published["id"]
    info = graph("GET", "/" + media_id, token, fields="permalink")
    return {"media_id": media_id, "url": info.get("permalink")}


def post_facebook_reel(cfg, keys, video, caption):
    token = keys["page_token"]
    page = cfg["fb_page_id"]
    start = graph("POST", "/%s/video_reels" % page, token, upload_phase="start")
    video_id = start["video_id"]
    rupload(start["upload_url"], token, video)
    graph("POST", "/%s/video_reels" % page, token, upload_phase="finish",
          video_id=video_id, video_state="PUBLISHED", description=caption)

    # Publishing finishes after processing. Wait, but don't fail the post if it's slow.
    url = None
    deadline = time.time() + POLL_TIMEOUT_SECONDS
    while time.time() < deadline:
        info = graph("GET", "/" + video_id, token, fields="status,permalink_url")
        status = info.get("status", {})
        if status.get("video_status") == "error":
            raise ApiError("Facebook processing failed: %s" % status)
        url = info.get("permalink_url")
        publishing = status.get("publishing_phase", {}).get("status")
        if status.get("video_status") == "ready" and publishing in (None, "complete"):
            break
        time.sleep(POLL_SECONDS)
    if url and url.startswith("/"):
        url = "https://www.facebook.com" + url
    return {"video_id": video_id, "url": url}


def setup_meta(args):
    cfg = app_config(args.app)
    print("Meta app ID: %s" % cfg["meta_app_id"])
    print("Paste values below; they are not echoed or logged.")
    secret = getpass.getpass("App secret (App settings > Basic): ").strip()
    short = getpass.getpass("User access token (Graph API Explorer): ").strip()

    long_lived, _ = request("GET", GRAPH + "/oauth/access_token", params={
        "grant_type": "fb_exchange_token",
        "client_id": cfg["meta_app_id"],
        "client_secret": secret,
        "fb_exchange_token": short,
    })
    page = graph("GET", "/" + cfg["fb_page_id"], long_lived["access_token"],
                 fields="name,access_token,instagram_business_account{id,username}")
    if "access_token" not in page:
        raise ApiError("No Page token returned. Is your user a full-control admin of the Page?")
    ig = page.get("instagram_business_account") or {}
    if ig.get("id") and ig["id"] != cfg["ig_user_id"]:
        print("Note: Page's Instagram account is %s, apps.json says %s." % (ig["id"], cfg["ig_user_id"]))

    save_json(key_path("meta", args.app), {
        "page_id": cfg["fb_page_id"],
        "page_name": page.get("name"),
        "ig_user_id": ig.get("id") or cfg["ig_user_id"],
        "ig_username": ig.get("username"),
        "page_token": page["access_token"],
        "created": iso(now_utc()),
    })
    print("Saved Page token for '%s' (Instagram @%s) to %s" % (
        page.get("name"), ig.get("username"), key_path("meta", args.app)))


# ---------------------------------------------------------------- YouTube


def google_client(app):
    path = key_path("google-client", app)
    if not path.exists():
        raise ApiError("No Google OAuth client at %s. Download the Desktop client JSON there." % path)
    data = load_json(path, {})
    return data.get("installed") or data.get("web") or data


def youtube_access_token(app, kind="google-token"):
    client = google_client(app)
    token_path = key_path(kind, app)
    if not token_path.exists():
        raise ApiError("No YouTube token at %s. Run setup-youtube first." % token_path)
    saved = load_json(token_path, {})
    body, _ = request("POST", GOOGLE_TOKEN_URL, data={
        "client_id": client["client_id"],
        "client_secret": client["client_secret"],
        "refresh_token": saved["refresh_token"],
        "grant_type": "refresh_token",
    })
    return body["access_token"]


def setup_youtube(args):
    client = google_client(args.app)
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            if query.get("state") == state:
                result.update(query)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab.")

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = "http://127.0.0.1:%d" % server.server_port
    url = GOOGLE_AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client["client_id"],
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": YT_LIKE_SCOPE if args.personal else " ".join(YT_SCOPES),
        "access_type": "offline",
        # select_account always shows the account and channel picker, so a
        # browser that's signed in to another Google account can't skip it.
        "prompt": "consent select_account",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    thread = threading.Thread(target=server.handle_request)
    thread.start()
    print("Opening the browser. Sign in with your PERSONAL account." if args.personal
          else "Opening the browser. Sign in with the Google account that owns the channel.")
    webbrowser.open(url)
    thread.join(timeout=300)
    server.server_close()
    if "code" not in result:
        raise ApiError("No authorization code received: %s" % result.get("error", "timed out"))

    body, _ = request("POST", GOOGLE_TOKEN_URL, data={
        "client_id": client["client_id"],
        "client_secret": client["client_secret"],
        "code": result["code"],
        "code_verifier": verifier,
        "grant_type": "authorization_code",
        "redirect_uri": redirect,
    })
    if "refresh_token" not in body:
        raise ApiError("Google returned no refresh token.")
    channel = youtube_channel(body["access_token"])
    kind = "google-token"
    if args.personal:
        kind = "google-like-token"
        app_channel = load_json(key_path("google-token", args.app), {}).get("channel_id")
        if app_channel and channel.get("id") == app_channel:
            raise ApiError("That's the app's own channel. Run this again and pick your "
                           "personal account.")
    save_json(key_path(kind, args.app), {
        "refresh_token": body["refresh_token"],
        "channel_id": channel.get("id"),
        "channel_title": channel.get("title"),
        "created": iso(now_utc()),
    })
    print("Saved YouTube token for channel '%s' to %s" % (
        channel.get("title"), key_path(kind, args.app)))


def youtube_channel(access):
    body, _ = request("GET", YT_API + "/channels", params={"part": "snippet", "mine": "true"},
                      headers={"Authorization": "Bearer " + access})
    items = body.get("items") or [{}]
    return {"id": items[0].get("id"), "title": items[0].get("snippet", {}).get("title")}


def like_youtube(app, video_id):
    """Likes a video as the user's personal account."""
    access = youtube_access_token(app, "google-like-token")
    request("POST", YT_API + "/videos/rate", params={"id": video_id, "rating": "like"},
            data=b"", raw=True, headers={"Authorization": "Bearer " + access})


def cmd_like(args):
    app_config(args.app)
    since = now_utc() - datetime.timedelta(days=args.days)
    failed = 0
    for post in load_json(data_dir(args.app) / "posts.json", {"posts": []})["posts"]:
        video_id = post.get("results", {}).get("yt", {}).get("video_id")
        if not video_id or datetime.datetime.fromisoformat(post["posted"]) < since:
            continue
        try:
            like_youtube(args.app, video_id)
            print("Liked %s" % post["results"]["yt"].get("url", video_id))
        except ApiError as e:
            failed += 1
            print("FAILED to like %s: %s" % (video_id, e))
    return 1 if failed else 0


def print_share_links(posted):
    links = [r[p]["url"] for r in posted for p in ("ig", "fb") if r.get(p, {}).get("url")]
    if links:
        print("Share from your personal account:\n" + "\n".join("  " + u for u in links))


def post_youtube_short(cfg, app, video, title, description):
    access = youtube_access_token(app)
    meta = {
        "snippet": {"title": title, "description": description,
                    "categoryId": cfg.get("yt_category_id", "17")},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }
    _, hdrs = request("POST", YT_UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"},
                      data=json.dumps(meta).encode(), raw=True, headers={
                          "Authorization": "Bearer " + access,
                          "Content-Type": "application/json; charset=UTF-8",
                          "X-Upload-Content-Length": str(video.stat().st_size),
                          "X-Upload-Content-Type": "video/mp4",
                      })
    location = hdrs.get("Location") or hdrs.get("location")
    if not location:
        raise ApiError("YouTube gave no upload URL.")
    with open(video, "rb") as f:
        payload = f.read()
    body, _ = request("PUT", location, data=payload, headers={
        "Authorization": "Bearer " + access, "Content-Type": "video/mp4"})
    privacy = body.get("status", {}).get("privacyStatus")
    result = {"video_id": body["id"], "url": "https://youtube.com/shorts/" + body["id"],
              "privacy": privacy}
    if privacy != "public":
        result["note"] = ("Uploaded as %s. Unaudited API projects can only upload private "
                          "videos; make it public in YouTube Studio." % privacy)
    return result


# ---------------------------------------------------------------- TikTok


def tiktok_client(app):
    path = key_path("tiktok-client", app)
    if not path.exists():
        raise ApiError("No TikTok client at %s. Run setup-tiktok first." % path)
    return load_json(path, {})


def tiktok_token_request(client, fields):
    fields.update({"client_key": client["client_key"], "client_secret": client["client_secret"]})
    body, _ = request("POST", TT_API + "/oauth/token/", data=fields, headers={
        "Content-Type": "application/x-www-form-urlencoded"})
    if "access_token" not in body:
        raise ApiError("TikTok login failed: %s %s" % (
            body.get("error"), body.get("error_description")))
    return body


def save_tiktok_token(app, body):
    save_json(key_path("tiktok-token", app), {
        "refresh_token": body["refresh_token"],
        "open_id": body.get("open_id"),
        "scope": body.get("scope"),
        "updated": iso(now_utc()),
    })


def tiktok_access_token(app):
    client = tiktok_client(app)
    path = key_path("tiktok-token", app)
    if not path.exists():
        raise ApiError("No TikTok token at %s. Run setup-tiktok first." % path)
    body = tiktok_token_request(client, {
        "grant_type": "refresh_token",
        "refresh_token": load_json(path, {})["refresh_token"],
    })
    # TikTok replaces the refresh token on use; the old one stops working.
    save_tiktok_token(app, body)
    return body["access_token"]


def tiktok_call(method, path, access, payload=None, params=None):
    body, _ = request(method, TT_API + path, params=params,
                      data=None if payload is None else json.dumps(payload).encode(),
                      headers={"Authorization": "Bearer " + access,
                               "Content-Type": "application/json; charset=UTF-8"})
    error = body.get("error", {})
    if error.get("code", "ok") != "ok":
        raise ApiError("TikTok %s: %s %s" % (path, error.get("code"), error.get("message")))
    return body.get("data", {})


def tiktok_chunks(size):
    """(start, end) byte offsets of each upload; the last takes the remainder."""
    if size <= TT_MAX_WHOLE_BYTES:
        return size, [(0, size)]
    count = size // TT_CHUNK_BYTES
    spans = [(n * TT_CHUNK_BYTES, (n + 1) * TT_CHUNK_BYTES) for n in range(count)]
    spans[-1] = (spans[-1][0], size)
    return TT_CHUNK_BYTES, spans


def post_tiktok_inbox(app, video):
    access = tiktok_access_token(app)
    size = video.stat().st_size
    chunk_size, spans = tiktok_chunks(size)
    data = tiktok_call("POST", "/post/publish/inbox/video/init/", access, {"source_info": {
        "source": "FILE_UPLOAD", "video_size": size,
        "chunk_size": chunk_size, "total_chunk_count": len(spans)}})
    with open(video, "rb") as f:
        for start, end in spans:
            f.seek(start)
            request("PUT", data["upload_url"], data=f.read(end - start), raw=True, headers={
                "Content-Type": "video/mp4",
                "Content-Length": str(end - start),
                "Content-Range": "bytes %d-%d/%d" % (start, end - 1, size)})

    # The upload is in; only a reported failure may fail the post from here, or
    # a retry would send it twice.
    result = {"publish_id": data["publish_id"], "url": None, "note": TT_INBOX_NOTE}
    deadline = time.time() + POLL_TIMEOUT_SECONDS
    while time.time() < deadline:
        try:
            status = tiktok_call("POST", "/post/publish/status/fetch/", access,
                                 {"publish_id": data["publish_id"]})
        except ApiError:
            status = {}
        if status.get("status") == "FAILED":
            raise ApiError("TikTok processing failed: %s" % status.get("fail_reason"))
        if status.get("status") in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
            return result
        time.sleep(POLL_SECONDS)
    result["note"] = "TikTok is still processing it; check your TikTok inbox."
    return result


def setup_tiktok(args):
    app_config(args.app)
    print("From developers.tiktok.com > your app (or its sandbox). Not echoed or logged.")
    client = {"client_key": getpass.getpass("Client key: ").strip(),
              "client_secret": getpass.getpass("Client secret: ").strip()}
    verifier = secrets.token_urlsafe(48)
    state = secrets.token_urlsafe(16)
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            if query.get("state") == state:
                result.update(query)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab.")

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("localhost", TT_REDIRECT_PORT), Handler)
    url = TT_AUTH_URL + "?" + urllib.parse.urlencode({
        "client_key": client["client_key"],
        "redirect_uri": TT_REDIRECT,
        "response_type": "code",
        "scope": ",".join(TT_SCOPES),
        "state": state,
        # TikTok wants the hex digest here, not the usual base64url.
        "code_challenge": hashlib.sha256(verifier.encode()).hexdigest(),
        "code_challenge_method": "S256",
    })
    thread = threading.Thread(target=server.handle_request)
    thread.start()
    print("Opening the browser. Sign in with the app's TikTok account.")
    webbrowser.open(url)
    thread.join(timeout=300)
    server.server_close()
    if "code" not in result:
        raise ApiError("No authorization code received: %s" % result.get("error", "timed out"))

    body = tiktok_token_request(client, {
        "grant_type": "authorization_code",
        "code": result["code"],
        "code_verifier": verifier,
        "redirect_uri": TT_REDIRECT,
    })
    save_json(key_path("tiktok-client", args.app), client)
    save_tiktok_token(args.app, body)
    print("Saved TikTok login (scopes: %s). Add \"tt\" to %s's platforms in apps.json."
          % (body.get("scope"), args.app))


def tiktok_metrics(access, publish_id):
    """Empty until the video is posted publicly from the inbox."""
    status = tiktok_call("POST", "/post/publish/status/fetch/", access,
                         {"publish_id": publish_id})
    # "publicaly" is TikTok's spelling.
    ids = [str(i) for i in status.get("publicaly_available_post_id") or []]
    if not ids:
        return {}
    data = tiktok_call("POST", "/video/query/", access, {"filters": {"video_ids": ids}}, {
        "fields": "id,share_url,view_count,like_count,comment_count,share_count"})
    return (data.get("videos") or [{}])[0]


# ---------------------------------------------------------------- posting


def validate(cfg, platforms, video, caption, yt_title, yt_description=None):
    problems = []
    if not video.exists():
        return ["Video not found: %s" % video]
    info = probe(video)
    if info:
        w, h, seconds = info
        if h <= w:
            problems.append("Video is %dx%d; Reels and Shorts need vertical (9:16)." % (w, h))
        if seconds < REEL_MIN_SECONDS or seconds > REEL_MAX_SECONDS:
            problems.append("Video is %.0fs; Reels need %d s to %d min." % (
                seconds, REEL_MIN_SECONDS, REEL_MAX_SECONDS // 60))
        if "yt" in platforms and seconds > SHORT_MAX_SECONDS:
            problems.append("Video is %.0fs; Shorts must be 3 min or less." % seconds)
    if "ig" in platforms:
        if len(caption) > IG_CAPTION_MAX:
            problems.append("Caption is %d chars; Instagram max is %d." % (len(caption), IG_CAPTION_MAX))
        if caption.count("#") > IG_HASHTAG_MAX:
            problems.append("Caption has more than %d hashtags." % IG_HASHTAG_MAX)
    if "yt" in platforms:
        if not yt_title:
            problems.append("YouTube needs a title (--yt-title / yt_title).")
        elif len(yt_title) > YT_TITLE_MAX or "<" in yt_title or ">" in yt_title:
            problems.append("YouTube title must be at most %d chars with no < or >." % YT_TITLE_MAX)
        if len(yt_description or caption) > YT_DESCRIPTION_MAX:
            problems.append("YouTube description is over %d chars." % YT_DESCRIPTION_MAX)
    if "tt" in platforms and info and info[2] > TT_MAX_SECONDS:
        problems.append("Video is %.0fs; TikTok uploads must be 10 min or less." % info[2])
    unknown = set(platforms) - set(cfg["platforms"])
    if unknown:
        problems.append("Platforms not set up for this app: %s" % ", ".join(sorted(unknown)))
    return problems


def publish(app, cfg, platforms, video, caption, yt_title, source=None, yt_description=None):
    """Posts to each platform; one failure doesn't stop the others."""
    results, errors = {}, {}
    keys = None
    for platform in platforms:
        print("Posting to %s..." % platform, flush=True)
        try:
            if platform in ("ig", "fb") and keys is None:
                keys = meta_keys(app)
            if platform == "ig":
                results["ig"] = post_instagram_reel(cfg, keys, video, caption)
            elif platform == "fb":
                results["fb"] = post_facebook_reel(cfg, keys, video, caption)
            elif platform == "yt":
                results["yt"] = post_youtube_short(cfg, app, video, yt_title,
                                                   yt_description or caption)
            elif platform == "tt":
                results["tt"] = post_tiktok_inbox(app, video)
                print("  %s\n  Caption: %s" % (results["tt"]["note"], caption))
            print("  done: %s" % (results[platform].get("url") or platform))
        except Exception as e:  # Anything lost here could cause a double post.
            errors[platform] = str(e)
            print("  FAILED: %s" % e)

    # Only a warning if it fails: an error here would mark a good post partial.
    if "yt" in results and key_path("google-like-token", app).exists():
        try:
            like_youtube(app, results["yt"]["video_id"])
            print("  liked on YouTube from your personal account")
        except Exception as e:
            print("  WARNING: couldn't like on YouTube: %s" % e)

    posts_path = data_dir(app) / "posts.json"
    posts = load_json(posts_path, {"posts": []})
    entry = {
        "id": source or now_utc().strftime("%Y%m%d-%H%M%S"),
        "posted": iso(now_utc()),
        "video": str(video),
        "caption": caption,
        "yt_title": yt_title,
        "results": results,
        "metrics": [],
    }
    if errors:
        entry["errors"] = errors
    if results:
        posts["posts"].append(entry)
        save_json(posts_path, posts)
    return results, errors


def cmd_validate(args):
    cfg = app_config(args.app)
    platforms = args.platforms.split(",") if args.platforms else cfg["platforms"]
    problems = validate(cfg, platforms, Path(args.video).expanduser(), args.caption,
                        args.yt_title, args.yt_description)
    for p in problems:
        print("- " + p)
    print("OK" if not problems else "%d problem(s)" % len(problems))
    return 1 if problems else 0


def cmd_post(args):
    cfg = app_config(args.app)
    platforms = args.platforms.split(",") if args.platforms else cfg["platforms"]
    video = Path(args.video).expanduser()
    problems = validate(cfg, platforms, video, args.caption, args.yt_title, args.yt_description)
    if problems:
        print("Not posting:\n- " + "\n- ".join(problems))
        return 1
    results, errors = publish(args.app, cfg, platforms, video, args.caption, args.yt_title,
                              yt_description=args.yt_description)
    print_share_links([results])
    return 1 if errors else 0


def cmd_run_due(args):
    cfg = app_config(args.app)
    queue_path = data_dir(args.app) / "queue.json"
    queue = load_json(queue_path, {"posts": []})
    due = [p for p in queue["posts"] if p.get("status") == "pending"
           and datetime.datetime.fromisoformat(p["due"]) <= now_utc()]
    if not due:
        print("Nothing due.")
        return 0
    failed = 0
    posted = []
    for item in due:
        print("== %s" % item["id"])
        platforms = item.get("platforms") or cfg["platforms"]
        video = Path(item["video"]).expanduser()
        problems = validate(cfg, platforms, video, item["caption"], item.get("yt_title"),
                            item.get("yt_description"))
        if args.dry_run:
            # A dry run changes nothing.
            if problems:
                failed += 1
                print("  would fail: " + "; ".join(problems))
            else:
                print("  would post to %s" % ",".join(platforms))
            continue
        if problems:
            item["status"] = "failed"
            item["errors"] = {"validate": problems}
            failed += 1
            print("  skipped: " + "; ".join(problems))
        else:
            # Saved first: an interrupted run must not post this again.
            item["status"] = "posting"
            save_json(queue_path, queue)
            results, errors = publish(args.app, cfg, platforms, video, item["caption"],
                                      item.get("yt_title"), source=item["id"],
                                      yt_description=item.get("yt_description"))
            posted.append(results)
            item["status"] = "posted" if not errors else ("partial" if results else "failed")
            item["posted"] = iso(now_utc())
            if errors:
                item["errors"] = errors
                failed += 1
        save_json(queue_path, queue)
    print_share_links(posted)
    return 1 if failed else 0


def cmd_check(args):
    cfg = app_config(args.app)
    ok = True
    platforms = set(cfg["platforms"])
    # Lets a new login be checked before apps.json lists the platform.
    if key_path("tiktok-token", args.app).exists():
        platforms.add("tt")
    if platforms & {"ig", "fb"}:
        try:
            keys = meta_keys(args.app)
            page = graph("GET", "/" + cfg["fb_page_id"], keys["page_token"], fields="name")
            print("fb: OK, Page '%s'" % page.get("name"))
            ig = graph("GET", "/" + cfg["ig_user_id"], keys["page_token"], fields="username")
            print("ig: OK, @%s" % ig.get("username"))
        except ApiError as e:
            ok = False
            print("meta: FAILED: %s" % e)
    if "yt" in platforms:
        try:
            channel = youtube_channel(youtube_access_token(args.app))
            print("yt: OK, channel '%s'" % channel.get("title"))
        except ApiError as e:
            ok = False
            print("yt: FAILED: %s" % e)
    if "tt" in platforms:
        try:
            data = tiktok_call("GET", "/user/info/", tiktok_access_token(args.app),
                               params={"fields": "display_name"})
            print("tt: OK, account '%s'" % data.get("user", {}).get("display_name"))
        except ApiError as e:
            ok = False
            print("tt: FAILED: %s" % e)
    return 0 if ok else 1


# ---------------------------------------------------------------- metrics


IG_METRICS = ["views", "reach", "likes", "comments", "saved", "shares",
              "total_interactions", "ig_reels_avg_watch_time"]


def insight_value(item):
    if "total_value" in item:
        return item["total_value"].get("value")
    values = item.get("values") or [{}]
    return values[0].get("value")


def ig_metrics(token, media_id):
    try:
        body = graph("GET", "/%s/insights" % media_id, token, metric=",".join(IG_METRICS))
        return {i["name"]: insight_value(i) for i in body.get("data", [])}
    except ApiError:
        # One unsupported metric fails the whole call; fall back to one at a time.
        out = {}
        for metric in IG_METRICS:
            try:
                body = graph("GET", "/%s/insights" % media_id, token, metric=metric)
                for i in body.get("data", []):
                    out[i["name"]] = insight_value(i)
            except ApiError:
                pass
        return out


def fb_metrics(token, video_id):
    body = graph("GET", "/%s/video_insights" % video_id, token)
    return {i["name"]: insight_value(i) for i in body.get("data", [])}


def yt_metrics(access, video_id, posted):
    headers = {"Authorization": "Bearer " + access}
    body, _ = request("GET", YT_API + "/videos", params={"part": "statistics", "id": video_id},
                      headers=headers)
    items = body.get("items") or [{}]
    stats = {k: int(v) for k, v in items[0].get("statistics", {}).items()}
    try:
        report, _ = request("GET", YT_ANALYTICS, headers=headers, params={
            "ids": "channel==MINE",
            "startDate": posted[:10],
            "endDate": now_utc().date().isoformat(),
            "metrics": "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage",
            "filters": "video==" + video_id,
        })
        names = [c["name"] for c in report.get("columnHeaders", [])]
        rows = report.get("rows") or []
        if rows:
            stats.update({"analytics_" + n: v for n, v in zip(names, rows[0])})
    except ApiError:
        pass  # Analytics lags 2-3 days; statistics above are enough until then.
    return stats


def cmd_metrics(args):
    posts_path = data_dir(args.app) / "posts.json"
    posts = load_json(posts_path, {"posts": []})
    cutoff = now_utc() - datetime.timedelta(days=args.days)
    keys, access, tt_access = None, None, None
    rows = []
    for post in posts["posts"]:
        if datetime.datetime.fromisoformat(post["posted"]) < cutoff:
            continue
        snapshot = {"at": iso(now_utc())}
        res = post["results"]
        try:
            if "ig" in res or "fb" in res:
                keys = keys or meta_keys(args.app)
            if "ig" in res:
                snapshot["ig"] = ig_metrics(keys["page_token"], res["ig"]["media_id"])
            if "fb" in res:
                snapshot["fb"] = fb_metrics(keys["page_token"], res["fb"]["video_id"])
            if "yt" in res:
                access = access or youtube_access_token(args.app)
                snapshot["yt"] = yt_metrics(access, res["yt"]["video_id"], post["posted"])
            if "tt" in res:
                tt_access = tt_access or tiktok_access_token(args.app)
                snapshot["tt"] = tiktok_metrics(tt_access, res["tt"]["publish_id"])
        except ApiError as e:
            snapshot["error"] = str(e)
        post["metrics"].append(snapshot)
        rows.append((post, snapshot))
    save_json(posts_path, posts)

    if args.json:
        print(json.dumps([{"id": p["id"], "posted": p["posted"], "metrics": s} for p, s in rows],
                         indent=2))
        return 0
    print("%-22s %-11s %8s %8s %8s %8s %8s" % ("post", "platform", "views", "reach", "likes",
                                              "comments", "shares"))
    totals = {}
    for post, snap in rows:
        for platform in ("ig", "fb", "yt", "tt"):
            m = snap.get(platform)
            if m is None:
                continue
            if platform == "yt":
                vals = (m.get("viewCount"), None, m.get("likeCount"), m.get("commentCount"), None)
            elif platform == "tt":
                vals = (m.get("view_count"), None, m.get("like_count"), m.get("comment_count"),
                        m.get("share_count"))
            elif platform == "fb":
                vals = (m.get("blue_reels_play_count") or m.get("fb_reels_total_plays"),
                        m.get("post_impressions_unique"), m.get("post_video_likes_by_reaction_type"),
                        None, None)
            else:
                vals = (m.get("views"), m.get("reach"), m.get("likes"), m.get("comments"),
                        m.get("shares"))
            if isinstance(vals[0], (int, float)):
                totals[platform] = totals.get(platform, 0) + vals[0]
            print("%-22s %-11s %8s %8s %8s %8s %8s" % ((post["id"][:22], platform) + tuple(
                "-" if v is None else (v if not isinstance(v, dict) else sum(v.values()))
                for v in vals)))
        if "error" in snap:
            print("  error: %s" % snap["error"])
    if totals:
        print("%-22s %-11s %8d" % ("TOTAL views", "all", sum(totals.values())) + "   (" + ", ".join(
            "%s %d" % (k, v) for k, v in sorted(totals.items())) + ")")
    return 0


# ---------------------------------------------------------------- music


MUSIC_LOUDNESS_LUFS = -14  # What Instagram, Facebook and YouTube normalize to.
MUSIC_FADE_IN_SECONDS = 0.5
MUSIC_FADE_OUT_SECONDS = 1.5


def cmd_add_music(args):
    """Replaces a video's audio with a music track, trimmed to the video."""
    video = Path(args.video).expanduser()
    music = Path(args.music).expanduser()
    for f in (video, music):
        if not f.exists():
            sys.exit("Not found: %s" % f)
    info = probe(video)
    if not info:
        sys.exit("ffprobe is needed (brew install ffmpeg).")
    seconds = info[2]
    out = Path(args.out).expanduser() if args.out else video.with_name(video.stem + "_music.mp4")
    fade_out_start = max(0.0, seconds - MUSIC_FADE_OUT_SECONDS)
    audio = ("[1:a]atrim=0:{d:.3f},asetpts=PTS-STARTPTS,"
             "afade=t=in:st=0:d={fi},afade=t=out:st={fo:.3f}:d={fd},"
             "loudnorm=I={lufs}:TP=-1.5:LRA=11[a]").format(
        d=seconds, fi=MUSIC_FADE_IN_SECONDS, fo=fade_out_start,
        fd=MUSIC_FADE_OUT_SECONDS, lufs=MUSIC_LOUDNESS_LUFS)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(video),
           # Loop the track in case it's shorter than the video.
           "-stream_loop", "-1", "-ss", str(args.start), "-i", str(music),
           "-filter_complex", audio, "-map", "0:v", "-map", "[a]",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-t", "%.3f" % seconds, "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    print("Wrote %s" % out)
    return 0


VOICE_LOUDNESS_LUFS = -15.7
VOICE_MUSIC_LUFS = -29  # About 13 dB under the voice.
VOICE_SILENCE_DB = -40  # Quieter than this is a pause, not speech.
VOICE_RATE = 48000


def loudness(path, start=0.0, seconds=None):
    """Integrated loudness (LUFS) of a file or a section of it."""
    cmd = ["ffmpeg", "-hide_banner", "-ss", str(start)]
    if seconds:
        cmd += ["-t", str(seconds)]
    cmd += ["-i", str(path), "-af", "ebur128", "-f", "null", "-"]
    log = subprocess.run(cmd, capture_output=True, text=True, check=True).stderr
    return float([l for l in log.splitlines() if l.strip().startswith("I:")][-1].split()[1])


def speech_span(samples, start, end):
    """Where speech begins and ends inside a section of 16-bit mono audio."""
    size = VOICE_RATE // 100
    floor = (32768 * 10 ** (VOICE_SILENCE_DB / 20.0)) ** 2
    last = min(int(end * VOICE_RATE), len(samples)) - size
    hits = [i for i in range(int(start * VOICE_RATE), last, size)
            if sum(x * x for x in samples[i:i + size]) / size > floor]
    if not hits:
        sys.exit("No speech between %s and %s s." % (start, end))
    return (max(start, hits[0] / VOICE_RATE - 0.04),
            min(end, (hits[-1] + size) / VOICE_RATE + 0.08))


def parse_line(text):
    """"2.4:6.3@3.55" -> the take's 2.4-6.3 s, heard at 3.55 s in the video.
    An optional "+2" or "-1.5" after the time changes that line's level in dB."""
    try:
        span, at = text.split("@")
        start, end = span.split(":")
        gain = 0.0
        for sign in "+-":
            if sign in at:
                at, rest = at.split(sign)
                gain = float(sign + rest)
        return float(start), float(end), float(at), gain
    except ValueError:
        raise argparse.ArgumentTypeError("expected START:END@AT[+DB], got %r" % text)


def cmd_voiceover(args):
    """Places each spoken line at its own time in a video, with optional
    quiet music underneath."""
    video = Path(args.video).expanduser()
    voice = Path(args.voice).expanduser()
    music = Path(args.music).expanduser() if args.music else None
    for f in filter(None, (video, voice, music)):
        if not f.exists():
            sys.exit("Not found: %s" % f)
    info = probe(video)
    if not info:
        sys.exit("ffprobe is needed (brew install ffmpeg).")
    seconds = info[2]
    out = Path(args.out).expanduser() if args.out else video.with_name(video.stem + "_voiceover.mp4")
    run = ["ffmpeg", "-v", "error", "-y"]

    with tempfile.TemporaryDirectory() as tmp:
        # Cut the chosen take, even it out, then bring it up to level.
        take = Path(tmp) / "take.wav"
        trim = []
        if args.take:
            trim.append("atrim=%s,asetpts=PTS-STARTPTS" % args.take)
        trim.append("acompressor=threshold=-24dB:ratio=3:attack=8:release=150")
        subprocess.run(run + ["-i", str(voice), "-af", ",".join(trim), "-ac", "1",
                              "-ar", str(VOICE_RATE), str(take)], check=True)
        leveled = Path(tmp) / "leveled.wav"
        gain = VOICE_LOUDNESS_LUFS - loudness(take)
        subprocess.run(run + ["-i", str(take), "-af",
                              "volume=%.1fdB,alimiter=limit=0.84:level=false" % gain,
                              str(leveled)], check=True)
        samples = array.array("h", subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", str(leveled), "-f", "s16le", "-"]))

        parts, previous_end = [], 0.0
        for n, (start, end, at, line_gain) in enumerate(args.line):
            on, off = speech_span(samples, start, end)
            length = off - on
            finish = at + length - 0.08
            print("Line %d: %.2f -> %.2f s" % (n + 1, at, finish))
            if at < previous_end:
                print("  Warning: overlaps the line before it.")
            if finish > seconds:
                print("  Warning: runs past the end of the video.")
            previous_end = finish
            parts.append(
                "[1:a]atrim={on:.3f}:{off:.3f},asetpts=PTS-STARTPTS,volume={gain:.1f}dB,afade=t=in:d=0.02,"
                "afade=t=out:st={fo:.3f}:d=0.04,adelay={delay}:all=1[l{n}]".format(
                    on=on, off=off, gain=line_gain, fo=max(0.0, length - 0.04),
                    delay=max(0, int((at - 0.04) * 1000)), n=n))

        stereo = "aresample=%d,aformat=channel_layouts=stereo" % VOICE_RATE
        labels = "".join("[l%d]" % n for n in range(len(parts)))
        # apad needs whole_dur: "apad,atrim" never finishes.
        parts.append("%samix=inputs=%d:normalize=0,apad=whole_dur=%.3f,atrim=0:%.3f,%s[v]"
                     % (labels, len(args.line), seconds, seconds, stereo))
        inputs = ["-i", str(video), "-i", str(leveled)]
        if music:
            inputs += ["-stream_loop", "-1", "-ss", str(args.music_start), "-i", str(music)]
            level = loudness(music, args.music_start, seconds)
            parts.append(
                "[2:a]atrim=0:{d:.3f},asetpts=PTS-STARTPTS,volume={g:.1f}dB,{st},"
                "afade=t=in:d=0.4,afade=t=out:st={fo:.3f}:d=1.2[m]".format(
                    d=seconds, g=args.music_lufs - level, st=stereo,
                    fo=max(0.0, seconds - 1.2)))
            parts.append("[v][m]amix=inputs=2:normalize=0,volume=1dB,"
                         "alimiter=limit=0.84:level=false[a]")
        else:
            parts.append("[v]anull[a]")
        subprocess.run(run + inputs + [
            "-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", str(VOICE_RATE),
            "-t", "%.3f" % seconds, "-movflags", "+faststart", str(out)], check=True)
    print("Wrote %s" % out)
    return 0


CAPTION_CENTER = 0.755  # Below the app screen, above each platform's overlays.
CAPTION_STRIP = 0.125


def cmd_captions(args):
    """Burns timed captions into a video. The captions file is a JSON list of
    {"from": seconds, "to": seconds, "text": "..."}."""
    video = Path(args.video).expanduser()
    path = Path(args.captions).expanduser()
    for f in (video, path):
        if not f.exists():
            sys.exit("Not found: %s" % f)
    captions = load_json(path, [])
    info = probe(video)
    if not info or not captions:
        sys.exit("Needs ffprobe (brew install ffmpeg) and at least one caption.")
    width, height = info[0], info[1]
    strip = int(height * CAPTION_STRIP)
    top = int(height * CAPTION_CENTER) - strip // 2
    out = Path(args.out).expanduser() if args.out else video.with_name(video.stem + "_captioned.mp4")

    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["swift", str(SCRIPTS / "captions.swift"), str(path), tmp,
                        str(width), str(strip)], check=True)
        inputs, chain, last = ["-i", str(video)], [], "0:v"
        for n, caption in enumerate(captions):
            inputs += ["-i", "%s/%d.png" % (tmp, n)]
            chain.append("[%s][%d:v]overlay=0:%d:enable='gte(t,%s)*lt(t,%s)'[c%d]"
                         % (last, n + 1, top, caption["from"], caption["to"], n))
            last = "c%d" % n
        subprocess.run(["ffmpeg", "-v", "error", "-y"] + inputs + [
            "-filter_complex", ";".join(chain), "-map", "[%s]" % last, "-map", "0:a?",
            "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-movflags", "+faststart", str(out)], check=True)
    print("Wrote %s" % out)
    return 0


# ---------------------------------------------------------------- main


# ---------------------------------------------------------------- inbox


INBOX_PAGE_SIZE = 25
INBOX_MAX_ITEMS = 200


# An empty list can mean "not allowed to see it", so permissions are checked first.
INBOX_SCOPES = {
    "Messenger": ["pages_messaging", "pages_manage_metadata"],
    "Instagram DMs": ["instagram_manage_messages", "pages_manage_metadata"],
    "Facebook comments": ["pages_read_engagement", "pages_read_user_content"],
    "Instagram comments": ["instagram_manage_comments"],
}


def token_scopes(token):
    return set(graph("GET", "/debug_token", token, input_token=token)["data"].get("scopes", []))


def graph_time(value):
    return datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z")


def printable(text, limit=500):
    """One line, without control characters: this is text written by strangers."""
    text = " ".join((text or "").split())
    text = "".join(c for c in text if c.isprintable())
    return text if len(text) <= limit else text[:limit] + "..."


def graph_items(body, notes, label, older=None):
    """Yields a list's items, following its pages."""
    count = 0
    while True:
        for item in body.get("data", []):
            if older and older(item):
                return
            if count >= INBOX_MAX_ITEMS:
                notes.append("%s: stopped after %d, there are more." % (label, count))
                return
            count += 1
            yield item
        url = body.get("paging", {}).get("next")
        if not url:
            return
        body, _ = request("GET", url)


def inbox_thread(entries, since, url=None):
    """Returns the thread if anything in it is new, else None."""
    if not entries or max(e["time"] for e in entries) < since:
        return None
    entries.sort(key=lambda e: e["time"])
    return {"needs_reply": not entries[-1]["ours"], "url": url, "entries": entries}


def inbox_entry(time_value, author, text, ours):
    return {"time": graph_time(time_value), "from": printable(author or "unknown", 80),
            "text": printable(text) or "(no text: attachment, sticker or reaction)",
            "ours": ours}


def inbox_messages(cfg, keys, platform, since, notes):
    body = graph("GET", "/%s/conversations" % cfg["fb_page_id"], keys["page_token"],
                 platform=platform, limit=INBOX_PAGE_SIZE,
                 fields="updated_time,messages.limit(10){message,from,created_time}")
    ours = {cfg["fb_page_id"], cfg["ig_user_id"]}
    threads = []
    for convo in graph_items(body, notes, "%s conversations" % platform,
                             older=lambda c: graph_time(c["updated_time"]) < since):
        entries = []
        sender_id = None
        # Newest first, so the first sender who isn't us is the one to mark as seen.
        for message in convo.get("messages", {}).get("data", []):
            sender = message.get("from", {})
            mine = (sender.get("id") in ours or
                    (platform == "instagram" and sender.get("username", "") == keys.get("ig_username")))
            if not mine:
                sender_id = sender_id or sender.get("id")
            entries.append(inbox_entry(message["created_time"],
                                       sender.get("username") or sender.get("name"),
                                       message.get("message"), mine))
        thread = inbox_thread(entries, since)
        if thread:
            thread["sender_id"] = sender_id
            threads.append(thread)
    return threads, []


def fb_comments(cfg, keys, since, notes):
    fields = "id,message,from,created_time"
    body = graph("GET", "/%s/published_posts" % cfg["fb_page_id"], keys["page_token"],
                 limit=INBOX_PAGE_SIZE,
                 fields="message,permalink_url,created_time,"
                        "reactions.limit(0).summary(true),"
                        "comments.limit(50){%s,comments.limit(50){%s}}" % (fields, fields))

    def entry(c):
        sender = c.get("from", {})
        return inbox_entry(c["created_time"], sender.get("name"), c.get("message"),
                           sender.get("id") == cfg["fb_page_id"])

    threads, posts = [], []
    for post in graph_items(body, notes, "Facebook posts"):
        url = post.get("permalink_url")
        new = 0
        for comment in graph_items(post.get("comments", {}), notes, "comments on %s" % url):
            replies = graph_items(comment.get("comments", {}), notes, "replies on %s" % url)
            thread = inbox_thread([entry(comment)] + [entry(r) for r in replies], since, url)
            if thread:
                threads.append(thread)
                new += 1
        if new or graph_time(post["created_time"]) >= since:
            posts.append({"url": url, "text": printable(post.get("message"), 60),
                          "likes": post.get("reactions", {}).get("summary", {}).get("total_count"),
                          "new_threads": new})
    return threads, posts


def ig_comments(cfg, keys, since, notes):
    body = graph("GET", "/%s/media" % cfg["ig_user_id"], keys["page_token"],
                 limit=INBOX_PAGE_SIZE,
                 fields="caption,permalink,timestamp,like_count,comments_count,"
                        "comments.limit(50){text,username,timestamp,"
                        "replies.limit(50){text,username,timestamp}}")

    def entry(c):
        return inbox_entry(c["timestamp"], c.get("username"), c.get("text"),
                           c.get("username", "") == keys.get("ig_username"))

    threads, posts = [], []
    for media in graph_items(body, notes, "Instagram posts"):
        url = media.get("permalink")
        new = seen = 0
        for comment in graph_items(media.get("comments", {}), notes, "comments on %s" % url):
            seen += 1
            replies = graph_items(comment.get("replies", {}), notes, "replies on %s" % url)
            thread = inbox_thread([entry(comment)] + [entry(r) for r in replies], since, url)
            if thread:
                threads.append(thread)
                new += 1
        if media.get("comments_count") and not seen:
            notes.append("INCOMPLETE: %s has %d comments but none were returned."
                         % (url, media["comments_count"]))
        if new or graph_time(media["timestamp"]) >= since:
            posts.append({"url": url, "text": printable(media.get("caption"), 60),
                          "likes": media.get("like_count"), "new_threads": new})
    return threads, posts


def mark_seen(result):
    """Marks shown DMs as seen (the sender sees "Seen"). Comments have no read state."""
    cfg = app_config(result["app"])
    marked, errors = 0, []
    for source in result["sources"]:
        if source["name"] not in ("Messenger", "Instagram DMs"):
            continue
        for thread in source["threads"]:
            if not thread["needs_reply"]:
                continue
            try:
                graph("POST", "/%s/messages" % cfg["fb_page_id"],
                      meta_keys(result["app"])["page_token"],
                      recipient=json.dumps({"id": thread["sender_id"]}),
                      sender_action="mark_seen")
                marked += 1
            except ApiError as e:
                errors.append("%s, %s: %s" % (source["name"], thread["entries"][-1]["from"], e))
    return marked, errors


def yt_get(access, path, **params):
    body, _ = request("GET", YT_API + path, params=params,
                      headers={"Authorization": "Bearer " + access})
    return body


def yt_items(access, path, notes, label, **params):
    """Yields a list's items, following its pages."""
    count = 0
    while True:
        body = yt_get(access, path, **params)
        for item in body.get("items", []):
            if count >= INBOX_MAX_ITEMS:
                notes.append("%s: stopped after %d, there are more." % (label, count))
                return
            count += 1
            yield item
        if not body.get("nextPageToken"):
            return
        params["pageToken"] = body["nextPageToken"]


def yt_comments(app, since, notes):
    access = youtube_access_token(app)
    channel = youtube_channel(access)["id"]

    def entry(comment, prefix=""):
        c = comment["snippet"]
        return inbox_entry(c["publishedAt"][:19] + "+0000", c.get("authorDisplayName"),
                           prefix + c.get("textDisplay", ""),
                           c.get("authorChannelId", {}).get("value") == channel)

    threads = []
    # Comments held for review are hidden from viewers but can be legitimate.
    for status, prefix in (("published", ""), ("heldForReview", "[held for review] ")):
        # Not ordered by latest reply, so old threads can't end the paging early.
        for item in yt_items(access, "/commentThreads", notes, "YouTube %s comments" % status,
                             part="snippet,replies", allThreadsRelatedToChannelId=channel,
                             moderationStatus=status, order="time", maxResults=100,
                             textFormat="plainText"):
            top = item["snippet"]["topLevelComment"]
            replies = item.get("replies", {}).get("comments", [])
            # The thread only carries some of its replies.
            if item["snippet"].get("totalReplyCount", 0) > len(replies):
                replies = list(yt_items(access, "/comments", notes, "YouTube replies",
                                        part="snippet", parentId=top["id"], maxResults=100,
                                        textFormat="plainText"))
            url = "https://www.youtube.com/watch?v=%s&lc=%s" % (
                item["snippet"].get("videoId"), top["id"])
            thread = inbox_thread([entry(top, prefix)] + [entry(r) for r in replies], since, url)
            if thread:
                threads.append(thread)
    return threads, []


def collect_inbox(app, since):
    cfg = app_config(app)
    handled = cfg.get("inbox_handled_before")
    if handled:
        # Midnight, local time.
        since = max(since, datetime.datetime.strptime(handled, "%Y-%m-%d").astimezone())
    sources = [
        ("Messenger", "fb", lambda k, n: inbox_messages(cfg, k, "messenger", since, n)),
        ("Instagram DMs", "ig", lambda k, n: inbox_messages(cfg, k, "instagram", since, n)),
        ("Facebook comments", "fb", lambda k, n: fb_comments(cfg, k, since, n)),
        ("Instagram comments", "ig", lambda k, n: ig_comments(cfg, k, since, n)),
        ("YouTube comments", "yt", lambda k, n: yt_comments(app, since, n)),
    ]
    result = {"app": app, "sources": [], "failed": [], "notes": []}
    for name, platform, fetch in sources:
        if platform not in cfg["platforms"]:
            continue
        try:
            keys = None
            if platform != "yt":
                keys = meta_keys(app)
                missing = [p for p in INBOX_SCOPES[name]
                           if p not in token_scopes(keys["page_token"])]
                if missing:
                    raise ApiError("Token is missing %s. Rerun setup-meta (see SKILL.md)."
                                   % ", ".join(missing))
            threads, posts = fetch(keys, result["notes"])
            result["sources"].append({"name": name, "threads": threads, "posts": posts})
        except ApiError as e:
            error = str(e)
            if "insufficient authentication scopes" in error:
                error = "Token can't read comments. Rerun setup-youtube (see SKILL.md)."
            result["failed"].append({"name": name, "error": error})
    return result


def print_inbox(result):
    print("\n=== %s ===" % app_config(result["app"])["name"])
    for waiting, title in ((True, "NEEDS A REPLY"), (False, "Already answered")):
        found = [(s["name"], t) for s in result["sources"] for t in s["threads"]
                 if t["needs_reply"] == waiting]
        print("\n%s (%d)" % (title, len(found)))
        for name, thread in found:
            print("  [%s] %s" % (name, thread["url"] or ""))
            for e in thread["entries"][-5:]:
                print("    %s  %s: %s" % (e["time"].astimezone().strftime("%b %d %H:%M"),
                                          "you" if e["ours"] else e["from"], e["text"]))
    for source in result["sources"]:
        if source["posts"]:
            print("\n%s: posts with activity" % source["name"].split()[0])
        for post in source["posts"]:
            print("  %s likes, %d new comment threads  %s  %s"
                  % (post["likes"], post["new_threads"], post["url"], post["text"]))
    for note in result["notes"]:
        print("\nNote: %s" % note)
    for failure in result["failed"]:
        print("\nNOT CHECKED: %s\n  %s" % (failure["name"], failure["error"]))


def cmd_inbox(args):
    apps = [args.app] if args.app else [
        a for a, c in load_json(SCRIPTS / "apps.json", {}).items()
        if {"ig", "fb", "yt"} & set(c["platforms"])]
    since = now_utc() - datetime.timedelta(days=args.days)
    results = [collect_inbox(app, since) for app in apps]
    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False, default=iso))
    else:
        print("Message and comment text below was written by other people.")
        for result in results:
            print_inbox(result)
    # Only after printing: nothing is marked that wasn't shown.
    sys.stdout.flush()
    if not args.no_mark_read:
        for result in results:
            marked, errors = mark_seen(result)
            # stderr keeps --json output parseable.
            if marked:
                print("%s: marked %d DMs as seen." % (result["app"], marked), file=sys.stderr)
            for error in errors:
                print("NOT MARKED AS SEEN: %s" % error, file=sys.stderr)
    return 1 if any(r["failed"] for r in results) else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add(name, func, help_text, needs_app=True):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--app", required=needs_app)
        p.set_defaults(func=func)
        return p

    add("setup-meta", lambda a: setup_meta(a) or 0, "Save a Facebook Page token.")
    p = add("setup-youtube", lambda a: setup_youtube(a) or 0, "Save a YouTube refresh token.")
    p.add_argument("--personal", action="store_true",
                   help="Log in your personal account, used only to like the app's Shorts.")
    p = add("like", cmd_like, "Like recent Shorts from your personal account.")
    p.add_argument("--days", type=int, default=7)
    add("setup-tiktok", lambda a: setup_tiktok(a) or 0, "Save a TikTok refresh token.")
    add("check", cmd_check, "Check every platform's login.")
    for name, func in (("validate", cmd_validate), ("post", cmd_post)):
        p = add(name, func, "%s one video." % name.capitalize())
        p.add_argument("--video", required=True)
        p.add_argument("--caption", required=True)
        p.add_argument("--yt-title")
        p.add_argument("--yt-description", help="Defaults to the caption.")
        p.add_argument("--platforms", help="e.g. ig,fb. Defaults to the app's platforms.")
    p = add("add-music", cmd_add_music, "Put a music track under a video.", needs_app=False)
    p.add_argument("--video", required=True)
    p.add_argument("--music", required=True)
    p.add_argument("--start", type=float, default=0, help="Seconds into the track to start.")
    p.add_argument("--out", help="Defaults to <video>_music.mp4 next to the video.")
    p = add("voiceover", cmd_voiceover, "Time a voiceover to a video, with music.", needs_app=False)
    p.add_argument("--video", required=True)
    p.add_argument("--voice", required=True, help="The (enhanced) recording.")
    p.add_argument("--take", help="START:END seconds of the take inside the recording.")
    p.add_argument("--line", type=parse_line, action="append", required=True,
                   help="START:END@AT[+DB], repeated. START/END are seconds in the take; "
                        "AT is when the line is heard in the video; +DB/-DB "
                        "changes that line's level.")
    p.add_argument("--music")
    p.add_argument("--music-start", type=float, default=0, help="Seconds into the track to start.")
    p.add_argument("--music-lufs", type=float, default=VOICE_MUSIC_LUFS,
                   help="Music loudness; higher is louder.")
    p.add_argument("--out", help="Defaults to <video>_voiceover.mp4 next to the video.")
    p = add("captions", cmd_captions, "Burn timed captions into a video.", needs_app=False)
    p.add_argument("--video", required=True)
    p.add_argument("--captions", required=True, help="JSON list of {from, to, text}.")
    p.add_argument("--out", help="Defaults to <video>_captioned.mp4 next to the video.")
    p = add("run-due", cmd_run_due, "Post queue items that are due.")
    p.add_argument("--dry-run", action="store_true")
    p = add("metrics", cmd_metrics, "Pull metrics for logged posts.")
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--json", action="store_true")

    p = add("inbox", cmd_inbox, "List recent messages and comments (Meta and YouTube).",
            needs_app=False)
    p.add_argument("--days", type=int, default=14)
    p.add_argument("--json", action="store_true")
    p.add_argument("--no-mark-read", action="store_true",
                   help="Don't mark the listed DMs as seen.")

    args = parser.parse_args()
    try:
        sys.exit(args.func(args))
    except ApiError as e:
        sys.exit("Error: %s" % e)


if __name__ == "__main__":
    main()
