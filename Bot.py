import html
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
GH_TOKEN = os.environ["GH_TOKEN"].strip()
GH_OWNER = os.environ.get("GH_OWNER", "dunzprime7777-byte").strip()
GH_REPO = os.environ.get("GH_REPO", "flutter-apk-bot").strip()

TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"
REPO_URL = f"https://github.com/{GH_OWNER}/{GH_REPO}"
GH_DISPATCH = (
    f"https://api.github.com/repos/{GH_OWNER}/{GH_REPO}"
    "/actions/workflows/build-zip-apk.yml/dispatches"
)
GH_RUNS = (
    f"https://api.github.com/repos/{GH_OWNER}/{GH_REPO}"
    "/actions/runs?per_page=3"
)
GH_HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {GH_TOKEN}",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "flutter-apk-bot",
}
PENDING = {}

START_TEXT = (
    "⚡ <b>FLUTTER CLOUD BUILDER</b>\n"
    "━━━━━━━━━━━━━━━━━━\n"
    "🟢 <b>Engine:</b> GitHub Actions (Ubuntu Cloud)\n"
    "📦 <b>Input:</b> File <code>.zip</code> Flutter (maks 20 MB)\n"
    "🎉 <b>Output:</b> File <code>.apk</code> langsung ke chat\n\n"
    "Cukup <b>upload file <code>.zip</code></b> project Flutter kamu ke sini, "
    "lalu pilih mode build dari tombol yang muncul."
)
START_KB = {
    "inline_keyboard": [
        [
            {"text": "📊 Status Build", "callback_data": "ui:status"},
            {"text": "📖 Panduan", "callback_data": "ui:guide"},
        ],
        [{"text": "🔗 Buka GitHub Repo", "url": REPO_URL}],
    ]
}
GUIDE_TEXT = (
    "📖 <b>PANDUAN CEPAT</b>\n"
    "━━━━━━━━━━━━━━━━━━\n"
    "1️⃣ Pastikan <code>.zip</code> berisi <code>pubspec.yaml</code> &amp; <code>lib/</code>.\n"
    "2️⃣ Hapus <code>build/</code> &amp; <code>.dart_tool/</code> agar &lt; 20 MB.\n"
    "3️⃣ Upload <code>.zip</code> ke chat ini &amp; pilih mode:\n"
    "   • <b>ARM64</b> — ringan &amp; rekomendasi\n"
    "   • <b>Universal</b> — semua arsitektur HP\n"
    "   • <b>Debug</b> — testing cepat\n"
    "4️⃣ Pantau animasi progress live sampai APK mendarat! 🎉"
)


def http_json(url, method="GET", headers=None, payload=None, timeout=25):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    hdrs = dict(headers or {})
    if data is not None and "Content-Type" not in hdrs:
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")
        try:
            parsed = json.loads(body) if body else {}
        except Exception:
            parsed = {"raw": body}
        return e.code, parsed
    except Exception as e:
        return 0, {"raw": str(e)}


def tg(method, payload):
    _, res = http_json(f"{TG_API}/{method}", "POST", payload=payload, timeout=20)
    return res


def hsize(n):
    for u in ["B", "KB", "MB", "GB"]:
        if n < 1024:
            return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} TB"


def get_status():
    code, res = http_json(GH_RUNS, "GET", headers=GH_HEADERS, timeout=15)
    if code != 200:
        return f"⚠️ Gagal cek GitHub (HTTP {code})."
    runs = res.get("workflow_runs", [])
    if not runs:
        return "📊 <b>STATUS</b>\n━━━━━━━━━━━━━━━━━━\nBelum ada riwayat build."
    out = ["📊 <b>3 BUILD TERAKHIR</b>", "━━━━━━━━━━━━━━━━━━"]
    for x in runs:
        st, c = x.get("status", ""), x.get("conclusion", "")
        if st == "in_progress":
            ic, lb = "🔄", "Sedang Build"
        elif st == "queued":
            ic, lb = "⏳", "Antri"
        elif c == "success":
            ic, lb = "✅", "Sukses"
        elif c == "failure":
            ic, lb = "❌", "Gagal"
        else:
            ic, lb = "▫️", (c or st)
        url = x.get("html_url", REPO_URL)
        out.append(f'{ic} <a href="{url}">Build #{x.get("run_number", "?")}</a> — <b>{lb}</b>')
    return "\n".join(out)


