---
name: retro-game-pixel-mv
description: >-
  Reverse-engineers, designs, and programmatically renders retro arcade & multi-genre game-metaphor
  pixel-art narrative MVs (复古街机 × 多游戏机制隐喻 × 动态漫画分镜 × JRPG 打字机歌词盒像素动画 MV).
  Enforces a deterministic Dual-Grid pixel architecture (320x180 chunky world + 640x360 crisp bitmap CJK UI,
  integer nearest-neighbor scaled to 1080p/720p), 16x22 dark-outlined chibi sprites with zero drift,
  5-Act chromatic/luma contrast curve (dark neon indigo -> explosive daytime 8-bit platformer -> desaturated
  monochrome flashback -> surreal mini-game medley -> pause-freeze & fireworks arcade outro), 2.5s pre-song
  8-bit coin-drop SFX boot with clean studio vocals, and 10 reusable game-genre scene archetypes.
  Use when the user asks to reverse-engineer a pixel-art / 8-bit / arcade narrative MV, design a game-metaphor
  storyboard for any song, or build/render a code-driven pixel animation MV without AI sprite drift.
---

# 复古多游戏机制像素叙事 MV 引擎 (Retro-Game Pixel Narrative MV)

本技能将爆款像素动画 MV（以 4:54 标杆样本《麦恩莉·双人模式》全帧逆向测绘为底座）抽象为**可跨曲风、跨题材泛化的代码驱动像素叙事 MV 工程体系**。核心哲学：**用一台统一的游戏卡带隐喻包裹整首歌，每句歌词触发一个可玩的电子游戏机制，用双层像素网格彻底消除 AI 角色崩坏与中文字体糊边。**

---

## 一、 七大核心工程铁律

### 1. 统一卡带母题与“五维反套路自由组合”架构（严禁模板撞车）
严禁将歌曲拍成毫无关联的随机像素图集，更**严禁连续两首歌复刻同一套结构套路**（例如每首必出 `黑屏开机 → 三格漫画 → Boss 战 → 老虎机 → PAUSE → CONTINUE?`）。制作任意新歌前，必须先从 **5 个正交自由拼装维度** 中为该曲量身定制独家配方（完整组合矩阵见 [game_metaphor_design_system.md](./references/game_metaphor_design_system.md)）：
1. **宏观叙事骨架（6 选 1 或混搭）**：
   - `Arcade-Quest`（经典街机多关切换）
   - `Desktop-OS / Phone Cinema`（千禧 Win95/XP 桌面、老播放器、聊天框反复打字删除、系统弹窗报错、逐个关窗——**彻底抛弃传统 HUD 与 RPG 框**）
   - `Hardware-Evolution`（跨硬件世代升降维：`1-bit 黑白掌机 → Game Boy 四色绿 → FC 8-bit → GBA 16-bit → PS1 伪 3D 霓虹线框 → 降维熄屏`）
   - `One-Take-Scroll`（伪一镜到底横/纵长卷：角色不停走，背景无缝穿梭四季/年代/晴雨）
   - `Ouroboros-Rewind`（物理倒带闭环：开场即结局碎片，副歌触发 `<< REW` 逐帧拼回初遇）
   - `Rhythm-Montage / Zine`（快切音游下落谱 / 杂志剪贴手账拼贴）
2. **镜头机位与画幅语法（禁止全片清一色平视 2D 侧视！）**：
   - 混搭 **第一人称 POV（车窗/眼镜起雾/相机取景器/驾驶舱）**、**斜 45° 等轴测微缩房间（Isometric Diorama）**、**GBA 俯视平面图**、**PC-98 级大画幅像素特写（眼眸倒影/手部微距/半身立绘）**，并可按段落**动态伸缩画幅（主歌 4:3 复古带边方屏 → 副歌炸开 16:9 满屏）**。
3. **色域与材质引擎（禁止全片默认深靛蓝夜空！）**：
   - 自由切换 `Game Boy 4 色液晶绿/暖琥珀`、`PC-98 高密网点 Citypop`、`Win95/Y2K 灰银拟物窗口`、`PICO-8 高饱和撞色 / 无黑边绘本软像素`、`VHS/CRT 模拟扫描线 + REC 时间码`。
4. **歌词视觉容器（禁止默认只用底部居中 RPG 框！）**：
   - 按曲风自由选用 **场景内自然承载（霓虹牌/地铁走马灯/聊天记录/信纸/MP3 歌词栏）**、**Galgame 全宽底部对话框 + 角色头像**、**音游节奏动能大字**、或 **极简无边框电影点阵字幕**。
