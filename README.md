# 📖 Kindle 同步看板 (Kindle-Board)

> **让闲置 Kindle 变身实用、可自由组合的超低功耗桌面/镜前墨水屏看板。**  
> 手机端随时随地编排天气、倒数日、农历进度、习惯打卡、人教版小学英语生词与待办事项；基于 Kindle 原生 `powerd` 硬件深度休眠，每天定点静默同步，充一次电稳定续航数周！

<p align="center">
  <b>简体中文</b> | <b><a href="README_EN.md">English</a></b>
</p>

<p align="center">
  <img src="docs/images/preview.png" width="460" alt="Kindle同步看板实机渲染预览" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License" />
  <img src="https://img.shields.io/badge/Python-3.9%2B-green.svg" alt="Python" />
  <img src="https://img.shields.io/badge/Docker-Ready-2496ED.svg" alt="Docker" />
  <img src="https://img.shields.io/badge/Kindle-Paperwhite%203%2F4%2F5%2FVoyage%2FOasis-orange.svg" alt="Kindle" />
</p>

---

## ✨ 核心特性

- ⚡ **Kindle 原生 `powerd` 硬件深度休眠 + 定点省电同步**  
  摒弃容易被系统唤醒锁拒绝的 `preventScreenSaver=1` 假休眠，改为顺应 Kindle 原生 `powerd` 状态机（`Screen Saver` -> `Ready to suspend` -> `rtcWakeup` 硬件挂起）。默认每天 **06:00 与 18:00**（北京时间）准时唤醒，联网比对 `/version`（支持 `ETag` / `304 Not Modified`，内容无变化直接跳过下载与刷屏），完成后等待 Wi-Fi 射频彻底下电再深睡，KPW3 实测 **12 小时仅耗电 ~4%**。
- 🔋 **右上角实时电量显示与低电量保护**  
  Kindle 同步时顺带上报自身电量（零额外请求），看板右上角直接以纯黑矢量电池图标展示实时百分比，电量 ≤ 15% 自动反白高亮警示，低于 10% 自动进入 6 小时低电量保护休眠；手机端顶部同步展示 Kindle 实时电量。
- 🧩 **自由模块化自定义组合排版**  
  手机 Web 管理后台支持像小组件一样**按需添加/移出模块、自由调整上下顺序、设置展示条数**，并提供 4 套一键预设（日常桌面 / 学习背词 / 经典极简 / 全能展示）。动态高度分配引擎自动适配 1~5 个模块组合，零重叠不裁切：
  - **顶部 / 底部配件**：公历大日期、纯本地计算的**农历/干支生肖/二十四节气/传统节日**、**年度进度条**、**右上角迷你天气**、**底部便签/鼓励语**；
  - **🌦️ 天气预报卡片**：基于 Open-Meteo 免费免 Key 接口，支持手绘纯黑矢量天气图标、体感/湿度/降水概率、今明后 3 天预报与出行建议（服务端按粗粒度缓存，不破坏低功耗）；
  - **⏳ 倒数日与纪念日**：支持 1~3 张并排大字卡片，支持倒数「还有 X 天」与正数「已坚持 X 天」；
  - **✅ 每日习惯打卡**：近 7 日黑白点阵实心圆白勾矩阵 + 连续打卡天数徽章，手机端支持今日打卡与近 7 日补签；
  - **🔤 重点生词（内置人教版 PEP 小学 3~6 年级词库）**：内置三年级上册至六年级下册共 8 册（按 Unit 1 ~ Unit 6 分单元）及进阶词库，支持**整册随机 / 单单元随机 / 随机不重复与学习进度追踪 / 一键换一批（6 词）**，同时支持手动输入单词自动查词；
  - **📋 待办事项清单**：大字高对比度复选框清单，自动弹性利用剩余画布空间。
