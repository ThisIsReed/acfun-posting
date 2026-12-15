"""Read back an existing AcFun douga via getDougaInfo using Windows credentials."""

import argparse
import json
from pathlib import Path
import sys

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from acfun_client import AcFunClient, read_windows_credential


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="使用 Windows 凭据管理器中的 AcFunUpload 账号只读查询稿件详情。",
    )
    parser.add_argument("douga_id", help="稿件 AC 号（纯数字或带 ac 前缀）")
    args = parser.parse_args(argv)

    douga_id = args.douga_id.strip().lower()
    if douga_id.startswith("ac"):
        douga_id = douga_id[2:]
    if not douga_id.isdigit() or int(douga_id) <= 0:
        parser.error(f"无效的 AC 号：{args.douga_id}")

    try:
        client = AcFunClient()
        client.login(*read_windows_credential())
        info = client.get_douga_info(douga_id)
    except (OSError, RuntimeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1

    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    _configure_stdio()
    sys.exit(main())