5. **情绪高潮与收尾落点（彻底解除 `PAUSE + CONTINUE?` 强制绑定！）**：
   - 自由选用 `CRT 老电视缩成白线熄屏`、`桌面窗口逐个点 × 清空`、`磁带卡壳弹仓`、`色彩逐层剥离退回 1-bit 线稿`、`首尾帧无缝单曲循环` 等契合歌词的专属落幕。
- **反套路冷却规则**：若上一支 MV 用过 `三格漫画 / 老虎机 / PAUSE / CONTINUE?` 等桥段，下一支默认全部进入冷却池，优先启用本轮未出现过的机位、材质、歌词容器与收尾机制。

### 2. 双层像素网格架构（Dual-Grid Separation）
标杆实测揭示：高可读性与强复古味并存的关键不是单一分辨率，而是**世界画布与 UI/文字画布整数倍率分层**：
- **世界层（World Grid）**：`320×180`（先 `2×` 无插值放大到 `640×360` 与 UI 层合成，再由 FFmpeg `-vf scale=1920:1080:flags=neighbor` 做 `3×` 整数放大，画质与 1080p 直合逐像素等价，但内存降 **9 倍**、多进程压制提速 **5–6 倍**）；特写/漫画格/马里奥中景直接对世界层做 **`2×` 整数变焦（等效 `160×90` 粗颗粒）**，零额外绘制成本即获得浓郁 8-bit 块感。
- **UI 与中文字体层（Crisp UI Grid）**：`640×360`（`3×` 整数放大至 `1080p`，`2×` 至 `720p`），使用 1-bit 无抗锯齿点阵字体（优先 `Fusion Pixel 12px` / `Zpix`，Windows 原生 `SimSun 12/14/16px` 开启 `1-bit` 位图模式即可精准还原点阵汉字），彻底杜绝中文字变糊或与低分辨率世界层互相污染。
- **背景与角色铁律**：天空采用 **2×2 / 4×4 有序 Bayer 抖动色带**（禁用平滑渐变）；角色采用 **16×22 两头身 Q 版像素精灵**，强制 **`1px` 深色外描边（`#221A20`）** + **高反差阵营配色**（如 1P 冷蓝 vs 2P 亮黄 + 标志性发卡/道具），确保在暗夜、白昼、高饱和霓虹背景中均一眼可辨。

### 3. 动态情绪曲线与留存节奏（灵活反差，非单一模具）
参考实测全片 83 个镜头（均长 `3.50s`，中位数 `2.17s`，`P25–P75 = 0.67s–4.18s`），全片的核心原则是**在曲式转折点制造肉眼可见的亮度、色相、画幅或硬件世代阶跃**，而不是死板套用同一张五幕表：
- **开场钩子（`0–3s`）**：可做 2.5s 8-bit 音效开机，也可直接 **无开机冷切进第一人称镜头 / 电脑桌面开机音 / 磁带推入卡座 / VHS 按下 PLAY 键**，视歌曲前奏氛围决定。
- **主歌 → 副歌反差引爆**：亮度阶跃（暗 → 爆亮 `Luma +80~100`）、画幅阶跃（4:3 窄屏 → 16:9 满屏）、机位阶跃（微距 POV → 俯视/航拍全景）、或画质阶跃（1-bit 黑白 → 16-bit 全彩）任选其二组合触发。
- **副歌 2 零复用铁律**：副歌 2 必须彻底切换机位、空间视角或玩法容器（例如副歌 1 是横版街景，副歌 2 切等轴测房间、第一人称车窗或音游光轨），严禁简单换色复读。
- **尾奏落幕**：匹配歌词情绪做专属收束（熄屏 / 关窗 / 退带 / 退色 / 首尾闭环 / 街机续关任选，禁止每首都默认 `PAUSE + CONTINUE?`）。