- 📡 **Wi-Fi 一键在线更新客户端脚本（OTA）**  
  初次用数据线装好 KUAL 插件后，后续调整休眠策略或升级脚本只需在 Kindle 的 KUAL 菜单点击 **「Wi-Fi 在线更新看板脚本」**，自动联网拉取最新脚本覆盖，彻底告别反复插线。
- 🔐 **管理后台密码鉴权 + 100% 纯黑高对比渲染**  
  手机管理面板支持密码验证（可通过 `KINDLE_ADMIN_PASSWORD` 环境变量自定义）；全文字与边框均采用 100% 纯黑色阶（`#000000`），远距离清晰如激光印刷。
- 🔄 **双模式全覆盖（越狱低功耗版 / 免越狱浏览器版）**  
  - **越狱模式（推荐）**：配合 KUAL 扩展插件实现按需手动刷新、每日定点超长待机与 Wi-Fi OTA 更新；按电源键随时解锁回原系统，锁屏自动恢复看板；
  - **免越狱模式**：接通电源线，打开 Kindle「体验版网页浏览器」访问 `/view` 即可按版本号增量静默刷新。

---

## 🛠️ 架构流程

```mermaid
flowchart LR
    A["📱 手机/电脑 Web 管理端"] -->|"组合模块 / 选词 / 待办 / 打卡 / 倒数日"| B["☁️ 服务端 (Python / Docker)"]
    B -->|"按需渲染 1072x1448 纯黑 PNG + ETag"| C["🖼️ /version & /screen.png"]
    D["📖 Kindle (06:00 / 18:00 唤醒或手动)"] -->|"1. 唤醒 Wi-Fi + 上报电量 ?bat="| C
    C -->|"2. 比对版本 (无变更直接 304 续睡)"| D
    D -->|"3. eips -f -g 单次全刷覆写屏保"| D
    D -->|"4. 等待 Wi-Fi 下电 -> powerd rtcWakeup 深睡"| D
```

---

## 🚀 服务端快速部署

服务端仅依赖 Python 标准库 + Pillow（内存占用 ~25MB，无需额外数据库或第三方天气 Key），支持 Docker 与原生 Python 部署。

### 方式一：Docker 一键部署（推荐）

```bash
git clone https://github.com/techbao666/Kindle-Board.git
cd Kindle-Board/docker

# 启动容器（默认端口 8085，数据保存在 ./data，可在 docker-compose.yml 设置 KINDLE_ADMIN_PASSWORD）
docker compose up -d
```

### 方式二：Python 直接运行

```bash
git clone https://github.com/techbao666/Kindle-Board.git
cd Kindle-Board

# 安装中文字体与国际音标矢量字体（Debian/Ubuntu）
sudo apt update && sudo apt install -y fonts-wqy-microhei fonts-wqy-zenhei fonts-dejavu-core

# 安装 Pillow 并启动（可选通过环境变量设置管理密码）
pip install -r server/requirements.txt
KINDLE_ADMIN_PASSWORD="你的管理密码" python3 server/server.py 8085
```

访问 `http://你的服务器IP:8085/` 即可进入手机端模块化管理中心！

---

## 📖 Kindle 客户端配置

### 1. 越狱模式（推荐，实现数周续航）

**前置要求**：Kindle 已越狱并安装了 **KUAL**（支持 LanguageBreak / WinterBreak / WatchThis 等主流越狱方案）。

1. 将 Kindle 通过**支持数据传输的 USB 数据线**连接到电脑；
2. 将本项目 `client/` 目录下的内容拷贝到 Kindle 存储根目录：
   - `client/dashboard.sh` -> Kindle 根目录（`/mnt/us/dashboard.sh`）；
   - `client/extensions/kindle_dashboard` -> Kindle 的 `extensions/kindle_dashboard`；
3. 编辑 Kindle 根目录的 `dashboard.sh`，将 `SERVER_URL` 改为你的服务端地址（注意保持 Unix LF 换行符）：
   ```sh
   SERVER_URL="http://你的服务器IP:8085/screen.png"
   ```
   *(可按需在脚本顶部修改 `MORNING_HOUR=6`、`EVENING_HOUR=18` 调整每日定点刷新时间)*
