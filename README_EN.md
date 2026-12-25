# 📖 Kindle-Board

> **Turn your idle Kindle into a customizable, modular, ultra-low-power E-ink dashboard.**  
> Compose weather, countdowns, lunar calendar & year progress, 7-day habit tracker, graded vocabulary flashcards, and to-dos from your phone. Powered by Kindle's native `powerd` hardware suspend for weeks of battery life on a single charge!

<p align="center">
  <b><a href="README.md">简体中文</a></b> | <b>English</b>
</p>

<p align="center">
  <img src="docs/images/preview.png" width="460" alt="Kindle-Board E-Ink Real Screen Preview" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License" />
  <img src="https://img.shields.io/badge/Python-3.9%2B-green.svg" alt="Python" />
  <img src="https://img.shields.io/badge/Docker-Ready-2496ED.svg" alt="Docker" />
  <img src="https://img.shields.io/badge/Kindle-Paperwhite%203%2F4%2F5%2FVoyage%2FOasis-orange.svg" alt="Kindle" />
</p>

---

## ✨ Key Features

- ⚡ **Native Kindle `powerd` Hardware Deep Sleep & Scheduled Sync**  
  Works with Kindle's native `powerd` state machine (`Screen Saver` -> `Ready to suspend` -> `rtcWakeup`) instead of fighting kernel wakelocks with `preventScreenSaver=1`. Wakes twice daily (**06:00 & 18:00 CST** by default), checks `/version` (with `ETag` / `304 Not Modified` to skip unchanged refreshes), waits for Wi-Fi radio power-down, and returns to true hardware suspend (**~4% battery drain per 12h** measured on KPW3).
- 🔋 **Top-Right Battery Gauge & Low-Battery Protection**  
  Reports Kindle's real-time battery level piggybacked on sync requests (`?bat=XX`, zero extra overhead), rendering a crisp jet-black battery icon in the top-right corner (inverted alert badge at ≤ 15%, automatic 6h protective suspend at < 10%) and mirroring the status in the mobile web portal.
- 🧩 **Modular Customizable Widget Composition**  
  Add, remove, reorder, and tune item counts for widgets directly from your phone—with 4 one-tap presets and a two-phase elastic layout engine that never clips or overlaps:
  - **Header / Footer**: Large date & weekday, zero-dependency **Chinese Lunar calendar / 24 solar terms / festivals**, **year progress bar**, optional **mini weather pill**, and custom **footer memo**;
  - **🌦️ Weather Card**: Free, keyless Open-Meteo integration with crisp pure-black vector weather icons, 3-day forecast, feels-like / humidity / rain probability, and daily tips (coarse-grained caching to preserve battery);
  - **⏳ Countdowns & Milestones**: Up to 3 side-by-side large-number cards supporting both countdowns ("X days left") and count-up streaks ("X days kept");
  - **✅ Daily Habit Tracker**: 7-day high-contrast dot matrix with streak badges and mobile tap-to-check/backfill;
  - **🔤 Graded Vocabulary Cards**: Built-in PEP Primary School Grades 3–6 unit-by-unit vocabulary (8 books, 460 words) + advanced words, featuring **whole-book / per-unit shuffle, non-repeating round progress tracking, one-tap 6-word batch shuffle**, and manual dictionary lookup;
  - **📋 To-Do Checklist**: Large-font checklist that elastically fills remaining vertical space.
- 📡 **Wi-Fi Over-the-Air (OTA) Client Updates**  
  Once installed via USB the first time, future Kindle script updates can be pulled directly over Wi-Fi from KUAL (**"Wi-Fi 在线更新看板脚本"**)—no USB cable required.
- 🔐 **Password-Protected Mobile Portal & Pure-Black E-Ink Contrast**  
  Protected by configurable `KINDLE_ADMIN_PASSWORD`; rendered in 100% pure black (`#000000`) for laser-sharp legibility from 1–2 meters away.
- 🔄 **Dual Mode Support (Jailbroken & Non-Jailbroken)**  
  - **Jailbroken Mode (Recommended)**: KUAL extension with native `powerd` suspend; press the physical power button anytime to resume normal reading, and lock again to restore the board automatically;
  - **No-Jailbreak Web Mode**: Open Kindle Experimental Web Browser to `/view` for version-checked silent updates while plugged in.

---

## 🛠️ Architecture Workflow

```mermaid
flowchart LR
    A["📱 Phone/PC Web Portal"] -->|"Compose Widgets, Vocab, Todos, Habits"| B["☁️ Server (Python / Docker)"]
    B -->|"On-Demand 1072x1448 Jet-Black PNG + ETag"| C["🖼️ /version & /screen.png"]
    D["📖 Kindle (06:00 / 18:00 RTC or Manual)"] -->|"1. Wake Wi-Fi + Report ?bat="| C
    C -->|"2. Check Version (304 Skip if Unchanged)"| D
    D -->|"3. Single-Pass eips -f -g Over Screensaver"| D
    D -->|"4. Power Down Wi-Fi -> powerd rtcWakeup Suspend"| D
```

