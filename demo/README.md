# User manual

How to use hcmut whisperer, page by page. To install it first, see the [main README](../README.md#install).

The app opens in Vietnamese. To get the same button names as this manual, choose **English** on the setup page, or later in **Settings → Language**.

The student, courses and rooms in these pictures are made up.

- [Set up](#set-up)
- [Overview](#overview)
- [Updates](#updates)
- [Schedule](#schedule)
- [Deadlines](#deadlines)
- [Settings](#settings)
- [Menu bar icon](#menu-bar-icon)
- [Ask Claude or Codex](#ask-claude-or-codex)
- [When something goes wrong](#when-something-goes-wrong)

## Set up

Run `hcmut start`. The app opens in your browser.

![Setup page with four steps: sign in, notifications, startup and MCP](assets/setup.png)

1. Click **Sign in** and log in on the real HCMUT page. That window closes by itself.
2. Keep **Desktop** on to get notifications. Click **Send a test** to see if they work.
3. Turn on **Run at startup** if you want the app to start with your computer.
4. Leave **MCP** off, unless you want to [ask Claude or Codex](#ask-claude-or-codex).
5. Click **Done**.

The first check only saves your current schedule. Changes show up from the second check.

## Overview

Start here. It shows what changed and what is coming.

![Overview page: an exam room change, new updates, deadlines and exams](assets/overview.png)

- **Red card:** an exam changed. The old room is crossed out and the new one is next to it.
- **New:** the latest updates. A blue dot means you have not read it.
- **Deadlines:** work that is overdue or due in the next 3 days.
- **Exams:** all your exams this semester, with the days left.
- **Classes in the next 7 days:** scroll down to see it.

Click **Check now** to check right away. You can do this once every 5 minutes. Until then, the button shows when you can check again.

The bottom left corner shows if myBK and the LMS are connected.

## Updates

Everything that changed, newest day first.

![Updates page: a list of changes with filters](assets/updates.png)

- Click the title of an LMS update to open it on the LMS.
- Click the check mark to mark one update as read, or **Mark all read** for all of them.
- Use **Unread**, **All types** and **All courses** to filter the list.
- Click **Add to calendar** to put the new class time in Google Calendar. Exams have the same button on the red card.
- Click **…** for more, like **Download .ics**, for Apple Calendar or Outlook.

If you already added the old time to your calendar, delete that event yourself. The app cannot do it for you.

## Schedule

### Classes

![Schedule page: a week of classes with rooms](assets/schedule.png)

Use the arrows to change the week, and **This week** to come back.

### Exams

![Exam list with dates, rooms and calendar buttons](assets/exams.png)

**No room yet** means the school has not published the room.

**Download .ics** at the top saves the classes and exams of the whole semester in one file. Import it into your calendar app. The file does not update itself, so download it again if something changes.

## Deadlines

Your LMS assignments, grouped by due date.

![Deadlines page: overdue, next 3 days, later and done](assets/deadlines.png)

Click an assignment to open it on the LMS.

**Group work:** if a teammate submitted for the group, the LMS may still say you did not. Click **… → Mark as submitted** and the app stops reminding you. This only changes the app. It does not submit anything to the LMS.

## Settings

![Settings page: account, general, notifications, MCP and data](assets/settings.png)

| Setting | What it does |
|---|---|
| **Sign in again** | Use this when your session expired |
| **Sign out** | Stops the checks |
| **Daily check** | The time of the daily check. The default is 07:00 |
| **Run at startup** | Starts the app with your computer |
| **Language** | Vietnamese or English |
| **Appearance** | Light, dark, or the same as your computer |
| **Desktop** | Turns notifications on or off |
| **MCP** | Lets Claude and Codex ask about your schedule |
| **Log** | Shows what the app did. Useful when you report a bug |
| **Delete all data** | Deletes your session, schedule and settings from this computer. You cannot undo it |

This is dark mode:

![Overview page in dark mode](assets/overview-dark.png)

## Menu bar icon

You can close the browser tab. The app keeps running in the menu bar (Mac) or the system tray (Windows). A red dot on the icon means you have unread updates.

Click the icon to:

- **Open** the app
- **Check now**
- **Enable MCP**, or turn it off
- **Quit**. The app stops checking until you run `hcmut start` again

If your computer was asleep or off at check time, the app checks when it is running again.

## Ask Claude or Codex

This is optional.

1. In **Settings**, turn on **MCP**.
2. Click **Add to Claude** or **Add to Codex**.
3. Quit that app completely and open it again.
4. Ask something like "What exams do I have this week?"

**Before you turn it on:** your schedule and course information is sent to Anthropic (Claude) or OpenAI (Codex) when you ask, if you use their cloud models. Your password and sign-in session are never sent.

To stop, turn **MCP** off and click **Remove from Claude** or **Remove from Codex**.

## When something goes wrong

| You see | What to do |
|---|---|
| **Session expired** | Click **Sign in** and log in again |
| **Cannot reach myBK** or **Cannot reach LMS** | Check your internet. The school site may also be down. The app tries again by itself |
| **The app is not running** | Run `hcmut start` |
| **Open this page from the app** | Run `hcmut start` |
| No notifications on a Mac | Open System Settings → Notifications and allow **Script Editor** |

Still stuck? Open **Settings → Log**, then tell me in [Issues](https://github.com/hieunghuu/hcmut-whisperer/issues). Please don't post your student ID or schedule.