def on_msg(msg):
    cid = msg["chat"]["id"]
    txt = (msg.get("text") or "").strip()
    if txt.startswith("/start"):
        tg(
            "sendMessage",
            {
                "chat_id": cid,
                "text": START_TEXT,
                "parse_mode": "HTML",
                "reply_markup": START_KB,
            },
        )
    elif txt.startswith("/help"):
        tg(
            "sendMessage",
            {
                "chat_id": cid,
                "text": GUIDE_TEXT,
                "parse_mode": "HTML",
                "reply_markup": {
                    "inline_keyboard": [[{"text": "⬅️ Menu Utama", "callback_data": "ui:home"}]]
                },
            },
        )
    elif txt.startswith("/status"):
        tg(
            "sendMessage",
            {
                "chat_id": cid,
                "text": get_status(),
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
                "reply_markup": {
                    "inline_keyboard": [[{"text": "🔄 Refresh", "callback_data": "ui:status"}]]
                },
            },
        )
    elif "document" in msg:
        d = msg["document"]
        fn = d.get("file_name", "app.zip")
        fs = d.get("file_size", 0)
        fid = d["file_id"]
        if not fn.lower().endswith(".zip"):
            tg(
                "sendMessage",
                {
                    "chat_id": cid,
                    "text": "⚠️ Harus file <b>.zip</b> Flutter ya.",
                    "parse_mode": "HTML",
                },
            )
            return
        if fs > 20 * 1024 * 1024:
            tg(
                "sendMessage",
                {
                    "chat_id": cid,
                    "text": f"⚠️ ZIP <b>{hsize(fs)}</b> lewat batas 20 MB Telegram.",
                    "parse_mode": "HTML",
                },
            )
            return
        k = secrets.token_hex(4)
        PENDING[k] = {"fid": fid, "fn": fn, "fs": fs}
        kb = {
            "inline_keyboard": [
                [{"text": "🚀 Release ARM64 (Ringan • Rekomendasi)", "callback_data": f"b:{k}:arm64"}],
                [{"text": "📱 Release Universal (Semua HP)", "callback_data": f"b:{k}:universal"}],
                [{"text": "🛠 Debug APK (Testing Cepat)", "callback_data": f"b:{k}:debug"}],
                [{"text": "❌ Batal", "callback_data": f"x:{k}"}],
            ]
        }
        tg(
            "sendMessage",
            {
                "chat_id": cid,
                "text": (
                    "📦 <b>FILE DITERIMA — PILIH MODE</b>\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    f"📄 <code>{html.escape(fn)}</code>\n"
                    f"💾 <code>{hsize(fs)}</code>"
                ),
                "parse_mode": "HTML",
                "reply_markup": kb,
            },
        )


