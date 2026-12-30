<div align="center">

# 🎬 Code-Driven MV Skills（纯代码歌曲 MV 导演引擎合集）

**告别 AI 抽卡崩脸与字幕发糊 —— 三套 100% 纯 Python 代码驱动的歌曲 MV 制作 Agent Skills**

![Code-Driven MV Skills Banner](./assets/banner.png)

[![License: MIT](https://img.shields.io/badge/License-MIT-34D399.svg)](./LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9+-38BDF8.svg)](./requirements.txt)
[![Output: 1080p](https://img.shields.io/badge/Output-1080p%20%2F%204K%20SSAA-F59E0B.svg)](#一三套核心引擎速览)

</div>

---

## 为什么做这套开源技能？

用传统文生视频 / 图生视频做歌曲 MV 时，常遇到四个硬伤：**角色帧间崩脸、中文歌词发糊、画面全靠抽卡、无法精准卡在鼓点与逐词乐句上**。

本项目将实战沉淀的三条**正交纯代码动画渲染管线**封装为标准 AI Agent Skills（兼容 **Antigravity / Claude Code / Cursor / Codex**），输入任意一首歌曲即可完成：**母带声纹节拍与逐词校准 → 原创分镜设计 → 纯代码渲染 1080P 成片 → `ffprobe` 硬门禁审计 → 双规格封面与发布文案自动交付**。

---

## 一、三套核心引擎速览

| 技能名称 | 适用曲风与题材 | 核心渲染与工程黑科技 | 关键技术规格 |
| :--- | :--- | :--- | :--- |
| **[`retro-game-pixel-mv`](./skills/retro-game-pixel-mv/SKILL.md)** | 欢快节奏、鬼马玩梗、高密度歌词彩蛋 | **双层整数像素网格**（`320×180` 世界层 + `640×360` 1-bit 点阵字）、五维反套路组合、10 种街机玩法、2.5s 8-bit 投币开机音 | `320×180` ×6 + `640×360` ×3 → `1080p`，`16×22` 零漂移精灵 |
| **[`小克像素mv`](./skills/小克像素mv/SKILL.md)** | 抒情、R&B、民谣、人物传记与成长遗憾 | **时间反推空间坐标 `X(t)=∫v(t)dt`**、`80×80` 写实头身比胶囊骨骼自动贴地、前景 1.5× 遮罩无缝换龄、分域 `1-bit` 象牙白线稿闭环 | `480×270` ×4 + `640×360` Zpix ×3 → `1080p`，全片零硬切一镜到底 |
| **[`赛璐璐视频skill`](./skills/赛璐璐视频skill/SKILL.md)** | 国漫 / 日漫治愈系手绘剧场版 | **4K SSAA 超采**水彩底块 + 暖墨线前景、**正/侧与纯背影双骨架彻底隔离**、2.39:1→16:9 画幅呼吸、**10 项解剖与物理红队硬门禁** | `3840×2160` 2× SSAA → `1080p`，强制先过目视红队审查再压片 |

---

## 二、快速安装（两种方式任选）

### 方式 A：下载压缩包一键安装（推荐，零门槛）
1. 下载本仓库 [Releases 压缩包](https://github.com/messitecladillo-art/-mv/releases)（或点击右上角 `Code -> Download ZIP` 解压）。
2. 运行对应系统的一键脚本，按提示选择安装到 **Antigravity / Claude Code / Cursor / Codex**：
   - **Windows**：双击运行 `install_windows.bat`
   - **macOS / Linux**：终端执行 `chmod +x install_mac_linux.sh && ./install_mac_linux.sh`

### 方式 B：命令行手动安装
```bash
git clone https://github.com/messitecladillo-art/-mv.git
cd -mv

# 安装 Python 渲染与音频剖析依赖（另需系统已装 ffmpeg / ffprobe）
pip install -r requirements.txt
```
将 `skills/` 下的 3 个文件夹复制到你的 Agent 全局技能目录（如 `~/.gemini/config/skills/` 或 `~/.claude/skills/`）；若使用 Antigravity 插件模式，也可将整仓放入 `~/.gemini/config/plugins/code-mv-skills/` 实现整包开关与 `rules/AGENTS.md` 自动路由。

---

## 三、如何触发使用

安装完成后，在对话中直接提供歌曲路径或歌名即可触发对应引擎：

```text
/retro-game-pixel-mv 用这首歌做一支复古像素风 MV：./songs/普通朋友.m4a
/小克像素mv          按一镜到底写实像素电影范式制作：./songs/程艾影.m4a
/赛璐璐视频skill     纯代码 4K 超采制作治愈系赛璐璐 MV：./songs/听海.m4a
```

每条管线均内置自动化预处理与硬门禁校验脚本：
- `skills/retro-game-pixel-mv/scripts/pixel_mv_analyzer.py` & `pixel_game_mv_engine.py`
- `skills/小克像素mv/scripts/xk_scaffold.py`、`xk_actor_lib.py`、`xk_audit_mp4.py`
- `skills/赛璐璐视频skill/scripts/cel_audit_mp4.py` & `references/anatomy_scene_redteam.md`

---

## 四、仓库目录结构

```text
.
├── assets/banner.png                   # 三引擎视觉展示横幅
├── plugin.json                         # Antigravity 整包插件清单
├── rules/AGENTS.md                     # 按曲风自动分派三引擎路由规则
├── skills/
│   ├── retro-game-pixel-mv/            # 引擎 01：复古街机双层像素 MV
│   ├── 小克像素mv/                      # 引擎 02：写实骨骼一镜到底像素电影
│   └── 赛璐璐视频skill/                 # 引擎 03：4K 超采纯代码赛璐璐 + 红队门禁
├── install_windows.bat                 # Windows 跨客户端一键安装 + 环境自检
├── install_mac_linux.sh                # macOS / Linux 一键安装
├── requirements.txt                    # Python 依赖清单
└── LICENSE                             # MIT 开源协议
```

---

## 五、开源协议

本项目基于 [MIT License](./LICENSE) 开源，欢迎 Star、Fork、提 Issue 与 PR，一起用代码探索确定性 AI 影像工程。
