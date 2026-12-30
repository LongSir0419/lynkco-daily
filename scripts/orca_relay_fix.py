#!/usr/bin/env python3
"""诊断并修复 Orca 聊天会话 kept-relay 失联问题。

症状：Orca 提示 "Claude couldn't start / Claude couldn't restart"，
trace 日志出现 KeptProviderRelayUnreachableError / agent_kept_running_unreachable。

原因：会话忙碌时关闭标签页，Orca 把 relay 放到后台保活；之后 relay 与 daemon
失联，daemon 内存里仍缓存着这条 kept-relay 记录，既连不上旧进程又拒绝启动新进程。

处理：结束失联的 relay 进程及其所属的 stale terminal daemon 进程
（主要是 Orca.exe / claude.exe / orca-terminal-host.exe），Orca 会在下次发消息时
自动重建 daemon 和 relay。会话历史保存在磁盘上，不会丢失。

用法:
    python scripts/orca_relay_fix.py              # 只诊断，不结束进程
    python scripts/orca_relay_fix.py --fix        # 执行清理
    python scripts/orca_relay_fix.py --fix --force # 即使 daemon 下还有其他活跃 relay 也清理
    python scripts/orca_relay_fix.py --self-test  # 运行内置单元测试
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import logging
import os
import sys
import unittest
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

logger = logging.getLogger("orca_relay_fix")

IS_WINDOWS = os.name == "nt"

PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TH32CS_SNAPPROCESS = 0x00000002
STILL_ACTIVE = 259
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

ALLOWED_CHILD_NAMES = frozenset({"claude.exe", "orca-terminal-host.exe"})
DAEMON_EXE_NAME = "orca.exe"


# ---------------------------------------------------------------------------
# 数据模型
# ---------------------------------------------------------------------------


@dataclass
class RelayState:
    """daemon.log 中记录的单个 relay 状态。"""

    relay_id: str
    relay_pid: Optional[int] = None
    daemon_pid: Optional[int] = None
    detached_armed: bool = False
    closed: bool = False


@dataclass
class DaemonLogState:
    """daemon.log 的解析结果。"""

    relays: dict[str, RelayState] = field(default_factory=dict)
    daemon_pids: set[int] = field(default_factory=set)
    daemon_starts_ms: dict[int, int] = field(default_factory=dict)


@dataclass(frozen=True)
class StaleRelay:
    """确认失联、需要清理的 relay。"""

    relay_id: str
    daemon_pid: int
    relay_pid: Optional[int] = None
    session_id: Optional[str] = None
    reason: str = ""


@dataclass(frozen=True)
class ProcessInfo:
    """Windows 进程快照中的一项。"""

    pid: int
    ppid: int
    name: str


@dataclass
class FixPlan:
    """单个 stale daemon 及其待结束的子进程。"""

    daemon_pid: int
    daemon_name: str
    children: list[ProcessInfo]
    relays: list[StaleRelay]


# ---------------------------------------------------------------------------
# 日志解析
# ---------------------------------------------------------------------------


def _parse_json_line(raw: str) -> Optional[dict]:
    raw = raw.strip()
    if not raw:
        return None
    try:
        entry = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return entry if isinstance(entry, dict) else None


def _daemon_pid_from_relay_id(relay_id: str) -> Optional[int]:
    """relayId 形如 r-46488-8fb8820e-...，第二段是所属 daemon 的 PID。"""
    parts = relay_id.split("-")
    if len(parts) < 2 or parts[0] != "r":
        return None
    try:
        return int(parts[1])
    except ValueError:
        return None


def _parse_iso_ms(ts: object) -> Optional[int]:
    """把 daemon.log 的 ISO 时间戳转成 Unix 毫秒。"""
    if not isinstance(ts, str) or not ts:
        return None
    try:
        parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return int(parsed.timestamp() * 1000)


def parse_daemon_log(lines: Iterable[str]) -> DaemonLogState:
    """解析 daemon.log，跟踪每个 relay 的 PID、所属 daemon 和关闭状态。"""
    state = DaemonLogState()
    for raw in lines:
        entry = _parse_json_line(raw)
        if entry is None:
            continue
        event = entry.get("event")
        pid = entry.get("pid")
        relay_id = entry.get("relayId")

        if event in ("startup", "ready") and isinstance(pid, int):
            state.daemon_pids.add(pid)
            started_ms = _parse_iso_ms(entry.get("ts"))
            if started_ms is not None:
                state.daemon_starts_ms.setdefault(pid, started_ms)
        elif event == "relay-spawned" and isinstance(relay_id, str):
            relay = state.relays.setdefault(relay_id, RelayState(relay_id=relay_id))
            if isinstance(pid, int):
                relay.relay_pid = pid
            relay.daemon_pid = relay.daemon_pid or _daemon_pid_from_relay_id(relay_id)
        elif event == "relay-attached" and isinstance(relay_id, str):
            relay = state.relays.setdefault(relay_id, RelayState(relay_id=relay_id))
            if isinstance(pid, int):
                relay.daemon_pid = pid
            relay.daemon_pid = relay.daemon_pid or _daemon_pid_from_relay_id(relay_id)
        elif event == "relay-detached" and isinstance(relay_id, str):
            relay = state.relays.setdefault(relay_id, RelayState(relay_id=relay_id))
            relay.detached_armed = bool(entry.get("armed"))
        elif event == "relay-closed" and isinstance(relay_id, str):
            relay = state.relays.setdefault(relay_id, RelayState(relay_id=relay_id))
            relay.closed = True
            if relay.daemon_pid is None and isinstance(pid, int):
                relay.daemon_pid = pid

    for relay in state.relays.values():
        if relay.daemon_pid is None:
            relay.daemon_pid = _daemon_pid_from_relay_id(relay.relay_id)
    return state


def find_trace_stale_relays(lines: Iterable[str]) -> dict[str, StaleRelay]:
    """从 main.trace.ndjson 中提取报过 kept-relay 不可达的 relay（按 relayId 去重取最新）。"""
    found: dict[str, StaleRelay] = {}
    for raw in lines:
        if "agent_kept_running_unreachable" not in raw:
            continue
        entry = _parse_json_line(raw)
        if entry is None:
            continue
        attrs = entry.get("attributes")
        if not isinstance(attrs, dict):
            continue
        relay_id = attrs.get("relayId")
        if not isinstance(relay_id, str):
            continue
        daemon_pid = attrs.get("daemonPid")
        if not isinstance(daemon_pid, int):
            daemon_pid = _daemon_pid_from_relay_id(relay_id)
        if daemon_pid is None:
            continue
        session_id = attrs.get("sessionId")
        found[relay_id] = StaleRelay(
            relay_id=relay_id,
            daemon_pid=daemon_pid,
            session_id=session_id if isinstance(session_id, str) else None,
            reason="trace 中出现 agent_kept_running_unreachable",
        )
    return found


def select_stale_relays(
    state: DaemonLogState,
    trace_stale: dict[str, StaleRelay],
    alive_pids: set[int],
) -> list[StaleRelay]:
    """综合 trace 错误与 daemon.log 状态，筛出仍需要清理的 stale relay。

    只使用纯数据（alive_pids），便于单元测试。
    """
    stale: list[StaleRelay] = []
    seen: set[str] = set()

    # 1. trace 明确报过 kept-relay 不可达，且 relay 未关闭、所属 daemon 仍存活
    for relay_id, item in trace_stale.items():
        relay = state.relays.get(relay_id)
        if relay is not None and relay.closed:
            continue
        daemon_pid = (relay.daemon_pid if relay is not None else None) or item.daemon_pid
        if daemon_pid not in alive_pids:
            continue
        stale.append(
            StaleRelay(
                relay_id=relay_id,
                daemon_pid=daemon_pid,
                relay_pid=relay.relay_pid if relay is not None else None,
                session_id=item.session_id,
                reason=item.reason,
            )
        )
        seen.add(relay_id)

    # 2. daemon.log 中处于后台保活、但 relay 进程已不在且未记录关闭，同样视为脏记录
    for relay in state.relays.values():
        if relay.relay_id in seen or relay.closed or not relay.detached_armed:
            continue
        if relay.relay_pid is not None and relay.relay_pid in alive_pids:
            continue
        daemon_pid = relay.daemon_pid
        if daemon_pid is None or daemon_pid not in alive_pids:
            continue
        stale.append(
            StaleRelay(
                relay_id=relay.relay_id,
                daemon_pid=daemon_pid,
                relay_pid=relay.relay_pid,
                reason="daemon.log 中保活 relay 未关闭但进程已退出",
            )
        )
    return stale


# ---------------------------------------------------------------------------
# Windows 进程操作
# ---------------------------------------------------------------------------


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def _kernel32() -> ctypes.WinDLL:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL
    k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k32.TerminateProcess.restype = wintypes.BOOL
    k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k32.GetExitCodeProcess.restype = wintypes.BOOL
    return k32


def list_processes() -> list[ProcessInfo]:
    """返回当前所有进程（PID、父 PID、可执行文件名）。非 Windows 返回空列表。"""
    if not IS_WINDOWS:
        return []
    k32 = _kernel32()
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    k32.Process32FirstW.restype = wintypes.BOOL
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    k32.Process32NextW.restype = wintypes.BOOL

    snapshot = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == INVALID_HANDLE_VALUE:
        raise OSError(f"CreateToolhelp32Snapshot 失败，error={ctypes.get_last_error()}")

    processes: list[ProcessInfo] = []
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        ok = k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            processes.append(
                ProcessInfo(
                    pid=int(entry.th32ProcessID),
                    ppid=int(entry.th32ParentProcessID),
                    name=entry.szExeFile,
                )
            )
            ok = k32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snapshot)
    return processes


def is_process_alive(pid: int) -> bool:
    if not IS_WINDOWS or pid <= 0:
        return False
    k32 = _kernel32()
    handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == STILL_ACTIVE
    finally:
        k32.CloseHandle(handle)


def get_process_creation_time_ms(pid: int) -> Optional[int]:
    """返回进程创建时间（Unix 毫秒），用于防止 PID 复用误杀。"""
    if not IS_WINDOWS or pid <= 0:
        return None
    k32 = _kernel32()
    k32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    k32.GetProcessTimes.restype = wintypes.BOOL
    handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        creation = wintypes.FILETIME()
        exit_time = wintypes.FILETIME()
        kernel_time = wintypes.FILETIME()
        user_time = wintypes.FILETIME()
        ok = k32.GetProcessTimes(
            handle,
            ctypes.byref(creation),
            ctypes.byref(exit_time),
            ctypes.byref(kernel_time),
            ctypes.byref(user_time),
        )
        if not ok:
            return None
        ticks = (creation.dwHighDateTime << 32) | creation.dwLowDateTime
        # FILETIME 从 1601-01-01 起算，单位 100ns
        return ticks // 10_000 - 11_644_473_600_000
    finally:
        k32.CloseHandle(handle)


def terminate_process(pid: int) -> tuple[bool, int]:
    """结束进程，返回 (是否成功, Win32 错误码)。"""
    if not IS_WINDOWS:
        return False, 0
    if not is_process_alive(pid):
        return True, 0
    k32 = _kernel32()
    handle = k32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not handle:
        return False, ctypes.get_last_error()
    try:
        ok = bool(k32.TerminateProcess(handle, 1))
        return ok, ctypes.get_last_error()
    finally:
        k32.CloseHandle(handle)


# ---------------------------------------------------------------------------
# 计划与执行
# ---------------------------------------------------------------------------


def _protected_pids(processes: list[ProcessInfo]) -> set[int]:
    """当前进程及其所有祖先进程，绝不能被误杀。"""
    parent_map = {proc.pid: proc.ppid for proc in processes}
    protected: set[int] = set()
    current = os.getpid()
    while current and current not in protected:
        protected.add(current)
        current = parent_map.get(current, 0)
    return protected


def build_plans(
    state: DaemonLogState,
    stale_relays: list[StaleRelay],
    processes: list[ProcessInfo],
    require_known_daemon: bool = True,
    process_creation_ms: Optional[dict[int, Optional[int]]] = None,
    creation_tolerance_ms: int = 120_000,
) -> tuple[list[FixPlan], list[str]]:
    """生成清理计划。返回 (计划列表, 需要提示的问题列表)。"""
    process_map = {proc.pid: proc for proc in processes}
    known_daemons = state.daemon_pids | {
        relay.daemon_pid for relay in state.relays.values() if relay.daemon_pid is not None
    }
    stale_ids = {relay.relay_id for relay in stale_relays}
    protected = _protected_pids(processes)

    plans: dict[int, FixPlan] = {}
    warnings: list[str] = []

    for relay in stale_relays:
        daemon = process_map.get(relay.daemon_pid)
        if daemon is None:
            continue  # daemon 已经退出，无需处理
        if daemon.name.lower() != DAEMON_EXE_NAME:
            warnings.append(
                f"PID {daemon.pid} 不是 Orca daemon（实际为 {daemon.name}），跳过以避免 PID 复用误杀"
            )
            continue
        if require_known_daemon and daemon.pid not in known_daemons:
            warnings.append(f"PID {daemon.pid} 未出现在 daemon.log 的 daemon 记录中，跳过")
            continue
        if process_creation_ms is not None:
            created_ms = process_creation_ms.get(daemon.pid)
            expected_ms = state.daemon_starts_ms.get(daemon.pid)
            if created_ms is None:
                warnings.append(f"无法查询 PID {daemon.pid} 的创建时间，跳过以避免 PID 复用误杀")
                continue
            if expected_ms is not None and abs(created_ms - expected_ms) > creation_tolerance_ms:
                warnings.append(
                    f"PID {daemon.pid} 的创建时间与 daemon.log 记录不符，疑似 PID 复用，跳过"
                )
                continue
        if daemon.pid in protected:
            warnings.append(f"PID {daemon.pid} 是当前进程或其祖先进程，跳过")
            continue

        children = [proc for proc in processes if proc.ppid == daemon.pid and proc.pid not in protected]
        if daemon.pid not in plans:
            plans[daemon.pid] = FixPlan(
                daemon_pid=daemon.pid,
                daemon_name=daemon.name,
                children=children,
                relays=[],
            )
        plans[daemon.pid].relays.append(relay)

        # 同一 daemon 下还有未失联且未关闭的活跃 relay 时给出风险提示
        other_open = [
            r.relay_id
            for r in state.relays.values()
            if r.daemon_pid == daemon.pid and not r.closed and r.relay_id not in stale_ids
        ]
        if other_open:
            warnings.append(
                f"daemon PID {daemon.pid} 下还有未失联的 relay {', '.join(other_open)}，清理会中断它们"
            )
    return list(plans.values()), warnings


def apply_plans(plans: list[FixPlan], force: bool, warnings: list[str]) -> int:
    """执行清理计划，返回失败数量。"""
    if not force and any("未失联的 relay" in warning for warning in warnings):
        for plan in plans:
            logger.warning(
                "daemon PID %s 下存在其他活跃 relay，未加 --force 时不清理；已跳过",
                plan.daemon_pid,
            )
        return 0

    failures = 0
    for plan in plans:
        logger.info("清理 daemon PID %s (%s)", plan.daemon_pid, plan.daemon_name)
        for relay in plan.relays:
            logger.info(
                "  - relay %s (pid=%s, session=%s, 原因: %s)",
                relay.relay_id,
                relay.relay_pid if relay.relay_pid is not None else "已退出",
                relay.session_id or "-",
                relay.reason,
            )

        # 先结束 daemon 的子进程（relay 及 terminal host 辅助进程）
        for child in plan.children:
            child_name = child.name.lower()
            if child_name not in ALLOWED_CHILD_NAMES:
                logger.warning("  跳过未知子进程 PID %s (%s)", child.pid, child.name)
                continue
            ok, err = terminate_process(child.pid)
            if ok:
                logger.info("  已结束子进程 PID %s (%s)", child.pid, child.name)
            else:
                failures += 1
                logger.error("  结束子进程 PID %s (%s) 失败，error=%s", child.pid, child.name, err)

        # 再结束 daemon 本身，清除其内存里的 kept-relay 记录
        ok, err = terminate_process(plan.daemon_pid)
        if ok:
            logger.info("  已结束 daemon PID %s", plan.daemon_pid)
        else:
            failures += 1
            logger.error("  结束 daemon PID %s 失败，error=%s", plan.daemon_pid, err)
    return failures


def _read_lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        logger.warning("读取日志失败 %s: %s", path, exc)
        return []


def resolve_orca_appdata() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "orca"
    return Path.home() / ".orca"


def run(args: argparse.Namespace) -> int:
    appdata = Path(args.appdata) if args.appdata else resolve_orca_appdata()
    logs_dir = appdata / "logs"
    daemon_log = logs_dir / "daemon.log"
    trace_log = logs_dir / "main.trace.ndjson"

    if not daemon_log.exists() and not trace_log.exists():
        logger.error("未找到 Orca 日志目录：%s", logs_dir)
        return 1

    state = parse_daemon_log(_read_lines(daemon_log))
    trace_stale = find_trace_stale_relays(_read_lines(trace_log))

    if IS_WINDOWS:
        processes = list_processes()
        alive_pids = {proc.pid for proc in processes}
    else:
        processes = []
        alive_pids = set()

    stale_relays = select_stale_relays(state, trace_stale, alive_pids)
    if not stale_relays:
        logger.info("未发现失联的 kept-relay，无需处理。")
        return 0

    creation_ms: Optional[dict[int, Optional[int]]] = None
    if IS_WINDOWS:
        creation_ms = {
            daemon_pid: get_process_creation_time_ms(daemon_pid)
            for daemon_pid in {relay.daemon_pid for relay in stale_relays}
        }

    plans, warnings = build_plans(state, stale_relays, processes, process_creation_ms=creation_ms)
    for warning in warnings:
        logger.warning(warning)

    if not plans:
        logger.info(
            "发现 %d 条历史报错记录，但对应 relay/daemon 已不存在，无需清理。",
            len(stale_relays),
        )
        return 0

    logger.info("发现 %d 个需要清理的 stale daemon：", len(plans))
    for plan in plans:
        logger.info(
            "  daemon PID %s (%s)：%d 个 stale relay，%d 个子进程",
            plan.daemon_pid,
            plan.daemon_name,
            len(plan.relays),
            len(plan.children),
        )
        for child in plan.children:
            logger.info("    子进程 PID %s (%s)", child.pid, child.name)

    if not args.fix:
        logger.info("当前为诊断模式，未结束任何进程。确认无误后加 --fix 执行清理。")
        return 2

    failures = apply_plans(plans, args.force, warnings)
    if failures:
        logger.error("清理完成，但有 %d 个进程结束失败。", failures)
        return 1

    logger.info("清理完成。回到 Orca 对话框重新发送消息即可，Orca 会自动重建 daemon 和 relay。")
    logger.info("会话历史保存在磁盘上，不会丢失。")
    return 0


# ---------------------------------------------------------------------------
# 内置单元测试
# ---------------------------------------------------------------------------


class _ParsingTests(unittest.TestCase):
    def test_parse_daemon_log_tracks_relay_lifecycle(self) -> None:
        lines = [
            json.dumps({"src": "daemon", "ts": "t1", "pid": 46488, "event": "startup"}),
            json.dumps(
                {
                    "src": "daemon",
                    "ts": "t2",
                    "pid": 25732,
                    "event": "relay-spawned",
                    "relayId": "r-46488-8fb8820e",
                }
            ),
            json.dumps(
                {
                    "src": "daemon",
                    "ts": "t3",
                    "pid": 46488,
                    "event": "relay-attached",
                    "relayId": "r-46488-8fb8820e",
                }
            ),
            json.dumps(
                {
                    "src": "daemon",
                    "ts": "t4",
                    "pid": 46488,
                    "event": "relay-detached",
                    "relayId": "r-46488-8fb8820e",
                    "armed": True,
                    "busy": True,
                }
            ),
            "not-json",
            "",
        ]
        state = parse_daemon_log(lines)
        relay = state.relays["r-46488-8fb8820e"]
        self.assertEqual(relay.relay_pid, 25732)
        self.assertEqual(relay.daemon_pid, 46488)
        self.assertTrue(relay.detached_armed)
        self.assertFalse(relay.closed)
        self.assertIn(46488, state.daemon_pids)

    def test_parse_daemon_log_marks_closed(self) -> None:
        lines = [
            json.dumps({"pid": 100, "event": "relay-spawned", "relayId": "r-100-abc"}),
            json.dumps({"pid": 100, "event": "relay-detached", "relayId": "r-100-abc", "armed": True}),
            json.dumps({"pid": 100, "event": "relay-closed", "relayId": "r-100-abc"}),
        ]
        state = parse_daemon_log(lines)
        self.assertTrue(state.relays["r-100-abc"].closed)

    def test_daemon_pid_from_relay_id(self) -> None:
        self.assertEqual(_daemon_pid_from_relay_id("r-46488-8fb8820e"), 46488)
        self.assertIsNone(_daemon_pid_from_relay_id("bad-id"))
        self.assertIsNone(_daemon_pid_from_relay_id("r-abc-def"))

    def test_find_trace_stale_relays(self) -> None:
        lines = [
            json.dumps(
                {
                    "name": "agentSession.provider-start",
                    "attributes": {
                        "relayId": "r-46488-8fb8820e",
                        "daemonPid": 46488,
                        "sessionId": "sess-1",
                        "providerDetail": "KeptProviderRelayUnreachableError: "
                        "agent_kept_running_unreachable [unreachable]",
                    },
                }
            ),
            json.dumps(
                {
                    "name": "agentSession.provider-start",
                    "attributes": {"relayId": "r-1-healthy", "daemonPid": 1},
                }
            ),
        ]
        stale = find_trace_stale_relays(lines)
        self.assertEqual(list(stale), ["r-46488-8fb8820e"])
        self.assertEqual(stale["r-46488-8fb8820e"].daemon_pid, 46488)
        self.assertEqual(stale["r-46488-8fb8820e"].session_id, "sess-1")

    def test_select_stale_relays_prefers_trace_and_ignores_closed(self) -> None:
        state = DaemonLogState(
            relays={
                "r-10-open": RelayState(
                    "r-10-open", relay_pid=111, daemon_pid=10, detached_armed=True
                ),
                "r-10-dead": RelayState(
                    "r-10-dead", relay_pid=222, daemon_pid=10, detached_armed=True
                ),
                "r-20-closed": RelayState(
                    "r-20-closed", relay_pid=333, daemon_pid=20, closed=True
                ),
            },
            daemon_pids={10, 20},
        )
        trace_stale = {"r-10-open": StaleRelay("r-10-open", 10, reason="trace error")}
        stale = select_stale_relays(state, trace_stale, alive_pids={10, 20})
        ids = {item.relay_id for item in stale}
        # r-10-open: trace 报错；r-10-dead: relay 进程 222 不在 alive_pids 中；
        # r-20-closed 已关闭，不选中
        self.assertEqual(ids, {"r-10-open", "r-10-dead"})

    def test_select_stale_relays_skips_when_relay_alive_without_trace_error(self) -> None:
        state = DaemonLogState(
            relays={
                "r-10-ok": RelayState(
                    "r-10-ok", relay_pid=111, daemon_pid=10, detached_armed=True
                )
            },
            daemon_pids={10},
        )
        self.assertEqual(select_stale_relays(state, {}, alive_pids={10, 111}), [])

    def test_build_plans_requires_daemon_name_and_collects_children(self) -> None:
        state = DaemonLogState(
            relays={"r-10-x": RelayState("r-10-x", relay_pid=111, daemon_pid=10)},
            daemon_pids={10},
        )
        processes = [
            ProcessInfo(10, 1, "Orca.exe"),
            ProcessInfo(111, 10, "claude.exe"),
            ProcessInfo(112, 10, "orca-terminal-host.exe"),
            ProcessInfo(113, 10, "notepad.exe"),
            ProcessInfo(999, 1, "Orca.exe"),
        ]
        stale = [StaleRelay("r-10-x", 10, relay_pid=111, reason="test")]
        plans, warnings = build_plans(state, stale, processes)
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0].daemon_pid, 10)
        self.assertEqual({child.pid for child in plans[0].children}, {111, 112, 113})
        self.assertEqual(warnings, [])

    def test_build_plans_rejects_non_orca_daemon(self) -> None:
        state = DaemonLogState(
            relays={"r-10-x": RelayState("r-10-x", relay_pid=111, daemon_pid=10)},
            daemon_pids={10},
        )
        processes = [ProcessInfo(10, 1, "other.exe"), ProcessInfo(111, 10, "claude.exe")]
        plans, warnings = build_plans(state, [StaleRelay("r-10-x", 10)], processes)
        self.assertEqual(plans, [])
        self.assertTrue(any("不是 Orca daemon" in warning for warning in warnings))

    def test_build_plans_rejects_pid_reuse(self) -> None:
        state = DaemonLogState(
            relays={"r-10-x": RelayState("r-10-x", relay_pid=111, daemon_pid=10)},
            daemon_pids={10},
            daemon_starts_ms={10: 1_000_000},
        )
        processes = [ProcessInfo(10, 1, "Orca.exe"), ProcessInfo(111, 10, "claude.exe")]
        plans, warnings = build_plans(
            state,
            [StaleRelay("r-10-x", 10)],
            processes,
            process_creation_ms={10: 9_000_000},
        )
        self.assertEqual(plans, [])
        self.assertTrue(any("PID 复用" in warning for warning in warnings))


def _run_self_test() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(_ParsingTests)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------


def _configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="修复 Orca 会话 kept-relay 失联问题")
    parser.add_argument("--fix", action="store_true", help="实际结束失联的 relay 与 stale daemon")
    parser.add_argument("--force", action="store_true", help="即使 daemon 下还有其他活跃 relay 也执行清理")
    parser.add_argument("--appdata", help="Orca 数据目录（默认 %%APPDATA%%\\orca）")
    parser.add_argument("--self-test", action="store_true", help="运行内置单元测试")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    _configure_logging()
    if args.self_test:
        return _run_self_test()
    if not IS_WINDOWS and not args.appdata:
        logger.error("本脚本仅支持 Windows。")
        return 1
    try:
        return run(args)
    except OSError as exc:
        logger.error("执行失败: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
