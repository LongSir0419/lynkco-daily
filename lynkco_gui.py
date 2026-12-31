#!/usr/bin/env python3
"""
领克每日任务桌面配置面板。

用于本地填写配置、运行测试、管理 Windows/macOS 定时任务和开机自启动。

作者：LongSir0419
"""

from __future__ import annotations

import contextlib
import importlib
import io
import locale
import os
import platform
import plistlib
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
import traceback
import time
import webbrowser
from pathlib import Path
from tkinter import messagebox
from typing import Any

from lynkco_paths import APP_ROOT, IS_FROZEN, SCRIPT_ROOT, resource_path


if len(sys.argv) >= 3 and sys.argv[1] == "--cli":
    mode = sys.argv[2]
    sys.argv = [sys.argv[0], *sys.argv[3:]]
    if mode == "auto":
        from lynkco_auto import main as auto_main

        raise SystemExit(auto_main())
    if mode == "daily":
        from lynkco_daily import main as daily_main

        raise SystemExit(daily_main())
    raise SystemExit(f"unknown cli mode: {mode}")

try:
    import customtkinter as ctk
except ModuleNotFoundError as exc:  # pragma: no cover - 给直接双击运行的用户看
    raise SystemExit("缺少图形界面依赖，请先执行：pip install -r requirements.txt") from exc

ROOT = APP_ROOT
ENV_FILE = ROOT / ".env"
ENV_EXAMPLE = resource_path(".env.example")
WINDOWS_DAILY_TASK = "LynkcoDaily"
WINDOWS_STARTUP_TASK = "LynkcoDailyStartup"
MACOS_DAILY_LABEL = "com.longsir.lynkco-daily"
MACOS_STARTUP_LABEL = "com.longsir.lynkco-daily.startup"

# 配色
BG = "#F3F6FA"
SIDEBAR_BG = "#0F172A"
SIDEBAR_HOVER = "#1E293B"
SIDEBAR_ACTIVE = "#1E3A5F"
SIDEBAR_TEXT = "#CBD5E1"
SIDEBAR_MUTED = "#64748B"
SURFACE = "#FFFFFF"
SURFACE_ALT = "#F8FAFC"
MUTED = "#6B7A8C"
TEXT = "#111827"
ACCENT = "#0F766E"
ACCENT_HOVER = "#115E59"
ACCENT_SOFT = "#E6F4F1"
BORDER = "#E2E8F0"
INPUT = "#F8FAFC"
DANGER = "#DC2626"
WARNING_BG = "#FEF7E6"
WARNING_BORDER = "#FDE68A"
WARNING_TEXT = "#92400E"
LOG_BG = "#0B1220"
LOG_TEXT = "#D7E3F4"
LOG_MUTED = "#94A3B8"


def is_windows() -> bool:
    return platform.system().lower() == "windows"


def is_macos() -> bool:
    return platform.system().lower() == "darwin"


def app_font(size: int, weight: str = "normal") -> ctk.CTkFont:
    family = "Microsoft YaHei UI" if is_windows() else ("PingFang SC" if is_macos() else "Noto Sans CJK SC")
    return ctk.CTkFont(family=family, size=size, weight=weight)


def mono_font(size: int = 13) -> ctk.CTkFont:
    family = "Cascadia Mono" if is_windows() else "Menlo"
    return ctk.CTkFont(family=family, size=size)


NAV_ITEMS = [
    ("overview", "概览", "运行状态与快捷操作"),
    ("account", "账号配置", "账号、设备与接口参数"),
    ("notify", "通知配置", "推送渠道与通知开关"),
    ("automation", "定时部署", "Windows 计划任务与开机启动"),
    ("logs", "运行日志", "实时输出与排查信息"),
]

# 字段元组：环境变量名、界面标题、是否密文显示、提示文案。
BASIC_FIELDS = [
    ("LYNKCO_REFRESH_TOKEN", "Refresh Token", True, "长期登录凭证。泄露后请及时修改密码并重新获取。"),
    ("LYNKCO_DEVICE_ID", "Device ID", True, "保持与当前 App 登录设备一致，减少被挤下线概率。"),
    ("LYNKCO_DEVICE_TYPE", "设备类型", False, "iPhone 填 IOS，安卓填 ANDROID。"),
    ("LYNKCO_APP_VERSION", "App 版本", False, "可选，当前 App 版本例如 4.3.3。"),
    ("LYNKCO_ACCOUNT_NAME", "推送昵称", False, "可选。填写后推送优先显示这个名称，留空则使用接口返回名称。"),
]

NOTIFY_SWITCHES = [
    ("LYNKCO_NOTIFY", "开启通知", "关闭后不会主动发送通知，测试通知按钮除外。"),
    ("LYNKCO_NOTIFY_ON_SUCCESS", "成功也通知", "关闭后只在任务失败时通知。"),
    ("LYNKCO_HITOKOTO", "显示一言", "开启后推送末尾会附加一条免费一言。"),
]

NOTIFY_GENERAL_FIELDS = [
    ("LYNKCO_NOTIFY_TITLE", "通知标题", False, "推送标题前缀，例如：领克每日任务。"),
]

NOTIFY_CHANNELS = [
    (
        "PushPlus",
        "LYNKCO_PUSHPLUS_TOKEN",
        "Token",
        True,
        "登录 PushPlus 后，在一对一推送页面复制 token。只填 token，不要填完整 URL。",
        "https://www.pushplus.plus/",
    ),
    (
        "Server 酱",
        "LYNKCO_SERVERCHAN_SENDKEY",
        "SendKey",
        True,
        "登录 Server 酱 Turbo 后复制 SendKey。脚本会自动拼接 sctapi.ftqq.com 地址。",
        "https://sct.ftqq.com/",
    ),
    (
        "Bark",
        "LYNKCO_BARK_URL",
        "完整 URL",
        True,
        "iPhone 安装 Bark 后填完整推送前缀，例如：https://api.day.app/你的Key。",
        "https://bark.day.app/",
    ),
    (
        "通用 Webhook",
        "LYNKCO_NOTIFY_WEBHOOK",
        "Webhook URL",
        True,
        "自建服务填写接收地址。脚本会 POST JSON：title、content、status。",
        "",
    ),
]

EMAIL_FIELDS = [
    ("LYNKCO_EMAIL_HOST", "SMTP 服务器", False, "126 邮箱默认 smtp.126.com。"),
    ("LYNKCO_EMAIL_PORT", "SMTP 端口", False, "SSL 默认 465；STARTTLS 常用 587。"),
    ("LYNKCO_EMAIL_SSL", "SSL 加密", False, "填 1 使用 SSL（465）；填 0 使用 STARTTLS。"),
    ("LYNKCO_EMAIL_USERNAME", "邮箱账号", False, "完整邮箱地址，例如 xxx@126.com。"),
    ("LYNKCO_EMAIL_PASSWORD", "SMTP 授权码", True, "126 邮箱开启 POP3/SMTP 后生成的授权码，不是登录密码。"),
    ("LYNKCO_EMAIL_FROM", "发件人地址", False, "可选，留空使用邮箱账号。"),
    ("LYNKCO_EMAIL_TO", "收件人邮箱", False, "多个收件人用英文逗号分隔；留空则发给自己。"),
]