def on_cb(cb):
    cbid = cb["id"]
    data = cb.get("data", "")
    msg = cb.get("message") or {}
    cid = msg.get("chat", {}).get("id")
    mid = msg.get("message_id")
    if not cid or not mid:
        return
    if data == "ui:home":
        tg("answerCallbackQuery", {"callback_query_id": cbid})
        tg(
            "editMessageText",
            {
                "chat_id": cid,
                "message_id": mid,
                "text": START_TEXT,
                "parse_mode": "HTML",
                "reply_markup": START_KB,
            },
        )
    elif data == "ui:guide":
        tg("answerCallbackQuery", {"callback_query_id": cbid})
        tg(
            "editMessageText",
            {
                "chat_id": cid,
                "message_id": mid,
                "text": GUIDE_TEXT,
                "parse_mode": "HTML",
                "reply_markup": {
                    "inline_keyboard": [[{"text": "⬅️ Menu Utama", "callback_data": "ui:home"}]]
                },
            },
        )
    elif data == "ui:status":
        tg("answerCallbackQuery", {"callback_query_id": cbid, "text": "Memuat..."})
        tg(
            "editMessageText",
            {
                "chat_id": cid,
                "message_id": mid,
                "text": get_status(),
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
                "reply_markup": {
                    "inline_keyboard": [
                        [
                            {"text": "🔄 Refresh", "callback_data": "ui:status"},
                            {"text": "⬅️ Menu", "callback_data": "ui:home"},
                        ]
                    ]
                },
            },
        )
    elif data.startswith("x:"):
        PENDING.pop(data.split(":", 1)[1], None)
        tg("answerCallbackQuery", {"callback_query_id": cbid, "text": "Dibatalkan"})
        tg(
            "editMessageText",
            {
                "chat_id": cid,
                "message_id": mid,
                "text": "🚫 <b>Build dibatalkan.</b>",
                "parse_mode": "HTML",
            },
        )
    elif data.startswith("b:"):
        _, k, mode = data.split(":", 2)
        it = PENDING.pop(k, None)
        if not it:
            tg(
                "answerCallbackQuery",
                {"callback_query_id": cbid, "text": "Sesi habis, kirim ulang ZIP."},
            )
            return
        tg("answerCallbackQuery", {"callback_query_id": cbid, "text": f"Mulai ({mode})..."})
        sn = html.escape(it["fn"])
        tg(
            "editMessageText",
            {
                "chat_id": cid,
                "message_id": mid,
                "text": (
                    "⠋ <b>FLUTTER CLOUD BUILDER</b>\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    f"📦 <code>{sn}</code>\n"
                    f"⚙️ <code>{mode}</code>\n\n"
                    "<code>[▓░░░░░░░░░░░] 5%</code>\n"
                    "Menghubungkan ke GitHub Actions..."
                ),
                "parse_mode": "HTML",
            },
        )
        payload = {
            "ref": "main",
            "inputs": {
                "chat_id": str(cid),
                "file_id": it["fid"],
                "project_name": it["fn"],
                "message_id": str(mid),
                "build_mode": mode,
            },
        }
        code, res = http_json(GH_DISPATCH, "POST", headers=GH_HEADERS, payload=payload, timeout=20)
        if code != 204:
            err = html.escape(json.dumps(res)[:400])
            tg(
                "editMessageText",
                {
                    "chat_id": cid,
                    "message_id": mid,
                    "text": f"❌ <b>Gagal trigger (HTTP {code})</b>\n<pre>{err}</pre>",
                    "parse_mode": "HTML",
                },
            )
            return
        tg(
            "editMessageText",
            {
                "chat_id": cid,
                "message_id": mid,
                "text": (
                    "⠙ <b>FLUTTER CLOUD BUILDER</b>\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    f"📦 <code>{sn}</code>\n"
                    f"⚙️ <code>{mode}</code>\n\n"
                    "<code>[█░░░░░░░░░░░] 10%</code>\n"
                    "Antri di GitHub Actions... (animasi live segera mulai)"
                ),
                "parse_mode": "HTML",
                "reply_markup": {
                    "inline_keyboard": [[{"text": "📋 Lihat Actions", "url": f"{REPO_URL}/actions"}]]
                },
            },
        )


def main():
    tg(
        "setMyCommands",
        {
            "commands": [
                {"command": "start", "description": "Menu utama"},
                {"command": "status", "description": "Cek 3 build terakhir"},
                {"command": "help", "description": "Panduan ZIP"},
            ]
        },
    )
    off = 0
    print(f"⚡ Bot aktif untuk {GH_OWNER}/{GH_REPO}!")
    while True:
        try:
            q = urllib.parse.urlencode(
                {
                    "offset": off,
                    "timeout": 30,
                    "allowed_updates": '["message","callback_query"]',
                }
            )
            _, res = http_json(f"{TG_API}/getUpdates?{q}", "GET", timeout=40)
            for u in res.get("result", []):
                off = u["update_id"] + 1
                if "message" in u:
                    on_msg(u["message"])
                elif "callback_query" in u:
                    on_cb(u["callback_query"])
        except Exception as e:
            print("Poll err:", e)
            time.sleep(3)


if __name__ == "__main__":
    main()