4. 安全弹出并断开 USB，打开 Kindle 书库里的 **KUAL** -> **【Kindle同步看板】**：
   - **【立即刷新一次看板】**：立刻拉取最新画面，并在刷新后自动切入屏保深度休眠；
   - **【启动定时自动看板 (低功耗)】**：立刻拉取最新画面并进入每天 06:00 / 18:00 硬件深睡循环（即使后台已在运行，再次点击也会自动重启并立即刷新）；
   - **【停止定时自动看板】**：干净停止后台守护进程；
   - **【查看运行状态与电量】**：在底部状态栏查看运行状态、电量与版本；
   - **【Wi-Fi 在线更新看板脚本】**：后续升级脚本时直接点击，自动从服务器 `/kindle-files.zip` 下载覆盖，无需再连电脑。

### 2. 免越狱模式（零门槛）

1. 让 Kindle 保持连接 Wi-Fi 并插上电源线；
2. 点击右上角菜单 -> **体验版网页浏览器**；
3. 访问 `http://你的服务器IP:8085/view`（页面每 60 秒轮询 `/version`，内容变化时自动无缝刷新）。

---

## 📱 适配设备与分辨率参考

| Kindle 设备型号 | 屏幕分辨率 | 适配状态 | 备注 |
| :--- | :--- | :---: | :--- |
| **Kindle Paperwhite 3 (KPW3)** | 1072 × 1448 (300 PPI) | 完美原生支持 | 实机深度休眠验证基准机型（FW ≤ 5.16.2.1.1） |
| **Kindle Paperwhite 4 (KPW4)** | 1072 × 1448 (300 PPI) | 完美原生支持 | 300 PPI 高清灰阶 |
| **Kindle Voyage (KV)** | 1072 × 1448 (300 PPI) | 完美原生支持 | 压感按键经典款 |
| **Kindle Oasis 1/2/3** | 1072 × 1448 / 等效 | 完美原生支持 | 屏幕显示效果极佳 |
| **Kindle 11 代 (基础版)** | 1072 × 1448 (300 PPI) | 完美原生支持 | 新一代基础款 |
| **Kindle Paperwhite 5 (KPW5)** | 1236 × 1648 (300 PPI) | 原生居中/自适应 | 6.8 寸大屏 |
| **Kindle 8 / 10 代 (青春版)** | 800 × 600 (167 PPI) | 自动缩放支持 | 基础款分辨率兼容 |

---

## ❓ 常见问题 (FAQ)

<details>
<summary><b>Q: 定时看板运行期间想临时看书或手动刷新怎么办？</b></summary>
直接短按一下 Kindle 底部物理电源键即可解锁回到正常系统（后台守护进程会自动暂停，绝不抢屏）。看完书再次按电源键锁屏会自动恢复看板显示；如需立刻拉取刚修改的内容，在 KUAL 点「立即刷新一次看板」或「启动定时自动看板」即可。
</details>

<details>
<summary><b>Q: 为什么插上电脑只充电、不弹出 Kindle 盘符？</b></summary>
绝大多数情况是手头使用的是「纯充电 Micro-USB 线」（只有供电两芯、没有数据芯）。更换一根支持数据传输的线并插到主机原生 USB 口即可；装好新版脚本后，以后更新只需用 KUAL 里的「Wi-Fi 在线更新看板脚本」，无需再插数据线。
</details>

<details>
<summary><b>Q: 为什么音标或某些符号显示为方块？</b></summary>
自行在 Linux 服务器部署时，请确保安装了 `fonts-wqy-microhei`、`fonts-wqy-zenhei` 和 `fonts-dejavu-core`（Docker 镜像已内置）。
</details>

---

## 📄 开源许可证

本项目基于 [MIT License](LICENSE) 开源。欢迎提 Issue、PR 或分享你自定义的看板组合！