### 4. 逐句词画游戏化转译五法
每句歌词必须命中至少 1 种可视化策略，禁止“空镜配字幕”超过 `4s`：
1. **字面机制化**：如“无风的海” → `风力 0` 角标 + 孤舟；“没时限” → 倒计时 `298 -> ∞` / `PAUSE`；“模糊了视线” → 实时像素马赛克降采样模糊再恢复清晰；“是福是祸” → 老虎机滚轮停在对应汉字。
2. **情绪拟怪化**：把抽象负面情绪具象为带血条的像素 Boss（如 `孤独怪` 乌云、`焦虑兽`、`截止日期怪`）。
3. **元界面破壁（Meta-UI）**：`屋檐 GET!`、`LEVEL UP!`、`STAGE CLEAR!`、`成就解锁 +100`、`2P 加入?`。
4. **漫画分镜与四宫格**：用白边漫画格/拍立得四宫格压缩情绪节奏，配合头顶漫画气泡（`!`, `?`, `♪`, `♥`, `💔`, `...`, 短词）。
5. **微距特写插入与呼应**：每 `30–45s` 插入 1 个整数 `2×` 微距镜头（投币口、指尖相触、面部特写+辐射速度线、街机屏幕），打破全景疲劳。

### 5. 音画纯净原则（前导 8-bit 音效 + 正歌零污染）
实测验证：8-bit 投币音效（`ding-DING!`）严格只放在**歌曲开唱前的 `2.5s` 开机黑屏窗口**，立刻建立街机仪式感；**人声进入后保持原曲母带 100% 干净（`-14 LUFS` 归一化）**，绝不在人声上叠杂乱的蜂鸣音效，所有战斗/获得/裂开反馈全部通过高张力像素拟声字与游戏 UI 动效静默传达。

### 6. 多形态歌词容器与防遮挡安全区
- **歌词视觉容器按题材任选**（打破单一底部白盒审美疲劳）：
  1. **经典 JRPG 打字机框**（`Y = 87.5%–95.0%`）：适合传统 RPG 冒险题材；
  2. **场景内自然承载（Diegetic）**：直接把歌词渲染进 Win95 记事本/聊天输入框/MP3 滚动条、地铁车厢 LED 跑马灯、PC-98 Galgame 底部全宽半透明框、或拍立得白边手写字；
  3. **极简电影/音游动能点阵字**：无边框大号 1-bit 描边字随鼓点或情绪变色/位移，释放 100% 画面纵深。
- **顶部动态 HUD 与平台水印避让**：HUD 仅在玩法需要时出现（无需强行全程挂条）；右下角 `X > 82%, Y > 78%` 始终预留为平台水印避让区。

### 7. 成片必附多平台发布「标题与简介」交付铁律
每支像素 MV 压制交付时，**必须同步在工程目录生成 `发布文案_标题与简介.md` 并在最终回复中直接给出可复制版本**，包含：
- **多平台标题备选**（B 站长标题 / 抖音·视频号短平快钩子标题 / 小红书氛围标题，各 2–3 条，突出“歌曲名 + 歌手 + 游戏卡带隐喻/核心视觉彩蛋”）；
- **标准视频简介**（卡带故事梗概 + 关键歌词游戏化彩蛋时间戳导览 + 原曲版权致谢）；
- **高转化话题标签（Hashtags）**（歌曲/歌手 + 像素动画/复古游戏/情绪垂类标签）。

### 8. 连续动画、角色骨架与写实近景“零 Mixels”统一铁律
- **拒绝定格感与抄袭模仿**：严禁退化为“单张静态大图 + 镜头推拉 + 粒子”的定格 PPT 幻灯片，全片必须保持 30fps 代码驱动连贯动态；严禁抄袭、照搬或变相复刻其他作品及前作的标志性桥段与构图。
- **角色骨架与随身道具锚定（防穿帮）**：
  - 所有肢体与道具（双腿胯部、背包、乐器等）必须严格绑定躯干动态基准坐标（`tx`），迈步循环仅摆动小腿与脚掌（大腿根锁定胯下），杜绝前倾/爬坡时腿身分离或道具悬空；
  - 坐姿必须关闭背后飘动衣摆且臀底贴实座面，行走强风衣摆仅限底边 `1–2px` 细斜角微扬，禁止在后腰堆出厚重方块凸起；
  - 正式压片前，必须渲染一张多姿势全步态放大精灵表（含行走/爬坡/坐姿全帧）目视验收无断层。
- **写实人物近景与“零 Mixels”像素颗粒统一**：
  - 严禁用粗暴 PIL 几何多边形/椭圆硬画大尺寸抽象人脸近景；
  - 需要人物情绪近景时，优先生成**纯绿幕（`#00FF00`）双帧像素锁定写实立绘（睁眼 / 眨眼微风帧）**，去绿溢抠像后**必须压回与背景完全相同的 `320×180` 世界像素网格并合入 `world` 层**（严禁以高分辨率贴在 `640×360` UI 层导致“人物过清晰、与粗背景突兀割裂”的 Mixels 现象）；
  - 同步执行 **16–20 色 16-bit 限色调色板量化（无平滑渐变）+ `1px` 深色外描边**，并与背景、前景动态粒子形成三层景深；若人物构图被上下截断，必须贴齐画幅边界消除悬空平切边。

