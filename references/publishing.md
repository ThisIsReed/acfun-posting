# 执行和核验

投稿与回读脚本已内置在本 skill 的 [scripts](../scripts) 目录中（[acfun_post.py](../scripts/acfun_post.py)、[query_douga.py](../scripts/query_douga.py) 与 [acfun_client.py](../scripts/acfun_client.py)），仅使用 Python 3.8+ 标准库，无需外部工程目录、压缩包、额外第三方依赖或虚拟环境。

在当前 skill 根目录定位 `scripts`（例如全局安装路径 `$HOME/.agents/skills/acfun-posting/scripts` 或与 `SKILL.md` 同级的 `scripts` 目录），先用 `--help` 确认参数：

```powershell
$skillScripts = Join-Path $HOME ".agents\skills\acfun-posting\scripts"
uv run --no-project python "$skillScripts\acfun_post.py" --help
```

如本机直接可用 `python`（3.8+），也可以把 `uv run --no-project python` 替换为 `python`。

## 登录和提交

默认使用同一个 Windows 登录用户的凭据管理器。脚本在进程内通过 `read_windows_credential()` 读取普通凭据 `AcFunUpload` 并登录。缺少凭据时请用户在「凭据管理器 → Windows 凭据 → 添加普通凭据」录入，在本地确认后继续。向用户索取的只是录入完成状态；账号、密码、Cookie 和上传令牌留在程序进程内，日志里只输出状态或错误阶段。

在明确获得投稿授权且素材已定稿后，运行内置投稿脚本。用真实视频和封面路径、核对后的频道和创作类型替代下面的 PowerShell 变量，按实际需要增加重复的 `--tag`，仅在来源已知时传 `--source-url`。

```powershell
uv run --no-project python "$skillScripts\acfun_post.py" $videoPath --cover $coverPath --title $title --channel-id $channelId --description $description --tag $tag --creation-type $creationType --source-url $sourceUrl
```

一个稿件含多个视频时，在同一命令按 P1、P2 顺序重复 `--part 视频路径 分P标题`，省略单视频位置参数。稿件标题、简介、分区、标签和封面各传一次，每稿最多支持 10 个分 P。

```powershell
uv run --no-project python "$skillScripts\acfun_post.py" --part $part1Path $part1Title --part $part2Path $part2Title --cover $coverPath --title $title --channel-id $channelId --description $description --tag $tag --creation-type $creationType --source-url $sourceUrl
```

长视频上传时跟踪到命令结束。内置逻辑已处理封面分块上传、合并与原图检查。排查封面时保留其客户端标识 `User-Agent: AcFunUpload`，历史实测中上传网关曾对通用 HTTP 库的默认标识返回空的 HTTP 200。分块及合并的业务回执和原图可读性才是继续提交的依据。

## 读回结果与恢复

- 拿到 AC 号后，用该号从 [稿件管理](https://member.acfun.cn/video-history) 或内置只读查询脚本回读稿件（内部调用 `AcFunClient.get_douga_info(ac_number)`，即 `POST /video/api/getDougaInfo`）：

```powershell
uv run --no-project python "$skillScripts\query_douga.py" $acNumber
```

  比对保存的标题、用户要求的简介内容和封面，确认状态后再报告。AC 号表示已提交，公开播放可用性取决于平台实际状态。
- 分 P 稿件用返回的同一个 AC 号回读 `videoList`，逐项核对数量、顺序、分 P 标题和控制台记录的 P 对应视频 ID。保存详情延迟时报告实际核验状态。
- 核对 `coverUrl` 指向的原图，并与本地确认稿比较。字节一致时可直接确认；平台重编码时检查尺寸和视觉内容。带缩放参数的地址可能把「暂时无法查看」占位图返回为 HTTP 200。详情尚未可读时，间隔数秒有限重查，仍无法确认则写明已知结果及未验证项。
- 需要断点续传或局部恢复时，可将 `$skillScripts` 加入 `PYTHONPATH` 并调用 [acfun_client.py](../scripts/acfun_client.py) 中的 `AcFunClient` 与 `read_windows_credential()` 建立同账号会话：
  - 视频分块已合并且可以确认稿件尚未提交时，可以用原 `task_id` 调用 `create_single_douga(..., task_id=...)` 续做。视频记录已经创建时，使用原 `video_id` 调用 `submit_single_douga` 续做。最后一次提交是否受理不明确时，先按标题、时间和账号在稿件管理或 `query_douga.py` 核对。短暂查不到仍属于受理状态未知，只有证据表明提交未受理时才重试。
  - 分 P 上传中断时保留控制台已取得的 P 编号和视频 ID。用 `upload_video` 补传未完成的 P，手头有已合并的 `task_id` 时传给该方法以复用已上传的文件。确认稿件尚未提交后，用 `submit_multipart_douga` 传入全部 `(视频 ID, 分 P 标题)`，保留原顺序和稿件信息。
