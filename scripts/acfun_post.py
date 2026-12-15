"""Standalone CLI entry point for AcFun single and multipart video posting."""

import argparse
from pathlib import Path
import sys

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from acfun_client import AcFunClient, MAX_PARTS, read_windows_credential


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="用 Windows 凭据管理器中的 AcFunUpload 账号提交视频稿件。",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("video", nargs="?", type=Path, help="单视频文件路径")
    source.add_argument(
        "--part",
        metavar=("VIDEO", "TITLE"),
        nargs=2,
        action="append",
        help="按顺序添加分 P，可重复指定",
    )
    parser.add_argument("--cover", type=Path, required=True, help="封面图片路径")
    parser.add_argument("--title", required=True, help="稿件标题")
    parser.add_argument("--channel-id", type=int, required=True, help="投稿分区 ID")
    parser.add_argument("--description", default="", help="稿件简介")
    parser.add_argument("--tag", action="append", default=[], help="标签，可重复指定")
    parser.add_argument(
        "--creation-type",
        type=int,
        choices=(1, 3),
        default=1,
        help="创作类型，1 为转载，3 为原创",
    )
    parser.add_argument("--source-url", default="", help="转载来源链接")
    args = parser.parse_args(argv)

    parts = [(Path(path), title) for path, title in (args.part or [])]
    if len(parts) > MAX_PARTS:
        parser.error(f"每个稿件最多支持 {MAX_PARTS} 个分 P")

    video_paths = [path for path, _ in parts] if parts else [args.video]
    for path in video_paths + [args.cover]:
        if not path.is_file():
            parser.error(f"找不到文件 {path}")

    try:
        client = AcFunClient()
        client.login(*read_windows_credential())
        if parts:
            client.create_multipart_douga(
                [(str(path), title) for path, title in parts],
                title=args.title,
                channel_id=args.channel_id,
                cover_path=str(args.cover),
                description=args.description,
                tags=args.tag,
                creation_type=args.creation_type,
                source_url=args.source_url,
            )
        else:
            client.create_single_douga(
                file_path=str(args.video),
                title=args.title,
                channel_id=args.channel_id,
                cover_path=str(args.cover),
                description=args.description,
                tags=args.tag,
                creation_type=args.creation_type,
                source_url=args.source_url,
            )
    except (OSError, RuntimeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    _configure_stdio()
    sys.exit(main())
