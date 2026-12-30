# 小克像素MV 核心算法与渲染范式手册

本文档沉淀「小克像素MV」（以方大同《回留》终版 `hl3_*` 实战验证通过的管线为基准）的数学公式、昼夜色板、5 层光照辉光合成器、前景视差换龄遮罩、分域 `1-bit` 落幕与并行压制标准代码模板。

---

## 1. 「一日一生」首尾同构闭环与时间反推坐标

核心思想：**先按乐句定速度 `SPEED_SEG`，再积分得位移 `CHAR_X`，最后由 `char_x(t_cue)` 反推所有街区分界与闭环偏移 `W_LOOP`**。

```python
# 1) 分段速度 -> 0.5s Hanning 平滑 -> C1 连续位移积分
def _build_paths(speed_seg, x0, total_frames, fps=30):
    n = total_frames + 1
    ts = np.arange(n) / fps
    v = np.zeros(n, dtype=np.float64)
    for a, b, s in speed_seg:
        v[(ts >= a) & (ts < b)] = s
    k = int(0.5 * fps)
    ker = np.hanning(2 * k + 1); ker /= ker.sum()
    vs = np.convolve(np.pad(v, (k, k), mode="edge"), ker, mode="valid")
    x = x0 + np.concatenate([[0.0], np.cumsum(vs[:-1] / fps)])
    return ts, vs, x

# 2) 首尾同构闭环：终点在 W_LOOP 处完整复建起点建筑（仅改变昼夜与留白遗物）
W_LOOP = char_x(t_arrive_origin_end) - STOP_REL_X
# 渲染时同时挂载：
#   draw_origin_set(c, ox=0.0, final=False)
#   draw_origin_set(c, ox=W_LOOP, final=True)

# 3) 临界阻尼弹簧相机 + 构图偏置 frac(t) + 首尾锁帧
def _build_cam(ts, char_x_arr, char_v_arr, w_loop, W=480, fps=30):
    frac = np.array([0.42 + 0.25 * win(t, 89.6, 99.4, 1.8) for t in ts])
    target = char_x_arr - frac * W + np.clip(char_v_arr, -30, 30) * 0.9
    cam = np.zeros(len(ts))
    c, cv, om, dt = 0.0, 0.0, 1.15, 1.0 / fps
    for i in range(len(ts)):
        a = om * om * (target[i] - c) - 2 * om * cv
        cv += a * dt; c += cv * dt; cam[i] = c
    w0 = np.array([sstep(12.6, 19.5, t) for t in ts])
    cam = np.maximum(cam * w0, 0.0)
    w1 = np.array([sstep(219.5, 228.5, t) for t in ts])
    return cam * (1 - w1) + w_loop * w1
```

---

## 2. 13 节点 `TOD` 昼夜色板表与阵雨去饱和

字段：`((t_norm_or_s), sky_top, sky_mid, sky_hor, ambient_rgb_mul, far_mountain, water, stars)`。按歌曲总时长线性缩放时间戳即可迁移到任意新歌。