---

## 二、 自动化工作流与内置工具

### 工作流 A：逆向拆解任意参考像素 MV（`pixel_mv_analyzer.py`）
当用户提供一条参考像素/复古游戏 MV 要求分析规格、网格倍率或节奏结构时执行：
```powershell
python "<SKILL_DIR>\scripts\pixel_mv_analyzer.py" analyze --input "<视频路径>" --outdir "<输出目录>"
```
产出：`metrics.json`（像素周期、切镜数、ASL/分位数、10s 亮度饱和度弧线、运动步进直方图、LUFS、BPM）、全景接触表 `overview_grid.jpg` 与切点转场解剖图 `transitions_grid.jpg`。

### 工作流 B：音频预处理 + 8-bit 开机投币前导音轨生成
为任意目标歌曲生成 `-14 LUFS` 标准化音轨、自动拼接 `2.5s` 纯代码合成的 8-bit 投币前导音效，并导出 Whisper 歌词初稿与分镜计划骨架：
```powershell
python "<SKILL_DIR>\scripts\pixel_mv_analyzer.py" prep-audio --audio "<歌曲路径>" --outdir "<工程目录>" --with-coin-boot
```

### 工作流 C：声明式编排并渲染代码驱动双层像素 MV（`pixel_game_mv_engine.py`）
1. **基于 [`references/storyboard_schema.json`](./references/storyboard_schema.json) 编写全片分镜 JSON**，自由组合引擎内置的 **10 大复古游戏场景原型**（`arcade_boot`, `comic_panels`, `parallax_street`, `boss_fight`, `platformer`, `photo_grid`, `surreal_vortex`, `slot_machine`, `amusement_ferris`, `continue_outro`）、**6 种转场**（`hard_cut`, `white_flash`, `pixel_dissolve`, `mosaic_blur`, `crossfade`, `vertical_pan`）、自定义角色配色/发饰/道具、成就弹窗与逐字打字机歌词。
2. **干跑校验分镜 JSON 合法性（零时间裂缝 / 字段齐全）**：
   ```powershell
   python "<SKILL_DIR>\scripts\pixel_game_mv_engine.py" --plan "<plan.json>" --check-only
   ```
3. **2 秒渲染全场景视觉抽检拼图（Preview QA）**：
   ```powershell
   python "<SKILL_DIR>\scripts\pixel_game_mv_engine.py" --plan "<plan.json>" --preview-grid "<preview.png>"
   ```
   用视觉读取 `<preview.png>`，强制核查：① 角色轮廓与背景反差清晰无淹没；② 点阵中文歌词零豆腐块、零模糊抗锯齿、未撞水印区；③ 漫画分镜格与顶部 HUD 无重叠穿帮。
4. **全片无损近邻放大压制 1080p/720p MP4**：
   ```powershell
   python "<SKILL_DIR>\scripts\pixel_game_mv_engine.py" --plan "<plan.json>" --audio "<audio_with_boot.wav>" --output "<output.mp4>"
   ```
5. **成片强制终检（Validation Gate）**：
   - 运行 `ffprobe` 核验分辨率（`1920×1080` 或 `1280×720`）、`30fps`、`yuv420p` 及音画时长差 `< 0.05s`；
   - 从成片抽取关键高潮与转场帧目视核验，并抽听 `0–5s` 确认 8-bit 投币音效与原曲衔接精准无爆音。
6. **配套交付发布文案（标题与简介）**：
   - 同步输出 `发布文案_标题与简介.md` 并在交付回复中直出 B 站 / 抖音 / 小红书标题、带彩蛋时间戳的简介与话题标签。

---

## 三、 参考文档与脚本索引
- 标杆定量逆向数据、跨题材 4 套母版与词画转译字典：[references/game_metaphor_design_system.md](./references/game_metaphor_design_system.md)
- 可直接运行的分镜工程 JSON Schema 模板：[references/storyboard_schema.json](./references/storyboard_schema.json)
- 参考 MV 逆向拆解与音频/8-bit 前导音生成工具：[scripts/pixel_mv_analyzer.py](./scripts/pixel_mv_analyzer.py)
- 双层像素网格多游戏机制 MV 渲染引擎：[scripts/pixel_game_mv_engine.py](./scripts/pixel_game_mv_engine.py)
