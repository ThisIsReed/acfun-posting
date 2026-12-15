# 频道 ID 选择

`channel_id` 是 AcFun 视频投稿的可选子分区 ID。先按稿件的主要观看目的选子分区。创作类型、标签、AC 号、主播 UID 和直播分区各有自己的用途。

## 选择顺序

1. 用户指定频道名或 ID 时，以该选择为准，核对名称、父分区和子分区 ID。用户的名称与数字相冲突时先指出冲突，再确认意图。
2. 用户未指定时，先按主内容选择。以虚拟主播为主的直播歌切、录播或互动片段通常适合「动画 → 虚拟偶像」`207`。以歌曲或演唱作品为主的正式翻唱通常适合「音乐 → 原创·翻唱」`136`。例如，有主播立绘和直播画面的单曲片段可选 `207`，以单曲成品发行方式呈现的翻唱可选 `136`。以游戏实机为主的攻略、实况或赛事画面优先考虑游戏对应的子区。
3. 优先核对 [创作中心当前投稿表单](https://member.acfun.cn/upload-video) 的两级分区。能读到官方分区数据时取选中子项的 ID。只读公开查询时，从 [AcFun 首页导航](https://www.acfun.cn/) 打开对应子区，核对页面名称与 `/v/list<ID>/index.htm` 中的数字。也可在同类近期视频的官方详情里核对该视频自身的 `channel.id` 和 `channel.parentName`。历史清单可作检索线索；出现冲突时以当前可投子区为准。
4. 一旦类别和 ID 证据足够，直接使用并说明选择。现有信息无法排除性质明显不同的候选时，给出可选分区并询问用户。有效的 ID 和方向都无法确认时保留预览，等待核对后再提交。

## 常用映射

下表于 2026-12-06 通过 AcFun 官方首页导航和子区页面核对，供初选与复查。

| 父分区 | 子分区 | ID | 适用内容 |
| --- | --- | ---: | --- |
| 动画 | [虚拟偶像](https://www.acfun.cn/v/list207/index.htm) | 207 | 虚拟主播切片、歌回、直播互动 |
| 动画 | [MMD·3D](https://www.acfun.cn/v/list108/index.htm) | 108 | MMD 和以三维动画为主的作品 |
| 音乐 | [原创·翻唱](https://www.acfun.cn/v/list136/index.htm) | 136 | 原创歌曲、正式翻唱 |
| 音乐 | [演奏·乐器](https://www.acfun.cn/v/list137/index.htm) | 137 | 乐器演奏或演示 |
| 音乐 | [Vocaloid](https://www.acfun.cn/v/list103/index.htm) | 103 | 以 Vocaloid 音源和创作为主的作品 |
| 生活 | [生活日常](https://www.acfun.cn/v/list86/index.htm) | 86 | 日常记录、生活 Vlog |
| 生活 | [美食](https://www.acfun.cn/v/list89/index.htm) | 89 | 烹饪、探店、美食分享 |
| 游戏 | [主机单机](https://www.acfun.cn/v/list84/index.htm) | 84 | 主机或单机游戏实况、攻略 |
| 游戏 | [网络游戏](https://www.acfun.cn/v/list186/index.htm) | 186 | 以网游玩法为主的内容 |
| 游戏 | [手机游戏](https://www.acfun.cn/v/list187/index.htm) | 187 | 以手游玩法为主的内容 |
| 科技 | [科技制造](https://www.acfun.cn/v/list90/index.htm) | 90 | 工程制作、机械、科技演示 |
| 影视 | [电影杂谈](https://www.acfun.cn/v/list193/index.htm) | 193 | 电影评论、解读 |

平台要求分区和标签贴合内容，参见 [AcFun 社区管理条例](https://m.acfun.cn/v/?ac=16012740)。