| 阶段 | 天顶 `top` | 天中 `mid` | 地平 `hor` | 环境乘数 `amb` | 远景 `far` | 水面 `water` | 星空 `stars` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 黎明前夜 | `(16,20,46)` | `(40,40,80)` | `(100,78,112)` | `(0.46,0.46,0.64)` | `(40,40,70)` | `(34,42,78)` | `0.70` |
| 破晓紫粉 | `(50,58,112)` | `(138,102,146)` | `(240,162,136)` | `(0.78,0.68,0.74)` | `(88,76,112)` | `(100,100,146)` | `0.20` |
| 晨光暖金 | `(92,138,198)` | `(214,178,170)` | `(255,212,160)` | `(1.00,0.90,0.80)` | `(128,128,158)` | `(112,146,188)` | `0.00` |
| 上午晴蓝 | `(74,146,218)` | `(138,194,234)` | `(212,230,238)` | `(1.00,0.98,0.95)` | `(138,168,194)` | `(78,146,198)` | `0.00` |
| 正午高光 | `(58,144,234)` | `(126,198,246)` | `(226,242,250)` | `(1.06,1.05,1.02)` | `(150,186,214)` | `(68,156,218)` | `0.00` |
| 午后微暖 | `(88,126,196)` | `(206,178,160)` | `(255,206,142)` | `(1.04,0.91,0.76)` | `(150,132,152)` | `(130,140,170)` | `0.00` |
| 夕阳橘粉 | `(66,66,136)` | `(206,108,108)` | `(255,162,92)` | `(0.98,0.74,0.60)` | `(110,80,118)` | `(180,112,110)` | `0.00` |
| 暮色玫瑰 | `(42,44,102)` | `(146,78,108)` | `(238,118,88)` | `(0.80,0.60,0.62)` | `(78,58,98)` | `(120,78,108)` | `0.10` |
| 蓝调入夜 | `(22,30,74)` | `(50,58,116)` | `(118,98,146)` | `(0.52,0.54,0.74)` | `(44,46,86)` | `(40,52,96)` | `0.45` |
| 月夜深蓝 | `(12,16,40)` | `(24,30,66)` | `(56,50,94)` | `(0.38,0.40,0.58)` | `(28,30,58)` | `(22,30,62)` | `1.00` |
| 深夜墨蓝 | `(10,12,32)` | `(20,24,54)` | `(48,42,80)` | `(0.34,0.36,0.54)` | `(24,26,52)` | `(20,26,56)` | `1.00` |

- **阵雨压暗规则**：当 `rain_amt(t) > 0` 时，天空/远景/水面按 `0.62 * r` 向灰蓝 `(118, 126, 140)` 混合，`amb` 趋向 `(0.72, 0.76, 0.84)`，且 `rain_amt(t) >= 0.35` 时隐藏太阳。

---

## 3. 5 层景深 + Bayer 光照图 + 量化自发光辉光

`Ctx` 持有 4 张 RGBA 色彩层（`mid`, `gb`, `gf`, `fore`）与 3 张 RGB 自发光层（`em_mid`, `em_g`, `em_f`）：
1. 角色绘制顺序：`ghosts(c)` 在先，`protagonist(c)` 在后，统一贴入 `gb`；门廊立柱、木桌前缘、舞台观众画在 `gf` / `fore`，自然遮挡角色腿部。
2. 径向点光源 4 阶 Bayer 量化：
```python
def light_map(c):
    amb = np.array(c.P["amb"], np.float32)
    lm = np.broadcast_to(amb, (H, W, 3)).copy()
    for (x, y, r, col, k) in c.lights:
        x0, x1 = max(0, int(x - r)), min(W, int(x + r + 1))
        y0, y1 = max(0, int(y - r)), min(H, int(y + r + 1))
        if x1 <= x0 or y1 <= y0:
            continue
        d = np.sqrt((_XXf[y0:y1, x0:x1] - x) ** 2 + ((_YYf[y0:y1, x0:x1] - y) * 1.15) ** 2) / r
        fall = np.clip(1 - d, 0, 1) ** 1.6
        q = np.floor(fall * 4 + BAYER_W[y0:y1, x0:x1]) / 4.0
        lm[y0:y1, x0:x1] += q[..., None] * (np.array(col, np.float32) / 255.0) * k * (0.35 + 0.65 * c.night)
    return lm
```
3. 合成与像素化辉光：
```python
lumk = 0.35 + 0.65 * c.night
img += em * 0.55 * lumk
if em.max() > 1:
    e = Image.fromarray(np.clip(em, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3.5))
    g = np.floor(np.asarray(e, np.float32) / 24.0 + BAYER_W[..., None]) * 24.0
    img += g * 0.45 * lumk
```

---

## 4. 前景视差无缝换龄 & 舞台 LED 画中画回放

