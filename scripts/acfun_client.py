"""Self-contained AcFun posting client using only the Python standard library."""

from dataclasses import dataclass
from http.cookiejar import CookieJar
import ctypes
from ctypes import wintypes
import json
from math import ceil
import os
import re
import time
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import (
    HTTPCookieProcessor,
    HTTPRedirectHandler,
    OpenerDirector,
    Request,
    build_opener,
)


CREDENTIAL_TARGET = "AcFunUpload"
CRED_TYPE_GENERIC = 1
ERROR_NOT_FOUND = 1168
MAX_PARTS = 10
MAX_PART_TITLE_UNITS = 45
COVER_CHUNK_SIZE = 1024 * 1024

LOGIN_URL = "https://id.app.acfun.cn/rest/web/login/signin"
KS_TOKEN_URL = "https://member.acfun.cn/video/api/getKSCloudToken"
KS_FRAGMENT_URL = "https://mediacloud.kuaishou.com/api/upload/fragment"
KS_COMPLETE_URL = "https://mediacloud.kuaishou.com/api/upload/complete"
CREATE_VIDEO_URL = "https://member.acfun.cn/video/api/createVideo"
UPLOAD_FINISH_URL = "https://member.acfun.cn/video/api/uploadFinish"
CREATE_DOUGA_URL = "https://member.acfun.cn/video/api/createDouga"
DOUGA_INFO_URL = "https://member.acfun.cn/video/api/getDougaInfo"
QINIU_TOKEN_URL = "https://member.acfun.cn/common/api/getQiniuToken"
COVER_RESULT_URL = "https://member.acfun.cn/common/api/getUrlAfterUpload"
CREATOR_ORIGIN = "https://member.acfun.cn"
CREATOR_REFERER = "https://member.acfun.cn/upload-video"


class _WinCredential(ctypes.Structure):
    _fields_ = [
        ("flags", wintypes.DWORD),
        ("type", wintypes.DWORD),
        ("target_name", wintypes.LPWSTR),
        ("comment", wintypes.LPWSTR),
        ("last_written", wintypes.FILETIME),
        ("blob_size", wintypes.DWORD),
        ("blob", ctypes.POINTER(ctypes.c_ubyte)),
        ("persist", wintypes.DWORD),
        ("attribute_count", wintypes.DWORD),
        ("attributes", ctypes.c_void_p),
        ("target_alias", wintypes.LPWSTR),
        ("username", wintypes.LPWSTR),
    ]


def read_windows_credential(target: str = CREDENTIAL_TARGET) -> Tuple[str, str]:
    """Read generic Windows Credential Manager account (username, password)."""
    if os.name != "nt":
        raise RuntimeError("本地凭据投稿命令需要 Windows")

    advapi = ctypes.WinDLL("Advapi32", use_last_error=True)
    cred_ptr = ctypes.POINTER(_WinCredential)
    advapi.CredReadW.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(cred_ptr),
    )
    advapi.CredReadW.restype = wintypes.BOOL
    advapi.CredFree.argtypes = (ctypes.c_void_p,)
    advapi.CredFree.restype = None

    entry = cred_ptr()
    if not advapi.CredReadW(target, CRED_TYPE_GENERIC, 0, ctypes.byref(entry)):
        err = ctypes.get_last_error()
        if err == ERROR_NOT_FOUND:
            raise RuntimeError(f"请在 Windows 凭据管理器中添加普通凭据 {target}")
        raise ctypes.WinError(err)

    try:
        cred = entry.contents
        username = cred.username
        if not username or not cred.blob_size or not cred.blob:
            raise RuntimeError(f"Windows 凭据 {target} 缺少账号或密码")
        raw_blob = ctypes.string_at(cred.blob, cred.blob_size)
        password = raw_blob.decode("utf-16-le").rstrip("\0")
        if not password:
            raise RuntimeError(f"Windows 凭据 {target} 缺少密码")
        return username, password
    except UnicodeDecodeError:
        raise RuntimeError(f"请在 Windows 凭据管理器中重新录入 {target}") from None
    finally:
        advapi.CredFree(entry)


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass
class HttpReply:
    status: int
    headers: Dict[str, str]
    body: bytes

    def header(self, name: str, default: str = "") -> str:
        target = name.lower()
        for key, value in self.headers.items():
            if key.lower() == target:
                return value
        return default

    def json(self):
        return json.loads(self.body.decode("utf-8"))


def _with_query(url: str, params: Optional[Dict[str, object]]) -> str:
    if not params:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}{urlencode(params)}"


def _utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