ADVANCED_FIELDS = [
    ("LYNKCO_HITOKOTO_URL", "一言接口", False, "默认使用 https://v1.hitokoto.cn/?encode=json&charset=utf-8。"),
    ("LYNKCO_HITOKOTO_TIMEOUT", "一言超时", False, "单位秒，默认 2。接口超时会自动忽略，不影响签到。"),
    ("LYNKCO_SHARE_DELAY_SECONDS", "分享延迟", False, "签到完成后等待再分享的基准秒数，默认 60。"),
    ("LYNKCO_SHARE_DELAY_RANDOM_SECONDS", "分享随机延迟", False, "额外随机等待秒数，0 表示关闭；填 60 则实际等待 60~120 秒。"),
    ("LYNKCO_HTTP_TIMEOUT", "接口超时", False, "单位秒，默认 15。网络慢可以适当调大。"),
    ("LYNKCO_HTTP_RETRIES", "失败重试", False, "默认 3。遇到临时网络断开会自动重试。"),
    ("LYNKCO_AUTO_TIMEOUT", "任务超时", False, "单位秒，默认 180；开启随机分享延迟时建议设为 360。"),
    ("PYTHON_EXE", "Python 路径", False, "可选。建议填写 conda 环境的完整 python.exe 路径；打包版通常不需要填。"),
]

MANAGED_KEYS = (
    {key for key, *_ in BASIC_FIELDS}
    | {key for key, *_ in NOTIFY_SWITCHES}
    | {key for key, *_ in NOTIFY_GENERAL_FIELDS}
    | {key for _, key, *_ in NOTIFY_CHANNELS}
    | {key for key, *_ in EMAIL_FIELDS}
    | {key for key, *_ in ADVANCED_FIELDS}
    | {
        "LYNKCO_LATEST_ARTICLE",
        "LYNKCO_LATEST_ARTICLE_LIMIT",
        "LYNKCO_SCHEDULE_TIME",
        "LYNKCO_RANDOM_DELAY_MINUTES",
    }
)

SECRET_KEYS = {
    "LYNKCO_REFRESH_TOKEN",
    "LYNKCO_DEVICE_ID",
    "LYNKCO_PUSHPLUS_TOKEN",
    "LYNKCO_SERVERCHAN_SENDKEY",
    "LYNKCO_BARK_URL",
    "LYNKCO_NOTIFY_WEBHOOK",
    "LYNKCO_EMAIL_PASSWORD",
}


def clean_env_value(value: str) -> str:
    value = value.strip()
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    return value


def read_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = clean_env_value(value)
    return values


def redact(text: str) -> str:
    patterns = [
        (re.compile(r"bearer[a-zA-Z0-9-]+", re.IGNORECASE), "bearer***"),
        (re.compile(r'("(?:token|refreshToken|deviceId)"\s*:\s*")[^"]+(")', re.IGNORECASE), r"\1***\2"),
        (
            re.compile(
                r"(LYNKCO_(?:TOKEN|REFRESH_TOKEN|DEVICE_ID|CA_SECRET|PUSHPLUS_TOKEN|SERVERCHAN_SENDKEY|BARK_URL|NOTIFY_WEBHOOK)=)[^\s]+",
                re.IGNORECASE,
            ),
            r"\1***",
        ),
    ]
    for pattern, replacement in patterns:
        text = pattern.sub(replacement, text)
    return text


class StreamingBuffer(io.StringIO):
    def __init__(self, callback=None) -> None:
        super().__init__()
        self.callback = callback

    def write(self, text: str) -> int:
        size = super().write(text)
        if text and self.callback is not None:
            self.callback(text)
        return size