- **静态前景遮挡物（`1.5×` 视差，如树干/音箱柱）**：在换龄时刻 `tc` 严格与主角屏幕坐标重合：
  ```python
  xs = char_x(tc) - cam_x(tc)
  X = int(round((xs + cam_x(tc) * 1.5) - c.cam * 1.5))
  ```
- **动态前景车辆（如香港叮叮电车 `1.25×` 视差反向掠过）**：
  ```python
  xs = char_x(tc) - cam_x(tc)
  X = int(round(xs - (t - tc) * 120.0 - (c.cam - cam_x(tc)) * 1.25))
  ```
- **画中画回放起点（`build_led_frames`）**：在 worker 初始化时用 `render_world(t_origin, for_led=True)` 预渲染 6 帧起点小图并缩放至 `120×68`，在副歌高潮的大屏幕里叠扫描线循环播放，完成首尾情感呼应。

---

## 5. 分域 `1-bit` 象牙白线稿落幕 & `3:4` 封面整除裁切

```python
IV = np.array((236, 226, 202), np.float32)
CH = np.array((24, 22, 28), np.float32)
TONES4 = np.array([(24, 22, 28), (78, 72, 76), (156, 148, 132), (236, 226, 202)], np.float32)

def one_bit(img, em, prog):
    L = (img[..., 0] * 0.3 + img[..., 1] * 0.55 + img[..., 2] * 0.15) / 255.0
    lo, hi = np.percentile(L, 8), np.percentile(L, 99.3)
    Ln = np.clip((L - lo) / max(0.05, hi - lo), 0, 1)
    duo4 = TONES4[np.clip(np.floor(Ln * 3 + BAYER_W), 0, 3).astype(int)]

    Lp = np.pad(L, 1, mode="edge")
    Lb = sum(Lp[1 + dy:1 + dy + H, 1 + dx:1 + dx + W] for dy in (-1, 0, 1) for dx in (-1, 0, 1)) / 9.0
    gx = np.zeros_like(Lb); gy = np.zeros_like(Lb)
    gx[:, 1:] = np.abs(Lb[:, 1:] - Lb[:, :-1]); gy[1:, :] = np.abs(Lb[1:, :] - Lb[:-1, :])
    q2_ground = ((gx + gy) > 0.048) | ((Ln > 0.68) & (BAYER_W < (Ln - 0.68) * 1.8))
    q2_sky = L > 0.55  # 天空绝不做梯度描边，避免星点变 3x3 空心方框与月晕噪点
    q2 = np.where((np.arange(H) < (HORIZON - 1))[:, None], q2_sky, q2_ground)
    duo2 = np.where(q2[..., None], IV, CH)

    warm = em.sum(axis=2) > 95  # 留住最后一扇暖光窗
    duo4[warm] = (255, 188, 104); duo2[warm] = (255, 188, 104)
    selA = BAYER_W < clamp(prog * 2); selB = BAYER_W < clamp(prog * 2 - 1)
    img[selA] = duo4[selA]; img[selB] = duo2[selB]
    return img
```

- **`3:4` 竖版封面尺寸铁律**：从 `480×270` 裁取 `201px` 宽（`crop = img[:, x0:x0+201]`）→ `4×` 放大为 **`804×1080`** → `UI` 画布为 `268×360`（`804 = 268×3`, `1080 = 360×3`，完全整数对齐，零字形错位）。

---

## 6. 6 进程内存安全压制与零损封装模板

- **分块编码（每块 `libx264 -preset medium -crf 15 -tune animation -pix_fmt yuv420p bt709`，`--workers 6`）**；
- **合流封装（无 `-shortest`！）**：
  ```powershell
  ffmpeg -y -v warning -f concat -safe 0 -i list.txt -i audio.m4a -i cover_16x9.png `
    -map 0:v:0 -map 1:a:0 -map 2:v:0 `
    -c:v:0 copy -c:a copy `
    -c:v:1 mjpeg -disposition:v:1 attached_pic `
    -movflags +faststart output_1080p.mp4
  ```