class AcFunClient:
    """Minimal stdlib HTTP client for AcFun video/cover upload and submission."""

    def __init__(self) -> None:
        self.cookie_jar = CookieJar()
        self._session_opener: OpenerDirector = build_opener(
            HTTPCookieProcessor(self.cookie_jar)
        )
        self._session_noredirect: OpenerDirector = build_opener(
            HTTPCookieProcessor(self.cookie_jar),
            _NoRedirectHandler(),
        )
        self._plain_opener: OpenerDirector = build_opener()
        self._plain_noredirect: OpenerDirector = build_opener(_NoRedirectHandler())

    @staticmethod
    def log(*parts: object) -> None:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        print(f"[{stamp}]", *parts)

    def _request(
        self,
        url: str,
        *,
        method: str = "GET",
        params: Optional[Dict[str, object]] = None,
        headers: Optional[Dict[str, str]] = None,
        form_data: Optional[Dict[str, object]] = None,
        json_data: Optional[object] = None,
        raw_data: Optional[bytes] = None,
        timeout: float = 15.0,
        use_cookies: bool = True,
        allow_redirects: bool = True,
    ) -> HttpReply:
        target_url = _with_query(url, params)
        req_headers = dict(headers or {})
        payload: Optional[bytes] = None

        if form_data is not None:
            payload = urlencode(form_data).encode("utf-8")
            req_headers.setdefault(
                "Content-Type", "application/x-www-form-urlencoded; charset=utf-8"
            )
        elif json_data is not None:
            payload = json.dumps(json_data).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json; charset=utf-8")
        elif raw_data is not None:
            payload = raw_data

        req = Request(target_url, data=payload, headers=req_headers, method=method)
        if use_cookies:
            opener = (
                self._session_opener if allow_redirects else self._session_noredirect
            )
        else:
            opener = self._plain_opener if allow_redirects else self._plain_noredirect

        try:
            with opener.open(req, timeout=timeout) as resp:
                resp_headers = {k: v for k, v in resp.headers.items()}
                return HttpReply(status=resp.status, headers=resp_headers, body=resp.read())
        except HTTPError as err:
            resp_headers = {k: v for k, v in err.headers.items()} if err.headers else {}
            body = err.read() if hasattr(err, "read") else b""
            return HttpReply(status=err.code, headers=resp_headers, body=body)

    def _head_or_peek(
        self,
        url: str,
        *,
        headers: Optional[Dict[str, str]] = None,
        timeout: float = 5.0,
    ) -> Tuple[int, str]:
        req = Request(url, headers=dict(headers or {}), method="GET")
        try:
            with self._plain_opener.open(req, timeout=timeout) as resp:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                return resp.status, ctype
        except HTTPError as err:
            ctype = (err.headers.get("Content-Type") or "").lower() if err.headers else ""
            return err.code, ctype

    def _post_creator(
        self,
        url: str,
        *,
        form_data: Optional[Dict[str, object]] = None,
        json_data: Optional[object] = None,
    ) -> dict:
        op = url.rsplit("/", 1)[-1]
        try:
            reply = self._request(
                url,
                method="POST",
                headers={
                    "Accept": "application/json",
                    "Origin": CREATOR_ORIGIN,
                    "Referer": CREATOR_REFERER,
                },
                form_data=form_data,
                json_data=json_data,
                timeout=15.0,
                use_cookies=True,
                allow_redirects=True,
            )
        except (URLError, OSError):
            raise RuntimeError(f"AcFun {op} 网络请求失败") from None

        ctype = reply.header("Content-Type", "未知")
        status_desc = f"HTTP {reply.status}，Content-Type {ctype}"
        if not 200 <= reply.status < 300:
            raise RuntimeError(f"AcFun {op} 请求失败（{status_desc}）")
        try:
            payload = reply.json()
        except (ValueError, UnicodeDecodeError):
            raise RuntimeError(f"AcFun {op} 返回了非 JSON 响应（{status_desc}）") from None
        if not isinstance(payload, dict):
            raise RuntimeError(f"AcFun {op} 响应格式错误（{status_desc}）")
        result = payload.get("result")
        if payload.get("isError") or result != 0:
            reason = f"result={result}" if result is not None else status_desc
            raise RuntimeError(f"AcFun {op} 请求未成功（{reason}）")
        return payload

    def login(self, username: str, password: str) -> None:
        try:
            reply = self._request(
                LOGIN_URL,
                method="POST",
                form_data={
                    "username": username,
                    "password": password,
                    "key": "",
                    "captcha": "",
                },
                timeout=15.0,
                use_cookies=True,
                allow_redirects=False,
            )
        except (URLError, OSError):
            raise RuntimeError("AcFun 登录请求失败") from None

        if 300 <= reply.status < 400:
            raise RuntimeError("AcFun 登录失败，请检查凭据或在网页完成账号验证")
        if not 200 <= reply.status < 300:
            raise RuntimeError(f"AcFun 登录请求异常（HTTP {reply.status}）")
        try:
            data = reply.json()
        except (ValueError, UnicodeDecodeError):
            raise RuntimeError("AcFun 登录响应解析失败") from None
        if not isinstance(data, dict) or data.get("result") != 0:
            raise RuntimeError("AcFun 登录失败，请检查凭据或在网页完成账号验证")
        self.log("登录成功")

    def get_upload_token(self, filename: str, filesize: int) -> Tuple[int, str, int]:
        reply = self._request(
            KS_TOKEN_URL,
            method="POST",
            form_data={
                "fileName": filename,
                "size": filesize,
                "template": "1",
            },
            timeout=15.0,
            use_cookies=True,
        )
        if not 200 <= reply.status < 300:
            raise RuntimeError(f"获取视频上传凭证失败（HTTP {reply.status}）")
        data = reply.json()
        return data["taskId"], data["token"], data["uploadConfig"]["partSize"]

    def upload_video_chunk(
        self, block: bytes, fragment_id: int, upload_token: str
    ) -> None:
        for attempt in range(1, 4):
            try:
                reply = self._request(
                    KS_FRAGMENT_URL,
                    method="POST",
                    params={
                        "fragment_id": fragment_id,
                        "upload_token": upload_token,
                    },
                    headers={"Content-Type": "application/octet-stream"},
                    raw_data=block,
                    timeout=60.0,
                    use_cookies=False,
                )
                if 200 <= reply.status < 300 and reply.json().get("result") == 1:
                    self.log(f"分块{fragment_id + 1}上传成功")
                    return
            except (URLError, OSError, ValueError, UnicodeDecodeError):
                pass
            self.log(f"分块{fragment_id + 1}上传失败（第 {attempt} 次）")
        raise RuntimeError(f"视频分块 {fragment_id + 1} 上传失败")

    def complete_video_upload(self, fragment_count: int, upload_token: str) -> None:
        reply = self._request(
            KS_COMPLETE_URL,
            method="POST",
            params={
                "fragment_count": fragment_count,
                "upload_token": upload_token,
            },
            raw_data=b"",
            timeout=30.0,
            use_cookies=False,
        )
        if not 200 <= reply.status < 300:
            raise RuntimeError(f"视频分块合并失败（HTTP {reply.status}）")
        if reply.json().get("result") != 1:
            raise RuntimeError("视频分块合并失败")

    def create_video(self, video_key: int, filename: str) -> int:
        response = self._post_creator(
            CREATE_VIDEO_URL,
            form_data={
                "videoKey": video_key,
                "fileName": filename,
                "vodType": "ksCloud",
            },
        )
        video_id = response.get("videoId")
        if not video_id:
            raise RuntimeError("AcFun createVideo 响应缺少视频 ID")
        self._post_creator(UPLOAD_FINISH_URL, form_data={"taskId": video_key})
        return video_id

    def upload_video(self, file_path: str, *, task_id: Optional[int] = None) -> int:
        """Upload one video file and return videoId, or resume from task_id."""
        file_name = os.path.basename(file_path)
        if task_id is None:
            with open(file_path, "rb") as stream:
                file_size = os.fstat(stream.fileno()).st_size
                if not file_size:
                    raise ValueError(f"视频文件为空：{file_path}")
                task_id, token, part_size = self.get_upload_token(file_name, file_size)
                fragment_count = ceil(file_size / part_size)
                self.log(f"{file_name} 开始上传, 一共{fragment_count}个分块")
                for fragment_id in range(fragment_count):
                    chunk_len = min(part_size, file_size - fragment_id * part_size)
                    block = stream.read(chunk_len)
                    if len(block) != chunk_len:
                        raise RuntimeError(f"视频文件在上传时发生变化：{file_path}")
                    self.upload_video_chunk(block, fragment_id, token)
            self.complete_video_upload(fragment_count, token)
        return self.create_video(task_id, file_name)

    def _post_cover_gateway(
        self,
        url: str,
        *,
        params: Dict[str, object],
        headers: Optional[Dict[str, str]] = None,
        data: bytes = b"",
    ) -> None:
        operation = "封面分块上传" if url.endswith("/fragment") else "封面分块合并"
        # AcFun's cover upload gateway rejects or returns empty HTTP 200 for generic HTTP library User-Agents.
        req_headers = {"User-Agent": "AcFunUpload", **(headers or {})}
        try:
            reply = self._request(
                url,
                method="POST",
                params=params,
                headers=req_headers,
                raw_data=data,
                timeout=30.0,
                use_cookies=False,
                allow_redirects=False,
            )
        except (URLError, OSError):
            raise RuntimeError(f"{operation}时网络请求失败") from None

        if not 200 <= reply.status < 300:
            raise RuntimeError(f"{operation}失败（HTTP {reply.status}）")
        try:
            receipt = reply.json()
        except (ValueError, UnicodeDecodeError):
            raise RuntimeError(
                f"{operation}未收到有效回执（HTTP {reply.status}）"
            ) from None
        result = receipt.get("result") if isinstance(receipt, dict) else None
        if result not in (1, "1"):
            reason = f"result={result}" if type(result) is int else "结果字段无效"
            raise RuntimeError(f"{operation}未成功（{reason}）")
        if data and "size" in receipt and receipt["size"] != len(data):
            raise RuntimeError("封面分块回执的字节数不匹配")

    def _verify_cover_url(self, cover_url: str) -> None:
        resolved = urljoin(COVER_RESULT_URL, cover_url)
        failure = "封面地址不可读取"
        for delay in (0, 1, 2):
            if delay:
                time.sleep(delay)
            try:
                status, content_type = self._head_or_peek(
                    resolved,
                    headers={"Referer": f"{CREATOR_ORIGIN}/"},
                    timeout=5.0,
                )
                if status == 200 and content_type.startswith("image/"):
                    return
                failure = f"HTTP {status}，Content-Type {content_type or '未知'}"
                if status != 404 and not 500 <= status < 600:
                    break
            except (URLError, OSError):
                failure = "封面地址网络请求失败"
        raise RuntimeError(f"AcFun 封面地址当前不可读取（{failure}），稿件未提交")

    def upload_cover(self, image_path: str) -> str:
        """Upload cover image and return verified cover URL."""
        config = self._post_creator(
            QINIU_TOKEN_URL,
            json_data={"fileName": os.path.basename(image_path)},
        )
        info = config.get("info")
        if not isinstance(info, dict):
            raise RuntimeError("AcFun 封面上传响应缺少凭证信息")
        token = info.get("token")
        endpoints = info.get("httpEndpointList")
        if not token or not isinstance(endpoints, list) or not endpoints:
            raise RuntimeError("AcFun 封面上传响应缺少凭证或上传地址")
        endpoint = endpoints[0]
        if not isinstance(endpoint, str) or not re.fullmatch(r"[A-Za-z0-9.-]+", endpoint):
            raise RuntimeError("AcFun 返回了无效的封面上传地址")

        base_url = f"https://{endpoint}/api/upload"
        with open(image_path, "rb") as image:
            image_size = os.fstat(image.fileno()).st_size
            if not image_size:
                raise RuntimeError("封面文件为空")
            for part_idx, offset in enumerate(range(0, image_size, COVER_CHUNK_SIZE)):
                chunk_len = min(COVER_CHUNK_SIZE, image_size - offset)
                block = image.read(chunk_len)
                if len(block) != chunk_len:
                    raise RuntimeError("封面文件在上传时发生变化")
                self._post_cover_gateway(
                    f"{base_url}/fragment",
                    params={"upload_token": token, "fragment_id": part_idx},
                    headers={
                        "Content-Type": "application/octet-stream",
                        "Content-Range": f"bytes {offset}-{offset + chunk_len - 1}/{image_size}",
                    },
                    data=block,
                )

        self._post_cover_gateway(
            f"{base_url}/complete",
            params={
                "upload_token": token,
                "fragment_count": ceil(image_size / COVER_CHUNK_SIZE),
            },
        )
        result = self._post_creator(
            COVER_RESULT_URL,
            json_data={"token": token, "bizFlag": "web-douga-cover"},
        )
        cover_url = result.get("url")
        if not isinstance(cover_url, str) or not cover_url.strip():
            raise RuntimeError("AcFun 响应缺少封面地址")
        self._verify_cover_url(cover_url)
        return cover_url

    @staticmethod
    def _normalize_parts(parts: Iterable[Tuple[object, str]]) -> List[Tuple[object, str]]:
        part_list = list(parts)
        if not 1 <= len(part_list) <= MAX_PARTS:
            raise ValueError(f"稿件需包含 1 至 {MAX_PARTS} 个分 P")
        normalized: List[Tuple[object, str]] = []
        for idx, (source, raw_title) in enumerate(part_list, start=1):
            title = raw_title or f"P{idx}"
            if _utf16_length(title) > MAX_PART_TITLE_UNITS:
                raise ValueError(f"P{idx} 标题超过 {MAX_PART_TITLE_UNITS} 字符")
            normalized.append((source, title))
        return normalized

    def _submit_douga(
        self,
        video_infos: List[Dict[str, object]],
        title: str,
        channel_id: int,
        cover_path: str,
        description: str,
        tags: Optional[Sequence[str]],
        creation_type: int,
        source_url: str,
    ) -> int:
        form: Dict[str, object] = {
            "title": title,
            "description": description,
            "tagNames": json.dumps(list(tags or [])),
            "creationType": creation_type,
            "channelId": channel_id,
            "coverUrl": self.upload_cover(cover_path),
            "videoInfos": json.dumps(video_infos),
            "isJoinUpCollege": "0",
        }
        if creation_type == 1:
            form["originalLinkUrl"] = source_url
            form["originalDeclare"] = "0"
        else:
            form["originalDeclare"] = "1"

        response = self._post_creator(CREATE_DOUGA_URL, form_data=form)
        douga_id = response.get("dougaId")
        if not douga_id:
            raise RuntimeError("AcFun createDouga 响应缺少稿件 ID，请先检查稿件管理")
        self.log(f"视频投稿成功！AC号：{douga_id}")
        return douga_id

    def create_single_douga(
        self,
        file_path: str,
        title: str,
        channel_id: int,
        cover_path: str,
        description: str = "",
        tags: Optional[Sequence[str]] = None,
        creation_type: int = 1,
        source_url: str = "",
        *,
        task_id: Optional[int] = None,
    ) -> int:
        video_id = self.upload_video(file_path, task_id=task_id)
        return self.submit_single_douga(
            video_id,
            title,
            channel_id,
            cover_path,
            description=description,
            tags=tags,
            creation_type=creation_type,
            source_url=source_url,
        )

    def submit_single_douga(
        self,
        video_id: int,
        title: str,
        channel_id: int,
        cover_path: str,
        description: str = "",
        tags: Optional[Sequence[str]] = None,
        creation_type: int = 1,
        source_url: str = "",
    ) -> int:
        return self._submit_douga(
            [{"videoId": video_id, "title": title}],
            title,
            channel_id,
            cover_path,
            description,
            tags,
            creation_type,
            source_url,
        )

    def create_multipart_douga(
        self,
        parts: Iterable[Tuple[str, str]],
        title: str,
        channel_id: int,
        cover_path: str,
        description: str = "",
        tags: Optional[Sequence[str]] = None,
        creation_type: int = 1,
        source_url: str = "",
    ) -> int:
        normalized = self._normalize_parts(parts)
        for path in [str(p) for p, _ in normalized] + [cover_path]:
            if not os.path.isfile(path):
                raise FileNotFoundError(f"找不到文件：{path}")
            if not os.path.getsize(path):
                raise ValueError(f"文件为空：{path}")

        uploaded_parts: List[Tuple[int, str]] = []
        for idx, (path, part_title) in enumerate(normalized, start=1):
            self.log(f"开始处理 P{idx}：{part_title}")
            video_id = self.upload_video(str(path))
            self.log(f"P{idx} 视频 ID：{video_id}")
            uploaded_parts.append((video_id, part_title))

        return self.submit_multipart_douga(
            uploaded_parts,
            title,
            channel_id,
            cover_path,
            description=description,
            tags=tags,
            creation_type=creation_type,
            source_url=source_url,
        )

    def submit_multipart_douga(
        self,
        parts: Iterable[Tuple[int, str]],
        title: str,
        channel_id: int,
        cover_path: str,
        description: str = "",
        tags: Optional[Sequence[str]] = None,
        creation_type: int = 1,
        source_url: str = "",
    ) -> int:
        video_infos: List[Dict[str, object]] = []
        for video_id, part_title in self._normalize_parts(parts):
            if not re.fullmatch(r"[1-9][0-9]*", str(video_id)):
                raise ValueError(f"无效的视频 ID：{video_id}")
            video_infos.append({"videoId": video_id, "title": part_title})
        return self._submit_douga(
            video_infos,
            title,
            channel_id,
            cover_path,
            description,
            tags,
            creation_type,
            source_url,
        )

    def get_douga_info(self, douga_id: object) -> dict:
        """Read-only query of a submitted douga via getDougaInfo."""
        return self._post_creator(
            DOUGA_INFO_URL,
            form_data={"dougaId": str(douga_id)},
        )
