# acfun-posting

一个用于 **AcFun（A站）单视频与分 P 稿件拟稿、封面准备、Windows 凭据投稿与结果核验** 的 Agent Skill。

- **零外部工程依赖**：投稿、分块上传、封面检查与回读脚本内置在 `scripts/` 中，仅依赖 **Python 3.8+ 标准库**（无需额外 `pip install` 或外部仓库）。
- **单视频 & 多分 P 投稿**：支持最多 10 个分 P 按顺序提交，自动校验分 P 数量与标题长度。
- **分区与创作类型指引**：内置常用 AcFun 分区 ID 映射表（见 `references/channels.md`）与预览/确认流程。
- **Windows 凭据管理器集成**：直接从本机 Windows 凭据管理器读取 `AcFunUpload` 普通凭据，账号密码不落盘、不写入命令参数或日志。
- **提交后只读回验**：拿到 AC 号后支持通过 `getDougaInfo` 回读标题、简介、封面原图与分 P 列表。

---

## 快速安装

### 方式一：让你的 AI Agent 帮你安装（推荐）

你可以把下面这段话直接发给你的 Agent（如 Antigravity、Claude Code、Codex 等），让它帮你完成安装与检查：

```text
请帮我从 https://github.com/ThisIsReed/acfun-posting 安装 acfun-posting skill 到本地 skills 目录（例如 ~/.agents/skills/acfun-posting 或当前工具对应的 skills 目录）。安装完成后请检查目录文件是否完整，运行 scripts/tests 下的单元测试确认环境可用，并提示我如何配置 Windows 凭据管理器中的 AcFunUpload 凭据。
```

### 方式二：手动克隆安装

```powershell
git clone https://github.com/ThisIsReed/acfun-posting.git "$HOME\.agents\skills\acfun-posting"
```

---

## 环境准备

1. **操作系统**：投稿与回读脚本需要 **Windows**（用于读取 Windows 凭据管理器；纯拟稿/预览不限系统）。
2. **Python 环境**：Python 3.8+（或已安装 `uv`，可使用 `uv run --no-project python`）。
3. **FFmpeg（可选，用于封面抽帧）**：如需自动从视频中截取封面帧，需确保 `ffmpeg` 与 `ffprobe` 在 `PATH` 中可用。
4. **配置 AcFun 登录凭据**：
   - 打开 Windows「控制面板 → 凭据管理器 → Windows 凭据 → 添加普通凭据」
   - Internet 地址或网络地址填写：`AcFunUpload`
   - 用户名与密码填写你的 AcFun 登录账号与密码

---

## 目录结构

```text
acfun-posting/
├── SKILL.md                   # Skill 主指令
├── agents/
│   └── openai.yaml            # Agent 展示元数据
├── references/
│   ├── channels.md            # AcFun 常用分区 ID 选择指引
│   └── publishing.md          # 投稿命令、回读核验与断点恢复指南
├── scripts/
│   ├── acfun_client.py        # 纯标准库 AcFun 上传/查询客户端与 Windows 凭据读取
│   ├── acfun_post.py          # 单视频 / --part 分 P 投稿 CLI 入口
│   ├── query_douga.py         # 根据 AC 号只读查询稿件详情 CLI 入口
│   └── tests/
│       └── test_acfun_skill.py
├── LICENSE                    # MIT License
└── README.md
```

---

## 命令行快速测试

```powershell
# 查看投稿参数
python scripts/acfun_post.py --help
# 或使用 uv：
uv run --no-project python scripts/acfun_post.py --help

# 运行单元测试（纯标准库，无需联网）
python -m unittest discover -s scripts/tests -t scripts -v
```

---

## License

本项目采用 [MIT License](LICENSE) 开源。
