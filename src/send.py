import base64
import hmac
import http.client
import json
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

CONFIG = Path.home() / ".config/lanxin-tip"


def validate_hook(url):
    try:
        hook = urlsplit(url)
        query = parse_qs(hook.query)
        if (
            not url.isascii()
            or any(c.isspace() for c in url)
            or hook.scheme != "https"
            or not hook.hostname
            or hook.username is not None
            or hook.port == 0
            or hook.fragment
            or not hook.path.endswith("/v1/bot/hook/messages/create")
            or len(query.get("hook_token", [])) != 1
        ):
            raise ValueError
        return hook
    except ValueError:
        raise ValueError(
            "请提供完整的蓝信 HTTPS Webhook 地址，包含 hook_token。"
        ) from None


def send(message):
    hook = validate_hook((CONFIG / "webhook").read_text().strip())
    secret = (CONFIG / "secret").read_text().strip()
    if not secret:
        sys.exit("Invalid Lanxin signing configuration")
    timestamp = str(int(time.time()))
    # Lanxin uses timestamp@secret as the HMAC key and an empty message.
    key = (timestamp + "@" + secret).encode("utf-8")
    signature = base64.b64encode(hmac.digest(key, b"", "sha256")).decode("ascii")
    body = json.dumps(
        {
            "sign": signature,
            "timestamp": timestamp,
            "msgType": "text",
            "msgData": {"text": {"content": message}},
        },
        ensure_ascii=False,
    ).encode("utf-8")
    client = http.client.HTTPSConnection(hook.hostname, hook.port, timeout=15)
    try:
        # Reconnect only when no HTTP request has been sent yet.
        try:
            client.connect()
        except OSError:
            print("Lanxin unavailable before POST", file=sys.stderr)
            sys.exit(75)
        client.request(
            "POST",
            hook.path + "?" + hook.query,
            body,
            {"Content-Type": "application/json"},
        )
        response = client.getresponse()
        if not 200 <= response.status < 300:
            sys.exit(f"Lanxin HTTP error {response.status}")
        code = json.loads(response.read(65536)).get("errCode")
        if str(code) != "0":
            safe_code = str(code) if str(code).lstrip("-").isdigit() else "unknown"
            sys.exit(f"Lanxin rejected the request, errCode={safe_code}")
        print("Lanxin accepted message")
    finally:
        client.close()


if __name__ == "__main__":
    try:
        send(sys.argv[1])
    except Exception as error:
        # Avoid exposing the webhook URL or server response in the journal.
        sys.exit(f"Lanxin request failed ({type(error).__name__})")
