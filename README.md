<img src="demo/assets/logo.svg" alt="huh? logo" width="160">

# huh? hcmut whisperer

After about 5 years as a student at HCMUT, I'm still not really into our LMS notifications.
At least 10 times a semester I asked: "huh? Có bài test à?"

So this app checks myBK and the LMS for you every morning, and tells you when something changes:

- Your exam or class moved to another room or time
- New files, announcements and assignments on the LMS
- Deadlines coming up in the next 3 days

It is just my side project, **unofficial**. Use it at your own risk.

It currently only supports desktop notifications. Telegram or Discord notifications will be updated later.

## What you need

- A Mac or a Windows PC.
- [Python](https://www.python.org/downloads/) 3.11 or newer
- [Git](https://git-scm.com/downloads)
- Chrome, Edge 

## Where is my data?

On your computer only, in the `.hcmut-whisperer` folder of your home folder. There is no server of mine and no tracking. The one exception is what you ask Claude or Codex through MCP, see below.

- The app never sees or saves your password. You type it on the school's own page.
- Your sign-in session is saved encrypted.
- It only reads from myBK and the LMS. It never submits or changes anything there.

To delete everything: **Cài đặt → Xóa toàn bộ dữ liệu**.

## Why not just a website?

I know the ideal is a public site where you just log in and use it. But then I would hold your personal data, like your student ID, and I don't really want to deal with the legal things. So self-hosted should be good (at least for me).

And why Python? I know it is not the best for performance, but I guess more students have Python on their machine than Go kkkk.

## Install

**Mac**

```bash
git clone https://github.com/hieunghuu/mybk-notifier.git
cd mybk-notifier
python3.12 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/hcmut start
```

If you have another version, change `python3.12` to match, like `python3.11` or `python3.13`. Don't use plain `python3`: on many Macs it is Apple's Python 3.9, which is too old.

**Windows** (PowerShell)

```powershell
git clone https://github.com/hieunghuu/mybk-notifier.git
cd mybk-notifier
python -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\hcmut start
```

Keep the folder after installing, because the app runs from it.

## First time

1. `hcmut start` opens the app in your browser.
2. Click **Đăng nhập** and sign in on the real HCMUT page. The window closes by itself.
3. Turn on what you want: notifications, start with the computer, MCP.
4. Click **Xong**. Done!

The first check only saves your current schedule. You will see changes from the next check.

After that the app stays in the menu bar (Mac) or the system tray (Windows) and checks at 07:00 every day.
If the computer was asleep, it checks when you open it. You can change the time in **Cài đặt**, and the language too.

## Commands

On a Mac, run these from the project folder with `.venv/bin/` in front. On Windows, use `.venv\Scripts\`.

| Command | What it does |
|---|---|
| `hcmut start` | Start the app, or open it again |
| `hcmut stop` | Stop the app |
| `hcmut check` | Check now and print the changes |
| `hcmut login` | Sign in again |
| `hcmut logout` | Sign out |

## Ask Claude or Codex about your schedule (optional)

In **Cài đặt → Bật MCP**, turn it on and click **Thêm vào Claude** or **Thêm vào Codex**. Restart that app, then ask something like "tuần này mình thi môn gì?".

**Know this before you turn it on:** when you ask, the schedule and course information this app returns is sent to Anthropic (Claude) or OpenAI (Codex) if you use their cloud models. That is how these AI apps work, not a bug in this app. Your HCMUT password and sign-in session are never included.

If you leave MCP off, AI apps cannot ask this app for anything.

## Something is wrong?

- **The page says the app is off, or needs to be opened again:** run `hcmut start`.
- **Session expired:** click **Đăng nhập** and sign in again.
- **The check button is grey:** you can check once every 5 minutes, to go easy on the school's servers.
- **No notifications on a Mac:** open System Settings → Notifications and allow **Script Editor**.
- **Anything else:** open **Cài đặt → Nhật ký**, then tell me in [Issues](https://github.com/hieunghuu/mybk-notifier/issues). Please don't post your student ID or schedule.

## Update

```bash
git pull
.venv/bin/pip install -e .
.venv/bin/hcmut stop
.venv/bin/hcmut start
```

## Uninstall

Turn off **Chạy khi mở máy** and delete your data in **Cài đặt**, run `hcmut stop`, then delete the project folder.
If you added it to Claude or Codex, first click **Gỡ khỏi Claude** or **Gỡ khỏi Codex** in **Cài đặt**.
