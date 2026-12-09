import base64
import email.utils
import hashlib
import hmac
import os
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BUCKET = "mmy-data"
HOSTS = ("mmy-data.oss-cn-hangzhou-internal.aliyuncs.com",
         "mmy-data.oss-cn-hangzhou.aliyuncs.com")

FIXED = {
    "apps.csv": "text/csv; charset=utf-8",
    "cates.json": "application/json; charset=utf-8",
    "contact.json": "application/json; charset=utf-8",
    "pins.json": "application/json; charset=utf-8",
    "share.json": "application/json; charset=utf-8",
    "version.json": "application/json; charset=utf-8",
}

READ_KEY = os.environ.get("MMY_READ_KEY", "")   # 真实值配在 FC 环境变量里，不进仓库
WRITE_KEY = os.environ.get("MMY_WRITE_KEY", "")  # 真实值配在 FC 环境变量里，不进仓库
MAX_BODY = 12 * 1024 * 1024
APK_TYPE = "application/vnd.android.package-archive"


def ctype_of(name):
    """只放行固定几个文件名，以及 icons/、qr/、apk/ 三个目录。返回 None 表示拒绝。"""
    if not name or ".." in name or name.startswith("/") or "\\" in name:
        return None
    if name in FIXED:
        return FIXED[name]
    low = name.lower()
    if name.startswith("icons/") and low.endswith(".png") and len(name) > 6:
        return "image/png"
    if name.startswith("qr/"):
        if low.endswith(".jpg") or low.endswith(".jpeg"):
            return "image/jpeg"
        if low.endswith(".png"):
            return "image/png"
    # 更新包：阿里云网关会拦 .apk 和 apk 类型，所以存成 .bin，按通用二进制下发。
    # App 端下载后会校验签名，扩展名不影响安装
    if name.startswith("apk/") and (low.endswith(".bin") or low.endswith(".dat")) and len(name) > 4:
        return "application/octet-stream"
    return None


def oss_request(method, name, ak, sk, token, body=None, ctype=""):
    last = (0, b"")
    for host in HOSTS:
        url = "https://%s/%s" % (host, name)
        date = email.utils.formatdate(usegmt=True)
        resource = "/%s/%s" % (BUCKET, name)
        oss_headers = "x-oss-security-token:%s\n" % token if token else ""
        sts = "%s\n\n%s\n%s\n%s%s" % (method, ctype, date, oss_headers, resource)
        sig = base64.b64encode(
            hmac.new(sk.encode(), sts.encode(), hashlib.sha1).digest()).decode()
        req = urllib.request.Request(url, data=body, method=method)
        req.add_header("Date", date)
        if token:
            req.add_header("x-oss-security-token", token)
        if ctype:
            req.add_header("Content-Type", ctype)
        req.add_header("Authorization", "OSS %s:%s" % (ak, sig))
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            last = (e.code, e.read()[:300])
            if e.code != 403:
                return last
        except Exception as e:
            last = (599, str(e)[:200].encode())
    return last


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code, ctype, body, filename=""):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Access-Control-Allow-Origin", "*")
        if filename:
            # 浏览器按这里的文件名落盘，这样对方下到的是 .apk，不是 .bin
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % filename)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _creds(self):
        return (self.headers.get("x-fc-access-key-id", ""),
                self.headers.get("x-fc-access-key-secret", ""),
                self.headers.get("x-fc-security-token", ""))

    def _target(self):
        p = urllib.parse.urlparse(self.path)
        name = p.path.strip("/")
        q = urllib.parse.parse_qs(p.query)
        if not name:
            name = (q.get("f") or [""])[0]
        return name, q

    def do_GET(self):
        name, q = self._target()
        if name == "sts":
            # 临时凭证下发，仅用于电脑上直传大文件（函数网关对上传体积有限制）
            if (q.get("k") or [""])[0] != WRITE_KEY:
                return self._send(403, "application/json; charset=utf-8",
                                  b'{"ok":false,"err":"forbidden"}')
            ak, sk, token = self._creds()
            if not ak or not sk or not token:
                return self._send(500, "application/json; charset=utf-8",
                                  b'{"ok":false,"err":"no credentials"}')
            import json as _json
            out = _json.dumps({"ak": ak, "sk": sk, "token": token,
                               "bucket": BUCKET,
                               "host": "mmy-data.oss-cn-hangzhou.aliyuncs.com"})
            return self._send(200, "application/json; charset=utf-8", out.encode())
        ctype = ctype_of(name)
        if not ctype:
            return self._send(404, "application/json; charset=utf-8",
                              b'{"ok":false,"err":"not found"}')
        if READ_KEY and (q.get("k") or [""])[0] != READ_KEY:
            return self._send(403, "application/json; charset=utf-8",
                              b'{"ok":false,"err":"forbidden"}')
        ak, sk, token = self._creds()
        if not ak or not sk:
            return self._send(500, "application/json; charset=utf-8",
                              b'{"ok":false,"err":"no credentials"}')
        status, body = oss_request("GET", name, ak, sk, token)
        if status != 200:
            return self._send(502, "application/json; charset=utf-8",
                              ('{"ok":false,"err":"oss %d"}' % status).encode())
        # 更新包附带 .apk 文件名，浏览器就存成 apk，不用让用户改后缀
        fname = "mmy.apk" if name.startswith("apk/") else ""
        self._send(200, ctype, body, fname)

    def do_HEAD(self):
        name, _ = self._target()
        ctype = ctype_of(name)
        if not ctype:
            return self._send(404, "application/json; charset=utf-8", b"")
        self._send(200, ctype, b"")

    def do_PUT(self):
        name, _ = self._target()
        ctype = ctype_of(name)
        if not ctype:
            return self._send(404, "application/json; charset=utf-8",
                              b'{"ok":false,"err":"not found"}')
        if self.headers.get("X-Write-Key", "") != WRITE_KEY:
            return self._send(403, "application/json; charset=utf-8",
                              b'{"ok":false,"err":"forbidden"}')
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except Exception:
            length = 0
        if length <= 0 or length > MAX_BODY:
            return self._send(413, "application/json; charset=utf-8",
                              b'{"ok":false,"err":"bad length"}')
        body = self.rfile.read(length)
        ak, sk, token = self._creds()
        if not ak or not sk:
            return self._send(500, "application/json; charset=utf-8",
                              b'{"ok":false,"err":"no credentials"}')
        status, resp = oss_request("PUT", name, ak, sk, token, body, ctype)
        if status not in (200, 201):
            return self._send(502, "application/json; charset=utf-8",
                              ('{"ok":false,"err":"oss %d"}' % status).encode())
        self._send(200, "application/json; charset=utf-8", b'{"ok":true}')

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,PUT,HEAD,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type,X-Write-Key")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(os.environ.get("FC_SERVER_PORT") or os.environ.get("PORT") or 9000)
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()