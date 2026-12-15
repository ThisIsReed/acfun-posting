import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import call, patch

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import acfun_client
from acfun_client import AcFunClient, HttpReply
import acfun_post
import query_douga


class AcFunSkillTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.first = Path(directory.name, "第一段.mkv")
        self.second = Path(directory.name, "第二段.mkv")
        self.cover = Path(directory.name, "cover.jpg")
        for path in (self.first, self.second, self.cover):
            path.write_bytes(b"sample")
        self.client = AcFunClient()
        self.cover_url = "https://imgs.aixifan.com/example.jpg"

    def test_login_rejects_redirect_and_nonzero_result(self):
        with patch.object(
            self.client,
            "_request",
            return_value=HttpReply(status=302, headers={}, body=b""),
        ):
            with self.assertRaisesRegex(RuntimeError, "登录失败"):
                self.client.login("user", "pw")

        with patch.object(
            self.client,
            "_request",
            return_value=HttpReply(
                status=200,
                headers={"Content-Type": "application/json"},
                body=b'{"result": 1}',
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "登录失败"):
                self.client.login("user", "pw")

        with patch.object(
            self.client,
            "_request",
            return_value=HttpReply(
                status=200,
                headers={"Content-Type": "application/json"},
                body=b'{"result": 0}',
            ),
        ), patch.object(self.client, "log"):
            self.client.login("user", "pw")

    def test_multipart_uploads_in_order_and_submits_one_douga(self):
        with patch.object(
            self.client,
            "get_upload_token",
            side_effect=[(31, "tok1", 100), (32, "tok2", 100)],
        ) as token, patch.object(
            self.client, "upload_video_chunk"
        ) as chunk, patch.object(
            self.client, "complete_video_upload"
        ) as complete, patch.object(
            self.client,
            "_post_creator",
            side_effect=[
                {"videoId": 101},
                {},
                {"videoId": 102},
                {},
                {"dougaId": 500},
            ],
        ) as creator, patch.object(
            self.client, "upload_cover", return_value=self.cover_url
        ) as cover, patch.object(
            self.client, "log"
        ):
            douga_id = self.client.create_multipart_douga(
                [(str(self.first), "先唱"), (str(self.second), "")],
                "曲目",
                207,
                str(self.cover),
                description="简介",
                tags=["歌切"],
                source_url="https://example.test/source",
            )

        self.assertEqual(douga_id, 500)
        self.assertEqual(
            token.call_args_list,
            [call(self.first.name, 6), call(self.second.name, 6)],
        )
        self.assertEqual(
            chunk.call_args_list,
            [call(b"sample", 0, "tok1"), call(b"sample", 0, "tok2")],
        )
        self.assertEqual(
            complete.call_args_list, [call(1, "tok1"), call(1, "tok2")]
        )
        cover.assert_called_once_with(str(self.cover))
        self.assertEqual(
            creator.call_args_list[:-1],
            [
                call(
                    acfun_client.CREATE_VIDEO_URL,
                    form_data={
                        "videoKey": 31,
                        "fileName": self.first.name,
                        "vodType": "ksCloud",
                    },
                ),
                call(acfun_client.UPLOAD_FINISH_URL, form_data={"taskId": 31}),
                call(
                    acfun_client.CREATE_VIDEO_URL,
                    form_data={
                        "videoKey": 32,
                        "fileName": self.second.name,
                        "vodType": "ksCloud",
                    },
                ),
                call(acfun_client.UPLOAD_FINISH_URL, form_data={"taskId": 32}),
            ],
        )
        endpoint = creator.call_args[0][0]
        self.assertEqual(endpoint, acfun_client.CREATE_DOUGA_URL)
        form = creator.call_args[1]["form_data"]
        self.assertEqual(
            json.loads(form["videoInfos"]),
            [
                {"videoId": 101, "title": "先唱"},
                {"videoId": 102, "title": "P2"},
            ],
        )
        self.assertEqual(form["title"], "曲目")
        self.assertEqual(form["description"], "简介")
        self.assertEqual(form["originalLinkUrl"], "https://example.test/source")
        self.assertEqual(form["originalDeclare"], "0")

    def test_missing_later_part_fails_before_any_upload(self):
        missing = self.second.with_name("missing.mkv")
        with patch.object(self.client, "upload_video") as upload:
            with self.assertRaises(FileNotFoundError):
                self.client.create_multipart_douga(
                    [(str(self.first), "一"), (str(missing), "二")],
                    "曲目",
                    207,
                    str(self.cover),
                )
        upload.assert_not_called()

    def test_failed_part_does_not_submit_partial_douga(self):
        with patch.object(
            self.client,
            "upload_video",
            side_effect=[101, RuntimeError("失败")],
        ), patch.object(
            self.client, "submit_multipart_douga"
        ) as submit, patch.object(
            self.client, "log"
        ) as log:
            with self.assertRaisesRegex(RuntimeError, "失败"):
                self.client.create_multipart_douga(
                    [(str(self.first), "一"), (str(self.second), "二")],
                    "曲目",
                    207,
                    str(self.cover),
                )
        submit.assert_not_called()
        log.assert_any_call("P1 视频 ID：101")

    def test_resume_with_existing_ids_preserves_order(self):
        with patch.object(self.client, "upload_video") as upload, patch.object(
            self.client, "upload_cover", return_value=self.cover_url
        ), patch.object(
            self.client, "_post_creator", return_value={"dougaId": 500}
        ) as creator, patch.object(
            self.client, "log"
        ):
            result = self.client.submit_multipart_douga(
                [(289, "较大的 ID 在前"), (101, "在后")],
                "曲目",
                207,
                str(self.cover),
                creation_type=3,
            )
        upload.assert_not_called()
        self.assertEqual(result, 500)
        form = creator.call_args[1]["form_data"]
        self.assertEqual(
            [p["videoId"] for p in json.loads(form["videoInfos"])], [289, 101]
        )
        self.assertEqual(form["originalDeclare"], "1")

    def test_invalid_part_count_and_title_fail_before_upload(self):
        with patch.object(self.client, "upload_video") as upload:
            for parts in (
                [],
                [(str(self.first), "标题")] * 11,
                [(str(self.first), "🎵" * 23)],
            ):
                with self.subTest(parts=parts), self.assertRaises(ValueError):
                    self.client.create_multipart_douga(
                        parts, "曲目", 207, str(self.cover)
                    )
        upload.assert_not_called()

    def test_video_chunk_failure_stops_before_merge(self):
        fail_reply = HttpReply(status=200, headers={}, body=b'{"result": 0}')
        with patch.object(
            self.client, "get_upload_token", return_value=(31, "tok", 100)
        ), patch.object(
            self.client, "_request", return_value=fail_reply
        ) as req, patch.object(
            self.client, "complete_video_upload"
        ) as complete, patch.object(
            self.client, "create_video"
        ) as create_video, patch.object(
            self.client, "log"
        ):
            with self.assertRaisesRegex(RuntimeError, "视频分块 1 上传失败"):
                self.client.upload_video(str(self.first))
        self.assertEqual(req.call_count, 3)
        complete.assert_not_called()
        create_video.assert_not_called()

    def test_single_video_resume_keeps_original_payload(self):
        with patch.object(self.client, "get_upload_token") as token, patch.object(
            self.client, "create_video", return_value=101
        ) as create_video, patch.object(
            self.client, "upload_cover", return_value=self.cover_url
        ), patch.object(
            self.client, "_post_creator", return_value={"dougaId": 500}
        ) as creator, patch.object(
            self.client, "log"
        ):
            result = self.client.create_single_douga(
                str(self.first), "原稿", 207, str(self.cover), task_id=31
            )
        self.assertEqual(result, 500)
        token.assert_not_called()
        create_video.assert_called_once_with(31, self.first.name)
        self.assertEqual(
            json.loads(creator.call_args[1]["form_data"]["videoInfos"]),
            [{"videoId": 101, "title": "原稿"}],
        )

    def test_upload_cover_uses_acfun_user_agent_and_verifies_image(self):
        with patch.object(
            self.client,
            "_post_creator",
            side_effect=[
                {
                    "info": {
                        "token": "covtok",
                        "httpEndpointList": ["upload.example.test"],
                    }
                },
                {"url": self.cover_url},
            ],
        ), patch.object(
            self.client,
            "_request",
            side_effect=[
                HttpReply(status=200, headers={}, body=b'{"result": 1, "size": 6}'),
                HttpReply(status=200, headers={}, body=b'{"result": 1}'),
            ],
        ) as req, patch.object(
            self.client,
            "_head_or_peek",
            side_effect=[(404, "text/html"), (200, "image/jpeg")],
        ) as peek, patch.object(
            acfun_client.time, "sleep"
        ):
            url = self.client.upload_cover(str(self.cover))

        self.assertEqual(url, self.cover_url)
        first_headers = req.call_args_list[0][1]["headers"]
        self.assertEqual(first_headers["User-Agent"], "AcFunUpload")
        self.assertEqual(first_headers["Content-Range"], "bytes 0-5/6")
        self.assertEqual(peek.call_count, 2)

    def test_cli_preserves_part_order_and_uses_one_login(self):
        with patch.object(
            acfun_post, "read_windows_credential", return_value=("user", "sample")
        ) as cred, patch.object(acfun_post, "AcFunClient") as client_cls:
            result = acfun_post.main(
                [
                    "--part",
                    str(self.second),
                    "先",
                    "--part",
                    str(self.first),
                    "后",
                    "--title",
                    "曲目",
                    "--channel-id",
                    "207",
                    "--cover",
                    str(self.cover),
                ]
            )
        self.assertEqual(result, 0)
        cred.assert_called_once_with()
        client_cls.return_value.login.assert_called_once_with("user", "sample")
        submit = client_cls.return_value.create_multipart_douga
        submit.assert_called_once()
        self.assertEqual(
            submit.call_args[0][0],
            [(str(self.second), "先"), (str(self.first), "后")],
        )
        client_cls.return_value.create_single_douga.assert_not_called()

    def test_cli_single_video_and_mixed_input(self):
        metadata = [
            "--title",
            "曲目",
            "--channel-id",
            "207",
            "--cover",
            str(self.cover),
        ]
        with patch.object(
            acfun_post, "read_windows_credential", return_value=("user", "sample")
        ) as cred, patch.object(acfun_post, "AcFunClient") as client_cls:
            self.assertEqual(acfun_post.main([str(self.first)] + metadata), 0)
            client_cls.return_value.create_single_douga.assert_called_once()
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                acfun_post.main(
                    [str(self.first), "--part", str(self.second), "二"] + metadata
                )
        cred.assert_called_once_with()

    def test_get_douga_info_and_query_cli(self):
        expected = {"result": 0, "dougaId": 500, "title": "歌切"}
        with patch.object(
            self.client, "_post_creator", return_value=expected
        ) as creator:
            self.assertEqual(self.client.get_douga_info(500), expected)
        creator.assert_called_once_with(
            acfun_client.DOUGA_INFO_URL,
            form_data={"dougaId": "500"},
        )

        stdout = io.StringIO()
        with patch.object(
            query_douga, "read_windows_credential", return_value=("user", "sample")
        ), patch.object(query_douga, "AcFunClient") as client_cls, redirect_stdout(
            stdout
        ):
            client_cls.return_value.get_douga_info.return_value = expected
            self.assertEqual(query_douga.main(["ac500"]), 0)
        client_cls.return_value.get_douga_info.assert_called_once_with("500")
        self.assertEqual(json.loads(stdout.getvalue()), expected)

        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            query_douga.main(["not-an-id"])