class LynkcoGui:
    def __init__(self, root: ctk.CTk) -> None:
        self.root = root
        self.root.title("Lynkco Daily · 领克每日任务")
        self.root.geometry("1120x760")
        self.root.minsize(920, 620)
        self.root.configure(fg_color=BG)

        self.values = {**read_env_file(ENV_EXAMPLE), **read_env_file(ENV_FILE)}
        self.entries: dict[str, Any] = {}
        self.bool_vars: dict[str, tk.BooleanVar] = {}
        self.secret_visible = tk.BooleanVar(value=False)
        self.daily_enabled = tk.BooleanVar(value=False)
        self.startup_enabled = tk.BooleanVar(value=False)
        self.random_minutes_enabled = tk.BooleanVar(value=self.random_minutes_on())
        self.minute_menu: ctk.CTkOptionMenu | None = None
        hour, minute = self.time_parts(self.values.get("LYNKCO_SCHEDULE_TIME", "10:00"))
        self.hour_var = tk.StringVar(value=hour)
        self.minute_var = tk.StringVar(value=minute)
        self.output_var = tk.StringVar(value="就绪")
        self.pill_var = tk.StringVar(value="就绪")
        self.page_title_var = tk.StringVar(value="")
        self.page_subtitle_var = tk.StringVar(value="")
        self.account_var = tk.StringVar(value="你好，车友")
        self.stat_continue_var = tk.StringVar(value="—")
        self.stat_card_var = tk.StringVar(value="—")
        self.stat_points_var = tk.StringVar(value="—")
        self.stat_energy_var = tk.StringVar(value="—")
        self.schedule_summary_var = tk.StringVar(value="正在读取定时任务状态...")
        self.current_output = ""
        self.pages: dict[str, ctk.CTkFrame] = {}
        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self.secret_button: ctk.CTkButton | None = None
        self.output: ctk.CTkTextbox | None = None
        self.status_pill: ctk.CTkLabel | None = None
        self.running = False
        self.buttons: list[ctk.CTkButton] = []

        self.build()
        self.show_page("overview")
        self.refresh_switches()
        self.load_latest_summary()

    # ------------------------------------------------------------------ 布局
    def build(self) -> None:
        shell = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        shell.pack(fill="both", expand=True)
        shell.grid_columnconfigure(1, weight=1)
        shell.grid_rowconfigure(0, weight=1)

        self.build_sidebar(shell)
        self.build_main(shell)

    def build_sidebar(self, parent: tk.Widget) -> None:
        sidebar = ctk.CTkFrame(parent, fg_color=SIDEBAR_BG, corner_radius=0, width=220)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(2, weight=1)

        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=18, pady=(22, 6))
        logo = ctk.CTkLabel(
            brand,
            text="L",
            width=40,
            height=40,
            fg_color=ACCENT,
            corner_radius=12,
            text_color="#FFFFFF",
            font=app_font(20, "bold"),
        )
        logo.pack(side="left")
        brand_text = ctk.CTkFrame(brand, fg_color="transparent")
        brand_text.pack(side="left", padx=(10, 0))
        ctk.CTkLabel(brand_text, text="Lynkco Daily", text_color="#F8FAFC", font=app_font(16, "bold")).pack(anchor="w")
        ctk.CTkLabel(brand_text, text="领克每日任务", text_color=SIDEBAR_MUTED, font=app_font(11)).pack(anchor="w")

        nav = ctk.CTkFrame(sidebar, fg_color="transparent")
        nav.grid(row=1, column=0, sticky="ew", padx=12, pady=(22, 0))
        for key, label, _ in NAV_ITEMS:
            button = ctk.CTkButton(
                nav,
                text=f"   {label}",
                anchor="w",
                height=42,
                corner_radius=10,
                border_spacing=8,
                fg_color="transparent",
                hover_color=SIDEBAR_HOVER,
                text_color=SIDEBAR_TEXT,
                font=app_font(13),
                command=lambda page_key=key: self.show_page(page_key),
            )
            button.pack(fill="x", pady=3)
            self.nav_buttons[key] = button

        footer = ctk.CTkFrame(sidebar, fg_color="#111C33", corner_radius=12)
        footer.grid(row=3, column=0, sticky="ew", padx=14, pady=16)
        ctk.CTkLabel(footer, text="LongSir0419", text_color="#E2E8F0", font=app_font(12, "bold")).pack(anchor="w", padx=14, pady=(12, 0))
        ctk.CTkLabel(footer, text="MIT License · 仅供学习交流", text_color=SIDEBAR_MUTED, font=app_font(10)).pack(anchor="w", padx=14, pady=(2, 12))

    def build_main(self, parent: tk.Widget) -> None:
        main = ctk.CTkFrame(parent, fg_color=BG, corner_radius=0)
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        topbar = ctk.CTkFrame(main, fg_color=BG, corner_radius=0)
        topbar.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))
        topbar.grid_columnconfigure(0, weight=1)

        title_box = ctk.CTkFrame(topbar, fg_color="transparent")
        title_box.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(title_box, textvariable=self.page_title_var, text_color=TEXT, font=app_font(22, "bold")).pack(anchor="w")
        ctk.CTkLabel(title_box, textvariable=self.page_subtitle_var, text_color=MUTED, font=app_font(12)).pack(anchor="w", pady=(2, 0))

        actions = ctk.CTkFrame(topbar, fg_color="transparent")
        actions.grid(row=0, column=1, sticky="e")
        self.status_pill = ctk.CTkLabel(
            actions,
            textvariable=self.pill_var,
            fg_color=ACCENT_SOFT,
            text_color=ACCENT,
            corner_radius=14,
            height=30,
            font=app_font(12, "bold"),
            padx=12,
        )
        self.status_pill.pack(side="left", padx=(0, 10))
        self.secondary_button(actions, "保存配置", self.save_config).pack(side="left", padx=(0, 8))
        self.secondary_button(actions, "查看状态", lambda: self.run_python(["lynkco_auto.py", "--status-only"])).pack(side="left", padx=(0, 8))
        self.primary_button(actions, "立即运行", lambda: self.run_python(["lynkco_auto.py"])).pack(side="left")

        self.page_container = ctk.CTkFrame(main, fg_color=BG, corner_radius=0)
        self.page_container.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        self.page_container.grid_columnconfigure(0, weight=1)
        self.page_container.grid_rowconfigure(0, weight=1)

        for key, _, _ in NAV_ITEMS:
            page = ctk.CTkFrame(self.page_container, fg_color=BG, corner_radius=0)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = page

        self.add_overview_page(self.pages["overview"])
        self.add_basic_page(self.pages["account"])
        self.add_notify_page(self.pages["notify"])
        self.add_automation_page(self.pages["automation"])
        self.add_output(self.pages["logs"])

    def show_page(self, name: str) -> None:
        meta = next((item for item in NAV_ITEMS if item[0] == name), NAV_ITEMS[0])
        self.page_title_var.set(meta[1])
        self.page_subtitle_var.set(meta[2])
        for key, page in self.pages.items():
            if key == name:
                page.grid()
                button = self.nav_buttons.get(key)
                if button is not None:
                    button.configure(fg_color=SIDEBAR_ACTIVE, text_color="#FFFFFF", font=app_font(13, "bold"))
            else:
                page.grid_remove()
                button = self.nav_buttons.get(key)
                if button is not None:
                    button.configure(fg_color="transparent", text_color=SIDEBAR_TEXT, font=app_font(13))

    # ------------------------------------------------------------------ 通用组件
    def primary_button(self, parent: tk.Widget, text: str, command) -> ctk.CTkButton:
        button = ctk.CTkButton(
            parent,
            text=text,
            command=command,
            height=36,
            corner_radius=10,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color="#FFFFFF",
            font=app_font(13, "bold"),
        )
        self.buttons.append(button)
        return button

    def secondary_button(self, parent: tk.Widget, text: str, command) -> ctk.CTkButton:
        button = ctk.CTkButton(
            parent,
            text=text,
            command=command,
            height=36,
            corner_radius=10,
            fg_color=SURFACE,
            hover_color="#EEF3F7",
            text_color=TEXT,
            border_width=1,
            border_color=BORDER,
            font=app_font(13),
        )
        self.buttons.append(button)
        return button

    def ghost_button(self, parent: tk.Widget, text: str, command) -> ctk.CTkButton:
        button = ctk.CTkButton(
            parent,
            text=text,
            command=command,
            height=32,
            corner_radius=9,
            fg_color=ACCENT_SOFT,
            hover_color="#D3ECE7",
            text_color=ACCENT,
            font=app_font(12, "bold"),
        )
        self.buttons.append(button)
        return button

    def scroll_page(self, parent: tk.Widget) -> ctk.CTkScrollableFrame:
        page = ctk.CTkScrollableFrame(parent, fg_color="transparent", corner_radius=0)
        page.pack(fill="both", expand=True, padx=8, pady=4)
        return page

    def card_widget(self, parent: tk.Widget, title: str, subtitle: str = "") -> ctk.CTkFrame:
        outer = ctk.CTkFrame(parent, fg_color=SURFACE, corner_radius=14, border_width=1, border_color=BORDER)
        head = ctk.CTkFrame(outer, fg_color="transparent")
        head.pack(fill="x", padx=18, pady=(16, 6))
        ctk.CTkLabel(head, text=title, text_color=TEXT, font=app_font(15, "bold")).pack(anchor="w")
        if subtitle:
            ctk.CTkLabel(head, text=subtitle, text_color=MUTED, font=app_font(12), justify="left", wraplength=760).pack(anchor="w", pady=(2, 0))
        return outer

    def card(self, parent: tk.Widget, title: str, subtitle: str = "") -> ctk.CTkFrame:
        outer = self.card_widget(parent, title, subtitle)
        outer.pack(fill="x", pady=(0, 14))
        return outer

    # ------------------------------------------------------------------ 概览页
    def add_overview_page(self, parent: tk.Widget) -> None:
        page = self.scroll_page(parent)

        hero = ctk.CTkFrame(page, fg_color=ACCENT, corner_radius=16, height=130)
        hero.pack(fill="x", pady=(0, 14))
        hero.pack_propagate(False)
        hero_left = ctk.CTkFrame(hero, fg_color="transparent")
        hero_left.pack(side="left", fill="both", expand=True, padx=24, pady=22)
        ctk.CTkLabel(hero_left, textvariable=self.account_var, text_color="#FFFFFF", font=app_font(22, "bold")).pack(anchor="w")
        ctk.CTkLabel(
            hero_left,
            text="查看今日签到、分享和积分状态，或直接开始一次任务。",
            text_color="#D1FAE5",
            font=app_font(12),
        ).pack(anchor="w", pady=(6, 0))
        hero_right = ctk.CTkFrame(hero, fg_color="transparent")
        hero_right.pack(side="right", padx=24, pady=22)
        ctk.CTkLabel(hero_right, text="LYNKCO DAILY", text_color="#A7F3D0", font=app_font(11, "bold")).pack(anchor="e")
        ctk.CTkLabel(hero_right, text="自动签到 · 自动分享", text_color="#FFFFFF", font=app_font(13, "bold")).pack(anchor="e", pady=(4, 0))

        stats = ctk.CTkFrame(page, fg_color="transparent")
        stats.pack(fill="x", pady=(0, 14))
        stats.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="stat")
        cards = [
            ("连续签到", self.stat_continue_var, "天"),
            ("补签卡", self.stat_card_var, "张"),
            ("当前积分", self.stat_points_var, ""),
            ("当前能量体", self.stat_energy_var, ""),
        ]
        for index, (label, variable, unit) in enumerate(cards):
            item = ctk.CTkFrame(stats, fg_color=SURFACE, corner_radius=14, border_width=1, border_color=BORDER)
            item.grid(row=0, column=index, sticky="ew", padx=(0 if index == 0 else 10, 0))
            ctk.CTkLabel(item, text=label, text_color=MUTED, font=app_font(12)).pack(anchor="w", padx=16, pady=(14, 2))
            value_row = ctk.CTkFrame(item, fg_color="transparent")
            value_row.pack(anchor="w", padx=16, pady=(0, 14))
            ctk.CTkLabel(value_row, textvariable=variable, text_color=TEXT, font=app_font(24, "bold")).pack(side="left")
            if unit:
                ctk.CTkLabel(value_row, text=f" {unit}", text_color=MUTED, font=app_font(12)).pack(side="left", pady=(10, 0))

        bottom = ctk.CTkFrame(page, fg_color="transparent")
        bottom.pack(fill="x")
        bottom.grid_columnconfigure((0, 1), weight=1, uniform="bottom")

        quick = self.card_widget(bottom, "快速操作", "立即执行一次或查看当前账号状态。")
        quick.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        quick_grid = ctk.CTkFrame(quick, fg_color="transparent")
        quick_grid.pack(fill="x", padx=18, pady=(6, 18))
        quick_grid.grid_columnconfigure((0, 1), weight=1)
        self.primary_button(quick_grid, "立即运行", lambda: self.run_python(["lynkco_auto.py"])).grid(row=0, column=0, sticky="ew", padx=(0, 6), pady=(0, 10))
        self.secondary_button(quick_grid, "查看状态", lambda: self.run_python(["lynkco_auto.py", "--status-only"])).grid(row=0, column=1, sticky="ew", padx=(6, 0), pady=(0, 10))
        self.secondary_button(quick_grid, "测试通知", self.test_notification).grid(row=1, column=0, sticky="ew", padx=(0, 6))
        self.secondary_button(quick_grid, "打开项目目录", self.open_folder).grid(row=1, column=1, sticky="ew", padx=(6, 0))

        schedule = self.card_widget(bottom, "定时部署", "Windows 计划任务状态。")
        schedule.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        ctk.CTkLabel(
            schedule,
            textvariable=self.schedule_summary_var,
            text_color=TEXT,
            justify="left",
            anchor="w",
            wraplength=360,
            font=app_font(13),
        ).pack(fill="x", padx=18, pady=(6, 12))
        self.ghost_button(schedule, "管理定时任务", lambda: self.show_page("automation")).pack(anchor="w", padx=18, pady=(0, 18))

    # ------------------------------------------------------------------ 账号配置页
    def add_basic_page(self, parent: tk.Widget) -> None:
        page = self.scroll_page(parent)
        header = ctk.CTkFrame(page, fg_color="transparent")
        header.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(header, text="账号与设备", text_color=TEXT, font=app_font(15, "bold")).pack(side="left")
        self.primary_button(header, "保存配置", self.save_config).pack(side="right", padx=(8, 0))
        self.secret_button = self.secondary_button(header, "显示密钥", self.toggle_secret)
        self.secret_button.pack(side="right")
        self.add_field_card(page, "账号与设备", BASIC_FIELDS)
        self.add_field_card(page, "高级配置", ADVANCED_FIELDS)
        self.add_safety_card(page)

    def add_notify_page(self, parent: tk.Widget) -> None:
        page = self.scroll_page(parent)
        self.add_notify_switch_card(page)
        self.add_field_card(page, "通知标题", NOTIFY_GENERAL_FIELDS)
        for title, key, label, secret, hint, url in NOTIFY_CHANNELS:
            self.add_channel_card(page, title, key, label, secret, hint, url)
        self.add_email_card(page)

    def add_automation_page(self, parent: tk.Widget) -> None:
        page = self.scroll_page(parent)
        self.add_switch_card(page)
        self.add_action_card(page)
        self.add_copyright_card(page)

    def add_entry_row(
        self,
        parent: tk.Widget,
        key: str,
        label: str,
        secret: bool,
        hint: str,
        values: list[str] | None = None,
    ) -> None:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 14))
        row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(row, text=label, text_color=TEXT, width=130, anchor="w", font=app_font(13, "bold")).grid(row=0, column=0, sticky="nw", pady=(8, 0))
        if values is not None:
            entry = ctk.CTkComboBox(
                row,
                values=values,
                height=38,
                corner_radius=10,
                border_width=1,
                border_color=BORDER,
                fg_color=INPUT,
                button_color="#E2E8F0",
                button_hover_color="#CBD5E1",
                dropdown_fg_color=SURFACE,
                text_color=TEXT,
                font=app_font(13),
                command=lambda _value: self.mark_dirty(),
            )
            entry.set(self.values.get(key, values[0]))
        else:
            entry = ctk.CTkEntry(
                row,
                height=38,
                corner_radius=10,
                border_width=1,
                border_color=BORDER,
                fg_color=INPUT,
                text_color=TEXT,
                font=app_font(13),
                show="*" if secret and not self.secret_visible.get() else "",
            )
            entry.insert(0, self.values.get(key, ""))
        entry.grid(row=0, column=1, sticky="ew")
        try:
            entry.bind("<KeyRelease>", self.mark_dirty, add="+")
        except (AttributeError, tk.TclError):
            pass

        hint_label = ctk.CTkLabel(row, text=hint, text_color=MUTED, anchor="w", justify="left", wraplength=640, font=app_font(11))
        hint_label.grid(row=1, column=1, sticky="ew", pady=(5, 0))
        self.entries[key] = entry

    def add_field_card(self, parent: tk.Widget, title: str, fields: list[tuple[str, str, bool, str]]) -> None:
        frame = self.card(parent, title)
        for key, label, secret, hint in fields:
            choices = ["IOS", "ANDROID"] if key == "LYNKCO_DEVICE_TYPE" else None
            self.add_entry_row(frame, key, label, secret, hint, choices)

    def add_safety_card(self, parent: tk.Widget) -> None:
        frame = ctk.CTkFrame(parent, fg_color=WARNING_BG, corner_radius=14, border_width=1, border_color=WARNING_BORDER)
        frame.pack(fill="x", pady=(0, 14))
        ctk.CTkLabel(frame, text="安全提醒", text_color=WARNING_TEXT, font=app_font(14, "bold")).pack(anchor="w", padx=18, pady=(14, 4))
        text = (
            "refreshToken 和 Device ID 都属于敏感信息。不要截图发群，不要提交到 GitHub；"
            "如果 refreshToken 泄露，请及时修改密码并重新获取。"
        )
        ctk.CTkLabel(
            frame,
            text=text,
            text_color=WARNING_TEXT,
            justify="left",
            anchor="w",
            wraplength=760,
            font=app_font(12),
        ).pack(fill="x", padx=18, pady=(0, 14))

    def add_notify_switch_card(self, parent: tk.Widget) -> None:
        frame = self.card(parent, "通知开关", "先打开“开启通知”，再在下面任选一个渠道填写。填完后点“测试通知”，不用等到第二天。")
        for key, label, hint in NOTIFY_SWITCHES:
            value = self.values.get(key, "0").strip().lower() in {"1", "true", "yes", "on"}
            var = tk.BooleanVar(value=value)
            self.bool_vars[key] = var
            item = ctk.CTkFrame(frame, fg_color=SURFACE_ALT, corner_radius=10, border_width=1, border_color="#EDF2F7")
            item.pack(fill="x", padx=18, pady=(0, 10))
            item.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(item, text=label, text_color=TEXT, anchor="w", font=app_font(13, "bold")).grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 0))
            ctk.CTkLabel(item, text=hint, text_color=MUTED, anchor="w", justify="left", wraplength=600, font=app_font(11)).grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 10))
            self.toggle_control(item, var).grid(row=0, column=1, rowspan=2, sticky="e", padx=14, pady=10)

    def add_channel_card(self, parent: tk.Widget, title: str, key: str, label: str, secret: bool, hint: str, url: str) -> None:
        frame = self.card(parent, title)
        self.add_entry_row(frame, key, label, secret, hint)
        footer = ctk.CTkFrame(frame, fg_color="transparent")
        footer.pack(fill="x", padx=18, pady=(0, 14))
        if url:
            self.ghost_button(footer, f"打开 {title}", lambda target=url: self.open_url(target)).pack(side="left")
        ctk.CTkLabel(footer, text="配置后可在“概览”页点击“测试通知”。", text_color=MUTED, font=app_font(11)).pack(side="left", padx=(10, 0))

    def add_email_card(self, parent: tk.Widget) -> None:
        frame = self.card(parent, "邮件通知（SMTP）", "默认适配 126 邮箱：smtp.126.com:465 SSL，密码填 SMTP 授权码。")
        for key, label, secret, hint in EMAIL_FIELDS:
            self.add_entry_row(frame, key, label, secret, hint)

    def add_switch_card(self, parent: tk.Widget) -> None:
        frame = self.card(parent, "自动化开关", "修改执行时间或随机分钟开关后，重新开启“每日定时执行”即可生效。")
        time_row = ctk.CTkFrame(frame, fg_color=SURFACE_ALT, corner_radius=10, border_width=1, border_color="#EDF2F7")
        time_row.pack(fill="x", padx=18, pady=(0, 12))
        ctk.CTkLabel(time_row, text="每日执行时间", text_color=TEXT, font=app_font(13, "bold")).pack(anchor="w", padx=14, pady=(12, 6))

        picker = ctk.CTkFrame(time_row, fg_color="transparent")
        picker.pack(anchor="w", padx=14, pady=(0, 12))
        hours = [f"{value:02d}" for value in range(24)]
        minutes = [f"{value:02d}" for value in range(60)]
        ctk.CTkOptionMenu(
            picker,
            values=hours,
            variable=self.hour_var,
            width=88,
            height=36,
            corner_radius=10,
            fg_color=ACCENT,
            button_color=ACCENT_HOVER,
            button_hover_color="#0B4F4A",
            text_color="#FFFFFF",
            dropdown_fg_color=SURFACE,
            dropdown_hover_color="#EEF3F7",
            dropdown_text_color=TEXT,
            font=app_font(13, "bold"),
            command=lambda _value: self.mark_dirty(),
        ).pack(side="left")
        ctk.CTkLabel(picker, text=":", text_color=TEXT, font=app_font(18, "bold")).pack(side="left", padx=8)
        self.minute_menu = ctk.CTkOptionMenu(
            picker,
            values=minutes,
            variable=self.minute_var,
            width=88,
            height=36,
            corner_radius=10,
            fg_color=ACCENT,
            button_color=ACCENT_HOVER,
            button_hover_color="#0B4F4A",
            text_color="#FFFFFF",
            dropdown_fg_color=SURFACE,
            dropdown_hover_color="#EEF3F7",
            dropdown_text_color=TEXT,
            font=app_font(13, "bold"),
            command=lambda _value: self.mark_dirty(),
        )
        self.minute_menu.pack(side="left")
        if self.random_minutes_enabled.get():
            self.minute_menu.configure(state="disabled")

        self.add_schedule_switch(frame, "每日定时执行", "Windows 使用计划任务；macOS 使用 launchd。", self.daily_enabled, self.toggle_daily)
        self.add_schedule_switch(frame, "随机分钟执行", "开启后按整点触发，实际执行时间在 0–N 分钟内随机（含秒级随机，N 可在下方设置）；关闭后按上面指定时间执行。", self.random_minutes_enabled, self.toggle_random_minutes)
        self.add_entry_row(frame, "LYNKCO_RANDOM_DELAY_MINUTES", "随机上限(分)", False, "0 关闭；填 10 表示触发后在 0–10 分钟内随机（含秒级随机），默认 60。")
        self.add_schedule_switch(frame, "开机登录后执行一次", "登录系统后自动跑一次，用于补偿电脑关机错过的每日任务。", self.startup_enabled, self.toggle_startup)

    def add_schedule_switch(self, parent: tk.Widget, label: str, hint: str, variable: tk.BooleanVar, command) -> None:
        row = ctk.CTkFrame(parent, fg_color=SURFACE_ALT, corner_radius=10, border_width=1, border_color="#EDF2F7")
        row.pack(fill="x", padx=18, pady=(0, 10))
        row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(row, text=label, text_color=TEXT, anchor="w", font=app_font(13, "bold")).grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 0))
        ctk.CTkLabel(row, text=hint, text_color=MUTED, anchor="w", wraplength=620, font=app_font(11)).grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 10))
        self.toggle_control(row, variable, command).grid(row=0, column=1, rowspan=2, sticky="e", padx=14, pady=10)

    def toggle_control(self, parent: tk.Widget, variable: tk.BooleanVar, command=None) -> ctk.CTkFrame:
        holder = ctk.CTkFrame(parent, fg_color="transparent")
        state_label = ctk.CTkLabel(holder, text="", text_color=MUTED, font=app_font(11, "bold"), width=48)

        def sync_state(*_args) -> None:
            enabled = bool(variable.get())
            state_label.configure(text="已开启" if enabled else "已关闭", text_color=ACCENT if enabled else MUTED)

        def handle() -> None:
            sync_state()
            self.mark_dirty()
            if command is not None:
                command()

        switch = ctk.CTkSwitch(
            holder,
            text="",
            variable=variable,
            command=handle,
            width=52,
            height=26,
            switch_width=44,
            switch_height=22,
            corner_radius=11,
            border_width=0,
            fg_color="#CBD5E1",
            progress_color=ACCENT,
            button_color="#FFFFFF",
            button_hover_color="#F1F5F9",
        )
        switch.pack(side="right")
        state_label.pack(side="right", padx=(0, 8))
        try:
            variable.trace_add("write", lambda *_args: sync_state())
        except tk.TclError:
            pass
        sync_state()
        return holder

    def add_action_card(self, parent: tk.Widget) -> None:
        frame = self.card(parent, "操作")
        grid = ctk.CTkFrame(frame, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=(0, 16))
        grid.grid_columnconfigure((0, 1), weight=1)
        self.primary_button(grid, "运行一次", lambda: self.run_python(["lynkco_auto.py"])).grid(row=0, column=0, sticky="ew", padx=(0, 6), pady=(0, 10))
        self.secondary_button(grid, "查看状态", lambda: self.run_python(["lynkco_auto.py", "--status-only"])).grid(row=0, column=1, sticky="ew", padx=(6, 0), pady=(0, 10))
        self.secondary_button(grid, "测试通知", self.test_notification).grid(row=1, column=0, sticky="ew", padx=(0, 6))
        self.secondary_button(grid, "打开项目目录", self.open_folder).grid(row=1, column=1, sticky="ew", padx=(6, 0))

    def add_copyright_card(self, parent: tk.Widget) -> None:
        frame = self.card(parent, "关于")
        items = [
            "作者：LongSir0419",
            "License：MIT",
            "本脚本仅供学习交流使用，请勿用于商业用途。",
            "使用本脚本所造成的一切后果，与作者无关。",
            "请遵守相关法律法规，不得用于非法用途。",
            "非官方项目，仅供学习研究和个人自动化使用。",
        ]
        for item in items:
            ctk.CTkLabel(frame, text=item, text_color=MUTED, anchor="w", justify="left", wraplength=720, font=app_font(12)).pack(fill="x", padx=18, pady=2)
        ctk.CTkFrame(frame, fg_color="transparent", height=10).pack()

    def add_output(self, parent: tk.Widget) -> None:
        frame = ctk.CTkFrame(parent, fg_color=LOG_BG, corner_radius=14, border_width=1, border_color="#1E293B")
        frame.pack(fill="both", expand=True, padx=8, pady=4)
        top = ctk.CTkFrame(frame, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(14, 8))
        ctk.CTkLabel(top, text="实时输出", text_color="#F8FAFC", font=app_font(15, "bold")).pack(side="left")
        ctk.CTkLabel(top, textvariable=self.output_var, text_color=LOG_MUTED, font=app_font(12)).pack(side="left", padx=(12, 0))
        ctk.CTkButton(
            top,
            text="复制日志",
            command=self.copy_log,
            height=30,
            width=84,
            corner_radius=8,
            fg_color="#1E293B",
            hover_color="#334155",
            text_color="#CBD5E1",
            font=app_font(12),
        ).pack(side="right")
        ctk.CTkButton(
            top,
            text="清空",
            command=self.clear_log,
            height=30,
            width=64,
            corner_radius=8,
            fg_color="#1E293B",
            hover_color="#334155",
            text_color="#CBD5E1",
            font=app_font(12),
        ).pack(side="right", padx=(0, 8))
        self.output = ctk.CTkTextbox(
            frame,
            fg_color=LOG_BG,
            text_color=LOG_TEXT,
            corner_radius=10,
            border_width=0,
            wrap="word",
            font=mono_font(13),
        )
        self.output.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    # ------------------------------------------------------------------ 状态与数据
    @staticmethod
    def time_parts(value: str) -> tuple[str, str]:
        match = re.fullmatch(r"\s*([01]?\d|2[0-3]):([0-5]\d)\s*", value or "")
        if not match:
            return "10", "00"
        return f"{int(match.group(1)):02d}", f"{int(match.group(2)):02d}"

    def selected_time(self) -> str:
        hour, minute = self.time_parts(f"{self.hour_var.get()}:{self.minute_var.get()}")
        self.hour_var.set(hour)
        self.minute_var.set(minute)
        return f"{hour}:{minute}"

    def random_minutes_on(self) -> bool:
        try:
            return int((self.values.get("LYNKCO_RANDOM_DELAY_MINUTES") or "0").strip()) > 0
        except ValueError:
            return False

    def schedule_trigger_time(self) -> str:
        hour, _ = self.time_parts(self.selected_time())
        if self.random_minutes_enabled.get():
            return f"{hour}:00"
        return self.selected_time()

    def toggle_random_minutes(self) -> None:
        enabled = self.random_minutes_enabled.get()
        if self.minute_menu is not None:
            self.minute_menu.configure(state="disabled" if enabled else "normal")
        entry = self.entries.get("LYNKCO_RANDOM_DELAY_MINUTES")
        if enabled:
            current = entry.get().strip() if entry is not None else ""
            try:
                minutes = max(1, int(current))
            except (TypeError, ValueError):
                minutes = 60
            if entry is not None and str(minutes) != current:
                entry.delete(0, "end")
                entry.insert(0, str(minutes))
            self.values["LYNKCO_RANDOM_DELAY_MINUTES"] = str(minutes)
        else:
            if entry is not None:
                entry.delete(0, "end")
                entry.insert(0, "0")
            self.values["LYNKCO_RANDOM_DELAY_MINUTES"] = "0"
        self.save_config()
        if self.daily_enabled.get():
            self.toggle_daily()
        self.update_schedule_summary()

    def collect_values(self) -> dict[str, str]:
        values = dict(self.values)
        for key, entry in self.entries.items():
            values[key] = entry.get().strip()
        for key, var in self.bool_vars.items():
            values[key] = "1" if var.get() else "0"
        values.setdefault("LYNKCO_LATEST_ARTICLE", "1")
        values.setdefault("LYNKCO_LATEST_ARTICLE_LIMIT", "0")
        values["LYNKCO_SCHEDULE_TIME"] = self.selected_time()
        if self.random_minutes_enabled.get():
            try:
                values["LYNKCO_RANDOM_DELAY_MINUTES"] = str(max(1, int((values.get("LYNKCO_RANDOM_DELAY_MINUTES") or "60").strip())))
            except (TypeError, ValueError):
                values["LYNKCO_RANDOM_DELAY_MINUTES"] = "60"
        else:
            values["LYNKCO_RANDOM_DELAY_MINUTES"] = "0"
        values.setdefault("LYNKCO_HITOKOTO_URL", "https://v1.hitokoto.cn/?encode=json&charset=utf-8")
        values.setdefault("LYNKCO_HITOKOTO_TIMEOUT", "2")
        values.setdefault("LYNKCO_SHARE_DELAY_SECONDS", "60")
        values.setdefault("LYNKCO_EMAIL_HOST", "smtp.126.com")
        values.setdefault("LYNKCO_EMAIL_PORT", "465")
        values.setdefault("LYNKCO_EMAIL_SSL", "1")
        values.setdefault("LYNKCO_HTTP_TIMEOUT", "15")
        values.setdefault("LYNKCO_HTTP_RETRIES", "3")
        values.setdefault("LYNKCO_AUTO_TIMEOUT", "180")
        return values

    def save_config(self) -> None:
        values = self.collect_values()
        lines = [
            "# 领克每日任务配置。不要提交这个文件。",
            "",
            "# 基础配置",
        ]
        for key, *_ in BASIC_FIELDS:
            lines.append(f"{key}={values.get(key, '')}")
        lines.extend(
            [
                "",
                "# 默认任务",
                "LYNKCO_LATEST_ARTICLE=1",
                "LYNKCO_LATEST_ARTICLE_LIMIT=0",
                f"LYNKCO_SCHEDULE_TIME={values['LYNKCO_SCHEDULE_TIME']}",
                f"LYNKCO_RANDOM_DELAY_MINUTES={values['LYNKCO_RANDOM_DELAY_MINUTES']}",
                "",
                "# 通知开关",
            ]
        )
        for key, *_ in NOTIFY_SWITCHES:
            lines.append(f"{key}={values.get(key, '0')}")
        lines.extend(["", "# 通知标题"])
        for key, *_ in NOTIFY_GENERAL_FIELDS:
            lines.append(f"{key}={values.get(key, '')}")
        lines.extend(["", "# 通知渠道。任选一个即可。"])
        for _, key, *_ in NOTIFY_CHANNELS:
            lines.append(f"{key}={values.get(key, '')}")
        lines.extend(["", "# 邮件通知（126 邮箱默认 smtp.126.com:465）"])
        for key, *_ in EMAIL_FIELDS:
            lines.append(f"{key}={values.get(key, '')}")
        lines.extend(["", "# 高级配置"])
        for key, *_ in ADVANCED_FIELDS:
            lines.append(f"{key}={values.get(key, '')}")
        for key, value in sorted(values.items()):
            if key not in MANAGED_KEYS and value:
                lines.append(f"{key}={value}")
        ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.values = values
        self.output_var.set("配置已保存")
        self.set_pill("已保存", "ok")

    def toggle_secret(self) -> None:
        self.secret_visible.set(not self.secret_visible.get())
        for key, entry in self.entries.items():
            if key in SECRET_KEYS:
                entry.configure(show="" if self.secret_visible.get() else "*")
        if self.secret_button is not None:
            self.secret_button.configure(text="隐藏密钥" if self.secret_visible.get() else "显示密钥")

    def python_executable(self) -> str:
        if IS_FROZEN:
            return sys.executable
        return self.values.get("PYTHON_EXE") or sys.executable

    def set_pill(self, text: str, kind: str = "idle") -> None:
        self.pill_var.set(text)
        if self.status_pill is None:
            return
        colors = {
            "idle": (ACCENT_SOFT, ACCENT),
            "running": ("#FEF3C7", "#B45309"),
            "ok": ("#DCFCE7", "#166534"),
            "error": ("#FEE2E2", "#B91C1C"),
        }
        bg, fg = colors.get(kind, colors["idle"])
        self.status_pill.configure(fg_color=bg, text_color=fg)

    def mark_dirty(self, _event=None) -> None:
        if not self.running:
            self.set_pill("有未保存修改", "running")

    def append_output(self, text: str) -> None:
        safe_text = redact(text)
        self.current_output += safe_text
        if self.output is None:
            return
        self.output.insert("end", safe_text)
        self.output.see("end")

    def clear_log(self) -> None:
        self.current_output = ""
        if self.output is not None:
            self.output.delete("1.0", "end")
        self.output_var.set("日志已清空")

    def copy_log(self) -> None:
        if self.output is None:
            return
        text = self.output.get("1.0", "end").strip()
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.output_var.set("日志已复制")

    def set_running(self, running: bool, status: str) -> None:
        self.running = running
        self.output_var.set(status)
        state = "disabled" if running else "normal"
        for button in list(self.buttons):
            try:
                button.configure(state=state)
            except tk.TclError:
                self.buttons.remove(button)
        if running:
            self.set_pill("运行中", "running")
        elif status == "成功":
            self.set_pill("运行成功", "ok")
        elif "失败" in status:
            self.set_pill("执行失败", "error")
        else:
            self.set_pill("就绪", "idle")

    def prepare_run(self, status: str) -> bool:
        if self.running:
            self.output_var.set("任务运行中，请稍等")
            self.append_output("\n任务正在运行，请等待当前任务结束。\n")
            return False
        self.save_config()
        self.show_page("logs")
        if self.output is not None:
            self.output.delete("1.0", "end")
        self.current_output = ""
        self.set_running(True, status)
        self.append_output(f"{status}\n")
        return True

    def finish_run(self, status: str) -> None:
        self.set_running(False, status)
        self.update_overview_from_text(self.current_output)
        self.refresh_switches()

    def update_overview_from_text(self, text: str) -> None:
        if not text:
            return
        patterns = [
            (self.stat_continue_var, r"连续签到：\s*([^\s\n]+)", "continueDays"),
            (self.stat_card_var, r"补签卡：\s*([^\s\n]+)", "signCardNumber"),
            (self.stat_points_var, r"当前积分：\s*([^\s\n]+)", "points"),
            (self.stat_energy_var, r"当前能量体：\s*([^\s\n]+)", "energy"),
        ]
        for variable, pattern, json_key in patterns:
            matches = re.findall(pattern, text)
            if not matches:
                matches = re.findall(rf'"{json_key}"\s*:\s*"?([^",\s\n}}]+)"?', text)
            if matches:
                variable.set(str(matches[-1]).strip())
        names = re.findall(r"你好，([^\n]+)", text)
        if not names:
            names = re.findall(r'"accountName"\s*:\s*"([^"]+)"', text)
        if names:
            self.account_var.set(f"你好，{names[-1].strip()}")

    def load_latest_summary(self) -> None:
        log_file = ROOT / "logs" / (time.strftime("%Y-%m-%d") + ".log")
        if not log_file.exists():
            return
        try:
            text = log_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        self.update_overview_from_text(text)

    def update_schedule_summary(self) -> None:
        if is_windows():
            if self.daily_enabled.get():
                mode = f"每天 {self.schedule_trigger_time()} 触发"
                if self.random_minutes_enabled.get():
                    try:
                        delay_minutes = max(1, int((self.values.get("LYNKCO_RANDOM_DELAY_MINUTES") or "60").strip()))
                    except ValueError:
                        delay_minutes = 10
                    mode += f"，随机等待 0–{delay_minutes} 分钟（含秒）"
                summary = f"每日定时：已启用（{mode}）"
            else:
                summary = "每日定时：未启用"
            if self.startup_enabled.get():
                summary += "\n开机登录：已启用"
            else:
                summary += "\n开机登录：未启用"
        elif is_macos():
            summary = "每日定时：" + ("已启用" if self.daily_enabled.get() else "未启用")
            summary += "\n开机登录：" + ("已启用" if self.startup_enabled.get() else "未启用")
        else:
            summary = "当前系统不支持本地计划任务"
        self.schedule_summary_var.set(summary)

    def run_command(self, command: list[str]) -> None:
        if not self.prepare_run("运行中，正在请求接口..."):
            return

        def worker() -> None:
            proc: subprocess.Popen[str] | None = None
            try:
                env = os.environ.copy()
                env.setdefault("PYTHONIOENCODING", "utf-8")
                env.setdefault("PYTHONUNBUFFERED", "1")
                timeout = int(self.values.get("LYNKCO_AUTO_TIMEOUT") or "180")
                started = time.time()
                proc = subprocess.Popen(
                    command,
                    cwd=str(ROOT),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding=self.command_output_encoding(command),
                    errors="replace",
                    bufsize=1,
                    env=env,
                )

                lines: queue.Queue[str] = queue.Queue()

                def reader() -> None:
                    if proc is None or proc.stdout is None:
                        return
                    for line in proc.stdout:
                        lines.put(line)

                reader_thread = threading.Thread(target=reader, daemon=True)
                reader_thread.start()

                while proc.poll() is None or not lines.empty():
                    try:
                        line = lines.get(timeout=0.2)
                    except queue.Empty:
                        if proc.poll() is None and time.time() - started > timeout:
                            proc.kill()
                            raise subprocess.TimeoutExpired(command, timeout)
                        continue
                    self.root.after(0, self.append_output, line)

                reader_thread.join(timeout=1)
                while not lines.empty():
                    self.root.after(0, self.append_output, lines.get())
                code = proc.returncode if proc.returncode is not None else 1
                self.root.after(0, self.finish_run, "成功" if code == 0 else f"失败：{code}")
            except Exception as exc:
                self.root.after(0, self.append_output, str(exc))
                self.root.after(0, self.finish_run, "执行失败")

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def command_output_encoding(command: list[str]) -> str:
        if IS_FROZEN:
            return "utf-8"
        exe = Path(command[0]).name.lower() if command else ""
        if "python" in exe:
            return "utf-8"
        return locale.getpreferredencoding(False) or "utf-8"

    def run_python(self, args: list[str]) -> None:
        if IS_FROZEN:
            module = "auto" if args[0] == "lynkco_auto.py" else "daily"
            self.run_action(lambda callback: self.call_cli(module, args[1:], callback), stream_output=True)
            return
        self.run_command([self.python_executable(), *[str(SCRIPT_ROOT / arg) if arg.endswith(".py") else arg for arg in args]])

    def call_cli(self, module: str, args: list[str], stream_callback=None) -> tuple[int, str]:
        old_argv = sys.argv[:]
        old_env = os.environ.copy()
        stdout = StreamingBuffer(stream_callback)
        stderr = StreamingBuffer(stream_callback)
        code = 0
        try:
            os.environ.clear()
            os.environ.update({key: value for key, value in old_env.items() if not key.startswith("LYNKCO_")})
            sys.argv = [sys.argv[0], *args]
            module_name = "lynkco_auto" if module == "auto" else "lynkco_daily"
            cli_module = importlib.import_module(module_name)
            cli_module = importlib.reload(cli_module)
            cli_main = cli_module.main
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                try:
                    code = int(cli_main() or 0)
                except SystemExit as exc:
                    code = int(exc.code or 0) if isinstance(exc.code, int) else 1
        except Exception:
            code = 1
            traceback.print_exc(file=stderr)
        finally:
            sys.argv = old_argv
            os.environ.clear()
            os.environ.update(old_env)
        output = stdout.getvalue() + ("\n[stderr]\n" + stderr.getvalue() if stderr.getvalue() else "")
        return code, output

    def test_notification(self) -> None:
        self.run_python(["lynkco_auto.py", "--notify-test"])

    def task_run_command(self, scheduled: bool = False) -> str:
        suffix = " --scheduled" if scheduled else ""
        if IS_FROZEN:
            return f'"{sys.executable}" --cli auto{suffix}'
        python = self.collect_values().get("PYTHON_EXE") or sys.executable
        return f'"{python}" "{SCRIPT_ROOT / "lynkco_auto.py"}"{suffix}'

    def toggle_daily(self) -> None:
        if not (is_windows() or is_macos()):
            messagebox.showerror("不支持", "当前系统只支持 Windows 和 macOS。")
            return
        if self.daily_enabled.get():
            if is_windows():
                self.run_command(
                    [
                        "schtasks",
                        "/Create",
                        "/TN",
                        WINDOWS_DAILY_TASK,
                        "/TR",
                        self.task_run_command(scheduled=True),
                        "/SC",
                        "DAILY",
                        "/ST",
                        self.schedule_trigger_time(),
                        "/F",
                    ]
                )
            else:
                hour, minute = self.time_parts(self.schedule_trigger_time())
                self.create_macos_job(
                    MACOS_DAILY_LABEL,
                    {"Hour": int(hour), "Minute": int(minute)},
                    run_at_load=False,
                    scheduled=True,
                )
        else:
            if is_windows():
                self.run_command(["schtasks", "/Delete", "/TN", WINDOWS_DAILY_TASK, "/F"])
            else:
                self.remove_macos_job(MACOS_DAILY_LABEL)

    def toggle_startup(self) -> None:
        if not (is_windows() or is_macos()):
            messagebox.showerror("不支持", "当前系统只支持 Windows 和 macOS。")
            return
        if self.startup_enabled.get():
            if is_windows():
                self.run_command(
                    [
                        "schtasks",
                        "/Create",
                        "/TN",
                        WINDOWS_STARTUP_TASK,
                        "/TR",
                        self.task_run_command(),
                        "/SC",
                        "ONLOGON",
                        "/F",
                    ]
                )
            else:
                self.create_macos_job(MACOS_STARTUP_LABEL, None, run_at_load=True)
        else:
            if is_windows():
                self.run_command(["schtasks", "/Delete", "/TN", WINDOWS_STARTUP_TASK, "/F"])
            else:
                self.remove_macos_job(MACOS_STARTUP_LABEL)

    def macos_plist_path(self, label: str) -> Path:
        return Path.home() / "Library" / "LaunchAgents" / f"{label}.plist"

    def create_macos_job(self, label: str, schedule: dict[str, int] | None, run_at_load: bool, scheduled: bool = False) -> None:
        def action() -> tuple[int, str]:
            plist_path = self.macos_plist_path(label)
            plist_path.parent.mkdir(parents=True, exist_ok=True)
            logs_dir = ROOT / "logs"
            logs_dir.mkdir(exist_ok=True)
            plist: dict[str, Any] = {
                "Label": label,
                "ProgramArguments": [sys.executable, "--cli", "auto", *(["--scheduled"] if scheduled else [])]
                if IS_FROZEN
                else [
                    self.collect_values().get("PYTHON_EXE") or sys.executable,
                    str(SCRIPT_ROOT / "lynkco_auto.py"),
                    *(["--scheduled"] if scheduled else []),
                ],
                "WorkingDirectory": str(ROOT),
                "StandardOutPath": str(logs_dir / f"{label}.out.log"),
                "StandardErrorPath": str(logs_dir / f"{label}.err.log"),
                "EnvironmentVariables": {"PYTHONIOENCODING": "utf-8"},
            }
            if schedule is not None:
                plist["StartCalendarInterval"] = schedule
            if run_at_load:
                plist["RunAtLoad"] = True
            with plist_path.open("wb") as file:
                plistlib.dump(plist, file, sort_keys=False)

            uid = str(os.getuid())
            self.command_ok(["launchctl", "bootout", f"gui/{uid}/{label}"])
            proc = subprocess.run(
                ["launchctl", "bootstrap", f"gui/{uid}", str(plist_path)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            output = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
            if proc.returncode == 0:
                output = output or f"已启用 macOS 任务：{label}\n"
            return proc.returncode, output

        self.run_action(action)

    def remove_macos_job(self, label: str) -> None:
        def action() -> tuple[int, str]:
            uid = str(os.getuid())
            self.command_ok(["launchctl", "bootout", f"gui/{uid}/{label}"])
            self.macos_plist_path(label).unlink(missing_ok=True)
            return 0, f"已关闭 macOS 任务：{label}\n"

        self.run_action(action)

    def run_action(self, action, stream_output: bool = False) -> None:
        if not self.prepare_run("运行中，正在执行操作..."):
            return

        def worker() -> None:
            try:
                if stream_output:
                    callback = lambda text: self.root.after(0, self.append_output, text)
                    code, output = action(callback)
                else:
                    code, output = action()
                    self.root.after(0, self.append_output, output)
                self.root.after(0, self.finish_run, "成功" if code == 0 else f"失败：{code}")
            except Exception as exc:
                self.root.after(0, self.append_output, str(exc))
                self.root.after(0, self.finish_run, "执行失败")

        threading.Thread(target=worker, daemon=True).start()

    def command_ok(self, command: list[str]) -> bool:
        try:
            proc = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding=self.command_output_encoding(command),
                errors="replace",
                timeout=8,
            )
            return proc.returncode == 0
        except OSError:
            return False

    def refresh_switches(self) -> None:
        if is_windows():
            self.daily_enabled.set(self.command_ok(["schtasks", "/Query", "/TN", WINDOWS_DAILY_TASK]))
            self.startup_enabled.set(self.command_ok(["schtasks", "/Query", "/TN", WINDOWS_STARTUP_TASK]))
        elif is_macos():
            uid = str(os.getuid())
            self.daily_enabled.set(self.command_ok(["launchctl", "print", f"gui/{uid}/{MACOS_DAILY_LABEL}"]))
            self.startup_enabled.set(self.command_ok(["launchctl", "print", f"gui/{uid}/{MACOS_STARTUP_LABEL}"]))
        self.update_schedule_summary()

    def open_url(self, url: str) -> None:
        webbrowser.open(url)

    def open_folder(self) -> None:
        if is_windows():
            os.startfile(ROOT)  # type: ignore[attr-defined]
        elif is_macos():
            subprocess.Popen(["open", str(ROOT)])
        else:
            subprocess.Popen(["xdg-open", str(ROOT)])


def main() -> int:
    ctk.set_appearance_mode("light")
    root = ctk.CTk()
    LynkcoGui(root)
    root.update_idletasks()
    width, height = 1120, 760
    x = max(0, (root.winfo_screenwidth() - width) // 2)
    y = max(0, (root.winfo_screenheight() - height) // 2)
    root.geometry(f"{width}x{height}+{x}+{y}")
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