---

## 🚀 Server Deployment

Lightweight pure Python + Pillow (~25 MB RAM, zero external database or weather API key required).

### Method 1: Docker (Recommended)

```bash
git clone https://github.com/techbao666/Kindle-Board.git
cd Kindle-Board/docker

# Start container (Default port: 8085, persistent data in ./data)
docker compose up -d
```

### Method 2: Native Python

```bash
git clone https://github.com/techbao666/Kindle-Board.git
cd Kindle-Board

# Install Chinese & IPA vector fonts (Debian/Ubuntu)
sudo apt update && sudo apt install -y fonts-wqy-microhei fonts-wqy-zenhei fonts-dejavu-core

# Install Pillow and start (optional KINDLE_ADMIN_PASSWORD env var)
pip install -r server/requirements.txt
KINDLE_ADMIN_PASSWORD="your-password" python3 server/server.py 8085
```

Open `http://your-server-ip:8085/` in your browser to access the modular management portal!

---

## 📖 Kindle Client Setup

### 1. Jailbroken Mode (Recommended for Multi-Week Battery Life)

**Prerequisites**: Jailbroken Kindle with **KUAL** installed (LanguageBreak / WinterBreak / WatchThis).

1. Connect your Kindle to your PC using a **data-capable USB cable**;
2. Copy files from `client/` to your Kindle root storage:
   - `client/dashboard.sh` -> `/mnt/us/dashboard.sh`
   - `client/extensions/kindle_dashboard` -> `/mnt/us/extensions/kindle_dashboard`
3. Edit `dashboard.sh` on your Kindle (keep Unix LF line endings) and set `SERVER_URL`:
   ```sh
   SERVER_URL="http://your-server-ip:8085/screen.png"
   ```
   *(Optionally customize `MORNING_HOUR=6` and `EVENING_HOUR=18` at the top of `dashboard.sh`)*
4. Safely eject USB and open **KUAL** -> **Kindle同步看板**:
   - **立即刷新一次看板**: Fetches the latest board immediately, then enters screensaver deep sleep;
   - **启动定时自动看板 (低功耗)**: Fetches immediately and starts the 06:00 / 18:00 hardware deep sleep loop (restarts cleanly if already running);
   - **停止定时自动看板**: Cleanly stops the background daemon;
   - **查看运行状态与电量**: Displays daemon state, battery percentage, and version;
   - **Wi-Fi 在线更新看板脚本**: Pulls and applies the latest client scripts over Wi-Fi from `/kindle-files.zip`.

### 2. Non-Jailbroken Mode

1. Keep Kindle connected to Wi-Fi and power;
2. Open **Experimental Web Browser** and navigate to `http://your-server-ip:8085/view`;
3. Polls `/version` every 60 seconds and only reloads the image when content changes.

---

## 📱 Hardware & Resolution Compatibility

| Kindle Model | Resolution | Compatibility | Notes |
| :--- | :--- | :---: | :--- |
| **Kindle Paperwhite 3 (KPW3)** | 1072 × 1448 (300 PPI) | Native Supported | Primary verified hardware (FW ≤ 5.16.2.1.1) |
| **Kindle Paperwhite 4 (KPW4)** | 1072 × 1448 (300 PPI) | Native Supported | 300 PPI Carta HD |
| **Kindle Voyage (KV)** | 1072 × 1448 (300 PPI) | Native Supported | Classic haptic buttons |
| **Kindle Oasis 1/2/3** | 1072 × 1448 / Equivalent | Native Supported | High contrast screen |
| **Kindle 11th Gen (Basic)** | 1072 × 1448 (300 PPI) | Native Supported | Modern basic model |
| **Kindle Paperwhite 5 (KPW5)** | 1236 × 1648 (300 PPI) | Auto-Centered | 6.8" large screen |
| **Kindle 8th / 10th Gen** | 800 × 600 (167 PPI) | Auto-Scaled | Low-resolution models |

---

## ❓ Frequently Asked Questions (FAQ)

<details>
<summary><b>Q: How do I read books or refresh manually while the auto daemon is active?</b></summary>
Press the physical **Power Button** once to unlock Kindle normally—the daemon automatically pauses while you use the device and restores the dashboard once you lock the screen again. To force an immediate update, tap either manual refresh or start daemon inside KUAL.
</details>

<details>
<summary><b>Q: Why does my Kindle only charge without appearing as a USB drive?</b></summary>
Most often the Micro-USB cable is charge-only (missing data wires). Switch to a data-capable USB cable directly on a motherboard port. After the initial install, future updates can be done cable-free using the built-in KUAL Wi-Fi OTA menu item.
</details>

<details>
<summary><b>Q: Why do phonetic symbols show as square boxes (tofu)?</b></summary>
Ensure `fonts-wqy-microhei`, `fonts-wqy-zenhei`, and `fonts-dejavu-core` are installed on your Linux host (already included in the Docker image).
</details>

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
