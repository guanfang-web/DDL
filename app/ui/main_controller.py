from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QStyle, QSystemTrayIcon

from app.config import AppConfig
from app.services.date_parser import parse_due_text
from app.services.grouping import GroupingService, LLMRequiredError as GroupingLLMRequiredError
from app.services.llm_client import LLMClient
from app.services.license_service import LicenseService
from app.services.review_service import LLMRequiredError as ReviewLLMRequiredError, ReviewService
from app.services.strategy import LLMRequiredError as StrategyLLMRequiredError, StrategyService
from app.services.workspace_service import WorkspaceService
from app.storage.db import Database
from app.ui.floating_widget import FloatingWidget
from app.ui.license_dialog import LicenseDialog
from app.ui.styles import detect_system_theme


class HotkeyBridge(QObject):
    toggle_panel = Signal()
    toggle_float = Signal()
    focus_add = Signal()
    quit_app = Signal()


class MainController(QObject):
    def __init__(
        self,
        app: QApplication,
        config: AppConfig,
        db: Database,
        llm: LLMClient,
        grouping: GroupingService,
        reviews: ReviewService,
        strategy: StrategyService,
        workspace: WorkspaceService,
        license_service: LicenseService,
    ) -> None:
        super().__init__()
        self.app = app
        self.config = config
        self.db = db
        self.llm = llm
        self.grouping = grouping
        self.reviews = reviews
        self.strategy = strategy
        self.workspace = workspace
        self.license_service = license_service

        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ddl-worker")
        self._active_future: Future | None = None
        self._active_label = ""
        self._active_success_cb: Callable[[Any], None] | None = None
        self._future_poll_timer = QTimer(self)
        self._future_poll_timer.setInterval(120)
        self._future_poll_timer.timeout.connect(self._poll_active_future)
        self._last_persisted_usage: tuple[int, int] = (-1, -1)
        self._last_interaction_at = datetime.now()
        self._pending_position: tuple[int, int] | None = None

        self.deadline_top_k = self.db.get_int_setting("deadline_top_k", config.top_k)
        self.review_top_k = self.db.get_int_setting("review_top_k", config.review_top_k)
        self.idle_ball_seconds = self.db.get_int_setting("idle_ball_seconds", config.idle_ball_seconds)
        self.last_mode = self.db.get_setting("last_mode", "deadline") or "deadline"
        self.last_x = self.db.get_int_setting("window_x", 24)
        self.last_y = self.db.get_int_setting("window_y", 24)
        self.workspace_root = Path(
            self.db.get_setting("workspace_root", str(workspace.root_dir)) or str(workspace.root_dir)
        )
        if self.workspace_root != workspace.root_dir:
            try:
                self.workspace.set_root_dir(self.workspace_root)
            except Exception:
                self.workspace_root = workspace.root_dir

        self._theme_pref = self.db.get_setting("theme_preference", "system") or "system"

        self.floating = FloatingWidget(deadline_top_k=self.deadline_top_k, review_top_k=self.review_top_k)
        self.floating.move(self.last_x, self.last_y)
        self.floating.set_content_mode("review" if self.last_mode == "review" else "deadline")

        # Apply saved / detected theme immediately (before the window is shown)
        self._current_theme = self._resolve_theme(self._theme_pref)
        self.floating.apply_theme(self._current_theme)
        self.floating.set_workspace_label(str(self.workspace_root))
        self.floating.add_requested.connect(self.add_event_from_input)
        self.floating.fill_sample_requested.connect(self._fill_sample_deadline)
        self.floating.update_event_requested.connect(self.update_event_from_input)
        self.floating.mark_done_requested.connect(self.mark_done)
        self.floating.open_folder_requested.connect(self.open_event_folder)
        self.floating.delete_event_requested.connect(self.delete_event)
        self.floating.strategy_requested.connect(self.generate_strategy)
        self.floating.sync_groups_requested.connect(self.sync_groups)
        self.floating.change_workspace_requested.connect(self.choose_workspace_root)
        self.floating.toggle_mode_requested.connect(self.toggle_mode)
        self.floating.settings_requested.connect(self.open_settings)
        self.floating.collapse_requested.connect(self.show_ball)
        self.floating.deadline_topk_changed.connect(self.set_deadline_topk)
        self.floating.review_topk_changed.connect(self.set_review_topk)
        self.floating.save_review_requested.connect(self.save_review_entry)
        self.floating.delete_review_requested.connect(self.delete_review_entry)
        self.floating.toggle_review_flag_requested.connect(self.toggle_review_flag)
        self.floating.review_llm_summary_requested.connect(self.generate_review_summaries)
        self.floating.settings_paste_license_btn.clicked.connect(self._paste_license_code_to_settings)
        self.floating.settings_license_activate_btn.clicked.connect(self.activate_from_settings)
        self.floating.settings_license_refresh_btn.clicked.connect(self.refresh_from_settings)
        self.floating.undo_mark_done_requested.connect(self._undo_mark_done)
        self.floating.new_review_requested.connect(self._populate_review_suggestions)
        self.floating.settings_ai_test_btn.clicked.connect(self._test_llm_connection)
        self.floating.settings_backup_now_btn.clicked.connect(self._backup_database_now)
        self.floating.settings_backup_open_dir_btn.clicked.connect(self._open_backup_dir)
        self.floating.settings_copy_device_id_btn.clicked.connect(self._copy_device_id)
        self.floating.settings_purge_deleted_btn.clicked.connect(self._purge_soft_deleted_events)
        self.floating.settings_theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        self.floating.activity.connect(self._mark_activity)
        self.floating.ball_activated.connect(self.show_panel)
        self.floating.position_changed.connect(self._remember_position)

        self.bridge = HotkeyBridge()
        self.bridge.toggle_panel.connect(self.toggle_panel_state)
        self.bridge.toggle_float.connect(self.toggle_float)
        self.bridge.focus_add.connect(self.focus_add)
        self.bridge.quit_app.connect(self.quit)

        self.tray = self._create_tray_icon()
        self._register_hotkeys()

        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(60_000)
        self.refresh_timer.timeout.connect(self.refresh_current_mode)
        self.refresh_timer.start()

        self.countdown_timer = QTimer(self)
        self.countdown_timer.setInterval(1_000)
        self.countdown_timer.timeout.connect(self.floating.refresh_time_labels)
        self.countdown_timer.start()

        self.idle_timer = QTimer(self)
        self.idle_timer.setInterval(1_000)
        self.idle_timer.timeout.connect(self._check_idle_collapse)
        self.idle_timer.start()

        # P3-01: poll Windows system theme every 30 s (only when pref == "system")
        self._theme_poll_timer = QTimer(self)
        self._theme_poll_timer.setInterval(30_000)
        self._theme_poll_timer.timeout.connect(self._check_system_theme)
        if self._theme_pref == "system":
            self._theme_poll_timer.start()

        # Auto-refresh license token every 6 hours so it never expires silently.
        # The first refresh fires 3 s after startup (non-blocking, in a worker thread).
        self._license_refresh_future = None
        self._license_refresh_poll_timer = QTimer(self)
        self._license_refresh_poll_timer.setInterval(500)
        self._license_refresh_poll_timer.timeout.connect(self._poll_license_refresh)

        self._license_refresh_timer = QTimer(self)
        self._license_refresh_timer.setInterval(6 * 3600 * 1_000)  # 6 hours
        self._license_refresh_timer.timeout.connect(self._auto_refresh_license)
        self._license_refresh_timer.start()
        QTimer.singleShot(3_000, self._auto_refresh_license)

        self._import_workspace_events(show_status=False)
        self._sync_onboarding_state()
        self.refresh_all()
        self.show_panel()
        self.floating.show()
        self._apply_license_status()
        if self._should_guide_license():
            QTimer.singleShot(0, self.show_license_onboarding)
        if self.workspace.warning:
            self.floating.set_status(self.workspace.warning, error=True, ttl_ms=4200)
        QTimer.singleShot(4_000, self._maybe_show_welcome_tip)

    def _create_tray_icon(self) -> QSystemTrayIcon:
        tray = QSystemTrayIcon(self)
        icon = self.app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        tray.setIcon(icon)
        tray.setToolTip("DDL Guardian")

        menu = QMenu()
        show_action = QAction("展开/小球", self)
        show_action.triggered.connect(self.toggle_panel_state)
        hide_action = QAction("显示/隐藏", self)
        hide_action.triggered.connect(self.toggle_float)
        mode_action = QAction("切换视图", self)
        mode_action.triggered.connect(self.toggle_mode)
        strategy_action = QAction("规划建议", self)
        strategy_action.triggered.connect(self.generate_strategy)
        license_action = QAction("授权管理", self)
        license_action.triggered.connect(self.show_license_dialog)
        quit_action = QAction("退出", self)
        quit_action.triggered.connect(self.quit)

        menu.addAction(show_action)
        menu.addAction(hide_action)
        menu.addAction(mode_action)
        menu.addAction(strategy_action)
        menu.addAction(license_action)
        menu.addSeparator()
        menu.addAction(quit_action)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        return tray

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_panel_state()

    def _register_hotkeys(self) -> None:
        try:
            import keyboard

            keyboard.add_hotkey(self.config.hotkey_toggle_topk, lambda: self.bridge.toggle_panel.emit())
            keyboard.add_hotkey(self.config.hotkey_toggle_float, lambda: self.bridge.toggle_float.emit())
            keyboard.add_hotkey(self.config.hotkey_quick_add, lambda: self.bridge.focus_add.emit())
            keyboard.add_hotkey(self.config.hotkey_quit, lambda: self.bridge.quit_app.emit())
        except Exception as exc:
            self.floating.set_status(f"快捷键不可用：{exc}", error=True, ttl_ms=3600)

    def _mark_activity(self) -> None:
        self._last_interaction_at = datetime.now()

    def _remember_position(self, x: int, y: int) -> None:
        self._pending_position = (x, y)

    def _check_idle_collapse(self) -> None:
        if self.floating.display_state != "panel":
            return
        if self.floating.should_suspend_idle_collapse():
            return
        if (datetime.now() - self._last_interaction_at).total_seconds() >= self.idle_ball_seconds:
            self.show_ball()

    def toggle_panel_state(self) -> None:
        if self.floating.display_state == "ball":
            self.show_panel()
        else:
            self.show_ball()

    def show_ball(self) -> None:
        self.floating.collapse_to_ball()

    def show_panel(self) -> None:
        if self.floating.display_state == "ball":
            self.floating.expand_from_ball()
        else:
            self.floating.set_display_state("panel")
        self.floating.raise_()
        self.floating.activateWindow()
        self.refresh_current_mode()
        if self.floating.content_mode == "review":
            self._maybe_show_review_tip()
        self._mark_activity()

    def toggle_float(self) -> None:
        if self.floating.isVisible():
            self.floating.hide()
            return
        self.floating.show()
        self.floating.raise_()
        self.floating.activateWindow()
        self.refresh_current_mode()

    def focus_add(self) -> None:
        self.show_panel()
        if self.floating.content_mode != "deadline":
            self.toggle_mode()
        self.floating.title_input.setFocus()

    def toggle_mode(self) -> None:
        current = self.floating.content_mode
        new_mode = "review" if current == "deadline" else "deadline"
        if new_mode == "review" and not self._ensure_feature("review", "打开复盘视图"):
            return
        self.floating.set_content_mode(new_mode)
        self.db.set_setting("last_mode", new_mode)
        self.refresh_current_mode()
        if new_mode == "review":
            self._maybe_show_review_tip()
        self._mark_activity()

    def open_settings(self) -> None:
        self.floating.set_content_mode("settings")
        self.refresh_settings()
        self.show_panel()
        self._mark_activity()

    def set_deadline_topk(self, value: int) -> None:
        self.deadline_top_k = max(1, int(value))
        self.db.set_setting("deadline_top_k", str(self.deadline_top_k))
        self.floating.set_deadline_topk(self.deadline_top_k)
        self.refresh_deadlines()

    def set_review_topk(self, value: int) -> None:
        self.review_top_k = max(1, int(value))
        self.db.set_setting("review_top_k", str(self.review_top_k))
        self.floating.set_review_topk(self.review_top_k)
        self.refresh_reviews()

    @staticmethod
    def _display_license_status(status: str) -> str:
        return {
            "active": "已激活",
            "trial": "试用中",
            "expired": "已过期",
            "invalid": "无效",
        }.get(status, status)

    @staticmethod
    def _display_license_edition(edition: str) -> str:
        return {
            "Trial": "试用版",
            "Invalid": "无效授权",
            "Pro": "专业版",
            "Standard": "标准版",
            "Enterprise": "企业版",
        }.get(edition, edition)

    @staticmethod
    def _describe_feature(feature_name: str) -> str:
        return {
            "core": "基础功能",
            "llm": "AI 功能",
            "review": "复盘功能",
        }.get(feature_name, feature_name)

    def _sync_onboarding_state(self) -> None:
        has_events = self.db.count_events() > 0
        completed = bool(self.db.get_setting("onboarding_completed"))
        if has_events and not completed:
            self.db.set_setting("onboarding_completed", "1")
            completed = True
        self.floating.set_onboarding_active(not completed and not has_events)

    def _complete_onboarding(self) -> None:
        if not self.db.get_setting("onboarding_completed"):
            self.db.set_setting("onboarding_completed", "1")
        self.floating.set_onboarding_active(False)

    @staticmethod
    def _format_local_error(action_name: str, exc: Exception, default_hint: str = "") -> str:
        detail = str(exc).strip() or type(exc).__name__
        lower = detail.lower()
        if isinstance(exc, PermissionError) or "permission denied" in lower or "拒绝访问" in detail:
            return f"{action_name}失败：权限不足。请关闭占用该目录的程序，或检查当前目录是否可写。"
        if isinstance(exc, FileNotFoundError) or "not found" in lower or "未找到" in detail:
            return f"{action_name}失败：未找到目标。可先同步工作区，或重新生成对应目录。"
        if "winerror 32" in lower or "used by another process" in lower or "being used by another process" in lower:
            return f"{action_name}失败：文件或目录正被其他程序占用。请关闭资源管理器、编辑器或同步工具后重试。"
        if "database is locked" in lower:
            return f"{action_name}失败：数据库正忙。请稍后重试；若反复出现，可先执行一次“立即备份”。"
        if "工作区之外" in detail or "outside artifact root" in lower:
            return f"{action_name}失败：目标不在当前工作区内。为避免误删，系统已阻止本次操作。"
        if "不是有效目录" in detail or "not a folder" in lower:
            return f"{action_name}失败：目标不是有效目录。请重新同步工作区后再试。"
        if default_hint:
            return f"{action_name}失败：{detail}。{default_hint}"
        return f"{action_name}失败：{detail}"

    def choose_workspace_root(self) -> None:
        if not self._ensure_write_access("修改工作区根目录"):
            return
        if not self._ensure_feature("core", "修改工作区根目录"):
            return
        chosen = QFileDialog.getExistingDirectory(
            self.floating,
            "选择工作区根目录",
            str(self.workspace.root_dir),
        )
        if not chosen:
            return
        try:
            new_root = Path(chosen)
            self.workspace.set_root_dir(new_root)
            self.workspace_root = new_root
            self.db.set_setting("workspace_root", str(new_root))
            imported, refreshed = self._import_workspace_events(show_status=False)
            self.floating.set_workspace_label(str(new_root))
            suffix = f" | 导入 {imported}，刷新 {refreshed}" if (imported or refreshed) else ""
            self.floating.set_status(f"工作区根目录：{new_root}{suffix}", ttl_ms=2600)
            self._sync_onboarding_state()
            self.refresh_all()
        except Exception as exc:
            self.floating.set_status(
                self._format_local_error("更新工作区根目录", exc, "请确认目录存在且当前账户有写入权限。"),
                error=True,
                ttl_ms=4200,
            )

    def refresh_all(self) -> None:
        self.refresh_deadlines()
        self.refresh_reviews()
        self.refresh_settings()
        self._refresh_usage_stats()

    def refresh_current_mode(self) -> None:
        self.refresh_deadlines()
        if self.floating.content_mode == "review":
            self.refresh_reviews()
        elif self.floating.content_mode == "settings":
            self.refresh_settings()
        self._refresh_usage_stats()

    def refresh_deadlines(self) -> None:
        open_events = self.db.list_upcoming(limit=self.deadline_top_k)
        done_events = self.db.list_recent_done(limit=self.config.done_k)
        total_open = self.db.count_open_events()
        self.floating.populate_deadlines(open_events, done_events, total_open)

    def refresh_reviews(self) -> None:
        entries = self.db.list_review_entries(limit=self.review_top_k)
        total_count = self.db.count_review_entries()
        self.floating.populate_reviews(entries, total_count)

    def refresh_settings(self) -> None:
        runtime = self.license_service.get_runtime_state()
        feature_text = "、".join(
            self._describe_feature(flag) for flag in sorted(runtime.feature_flags)
        ) if runtime.feature_flags else "--"
        expires = runtime.expires_at.isoformat(sep=" ", timespec="minutes") if runtime.expires_at else "--"
        status_text = (
            f"状态：{self._display_license_status(runtime.status)}\n"
            f"版本：{self._display_license_edition(runtime.edition)}\n"
            f"到期：{expires}\n"
            f"{runtime.message}"
        )
        self.floating.set_workspace_label(str(self.workspace_root))
        self.floating.set_license_snapshot(
            status_text=status_text,
            device_id=self.license_service.device_id,
            feature_text=feature_text,
            license_code=self.license_service.saved_license_code(),
        )
        key_prefix = self.config.dmx_api_key[:6] if self.config.dmx_api_key else ""
        self.floating.settings_page.set_ai_key_status(key_prefix)
        self.floating.settings_page.set_current_theme(self._theme_pref)

    def add_event_from_input(self, title: str, due_text: str) -> None:
        if not self._ensure_write_access("添加截止事项"):
            return
        if not self._ensure_feature("core", "添加截止事项"):
            return
        if not title:
            self.floating.set_status("请输入事件名称", error=True)
            return

        try:
            due_at = parse_due_text(due_text)
        except ValueError as exc:
            self.floating.set_status(str(exc), error=True, ttl_ms=3200)
            return

        if due_at <= datetime.now():
            self.floating.set_status("截止时间需要晚于当前时间", error=True)
            return

        def task() -> dict[str, Any]:
            groups = [g.name for g in self.db.list_groups()]
            group_name = self.grouping.infer_group(title, "", groups, due_at=due_at)
            group_id = self.db.get_or_create_group(group_name)
            event_id = self.db.add_event(
                title=title,
                description="",
                due_at=due_at,
                priority=3,
                group_id=group_id,
                folder_path=None,
            )
            folder_path = self.workspace.create_event_folder(
                event_id=event_id,
                group_name=group_name,
                event_title=title,
                due_at=due_at,
            )
            self.db.update_folder_path(event_id, str(folder_path))
            return {"event_id": event_id, "title": title, "group_name": group_name}

        def on_success(result: dict[str, Any]) -> None:
            self.floating.cancel_edit_mode()
            self.floating.title_input.clear()
            self.floating.ddl_input.clear()
            self._complete_onboarding()
            notice = self.workspace.last_notice
            self.floating.set_status(
                notice if notice else f"已添加到「{result['group_name']}」：{result['title']}",
                error=False,
                ttl_ms=2200,
            )
            self.refresh_deadlines()
            self._trigger_group_sync()

        self._run_async("添加事件", task, on_success, steps=["正在解析", "AI 归类中", "正在保存"])

    def update_event_from_input(self, event_id: int, title: str, due_text: str) -> None:
        if not self._ensure_write_access("编辑截止事项"):
            return
        if not self._ensure_feature("core", "编辑截止事项"):
            return
        event = self.db.get_event(event_id)
        if not event:
            self.floating.set_status("未找到该事件", error=True)
            return

        clean_title = title.strip()
        if not clean_title:
            self.floating.set_status("请输入事件名称", error=True)
            return

        try:
            due_at = parse_due_text(due_text) if due_text.strip() else event.due_at
        except ValueError as exc:
            self.floating.set_status(str(exc), error=True, ttl_ms=3200)
            return

        if due_at <= datetime.now():
            self.floating.set_status("截止时间需要晚于当前时间", error=True)
            return

        def task() -> dict[str, Any]:
            groups = [g.name for g in self.db.list_groups()]
            group_name = self.grouping.infer_group(clean_title, event.description, groups, due_at=due_at)
            group_id = self.db.get_or_create_group(group_name)
            self.db.update_event_core(event_id, clean_title, due_at, group_id)
            folder = self.workspace.sync_event_folder(
                current_folder_path=event.folder_path,
                event_id=event_id,
                group_name=group_name,
                event_title=clean_title,
                due_at=due_at,
                status=event.status,
                event_description=event.description,
            )
            self.db.update_folder_path(event_id, str(folder))
            return {"title": clean_title, "group_name": group_name}

        def on_success(result: dict[str, Any]) -> None:
            self.floating.cancel_edit_mode()
            notice = self.workspace.last_notice
            self.floating.set_status(
                notice if notice else f"已更新并归入「{result['group_name']}」：{result['title']}",
                error=False,
                ttl_ms=2400,
            )
            self.refresh_deadlines()

        self._run_async("更新事件", task, on_success)

    def open_event_folder(self, event_id: int) -> None:
        event = self.db.get_event(event_id)
        if not event or not event.folder_path:
            self.floating.set_status("该事件尚未关联目录", error=True, ttl_ms=2200)
            return
        try:
            self.workspace.open_folder(event.folder_path)
        except Exception as exc:
            self.floating.set_status(
                self._format_local_error("打开目录", exc, "可先同步工作区，或重新创建该事件目录。"),
                error=True,
                ttl_ms=3600,
            )
            return
        self.floating.set_status(f"已打开目录：#{event_id}", ttl_ms=1400)

    def delete_event(self, event_id: int) -> None:
        if not self._ensure_write_access("删除截止事项"):
            return
        if not self._ensure_feature("core", "删除截止事项"):
            return
        event = self.db.get_event(event_id)
        if not event:
            self.floating.set_status("未找到该事件", error=True, ttl_ms=1800)
            return
        if event.folder_path:
            try:
                self.workspace.delete_event_folder(event.folder_path)
            except Exception as exc:
                self.floating.set_status(
                    self._format_local_error("删除目录", exc, "如目录正被占用，请关闭相关窗口后重试。"),
                    error=True,
                    ttl_ms=4200,
                )
                return
        self.db.delete_event(event_id)
        self.floating.cancel_edit_mode()
        self.floating.set_status(f"已删除事件 #{event_id}", ttl_ms=1500)
        self.refresh_deadlines()

    def mark_done(self, event_id: int) -> None:
        if not self._ensure_write_access("将截止事项标记为完成"):
            return
        if not self._ensure_feature("core", "将截止事项标记为完成"):
            return
        event = self.db.get_event(event_id)
        self.db.mark_done(event_id)
        if event and event.folder_path:
            try:
                marked_path = self.workspace.mark_done(event.folder_path)
                if marked_path is not None:
                    self.db.update_folder_path(event_id, str(marked_path))
            except Exception as exc:
                self.floating.set_status(
                    self._format_local_error("同步完成目录", exc, "任务状态已保存，目录稍后仍可手动整理。"),
                    error=True,
                    ttl_ms=3600,
                )
        title = event.title if event else f"#{event_id}"
        self.floating.show_done_feedback(event_id, title)
        self.refresh_deadlines()

    def sync_groups(self) -> None:
        if not self._ensure_write_access("重新归类事件"):
            return
        if not self._ensure_feature("llm", "重新归类事件"):
            return
        self._trigger_group_sync()

    def _trigger_group_sync(self) -> None:
        all_open = self.db.list_all_open()
        if len(all_open) < 2:
            self.floating.set_status("至少需要 2 个未完成事件才能重新归类", ttl_ms=1800)
            return

        def task() -> int:
            groups = [g.name for g in self.db.list_groups()]
            assignments = self.grouping.reclassify_batch(all_open, groups)
            changed = 0
            for event in all_open:
                name = assignments.get(event.id)
                if not name:
                    continue
                group_id = self.db.get_or_create_group(name)
                if event.group_id != group_id:
                    self.db.update_event_group(event.id, group_id)
                    folder = self.workspace.sync_event_folder(
                        current_folder_path=event.folder_path,
                        event_id=event.id,
                        group_name=name,
                        event_title=event.title,
                        due_at=event.due_at,
                        status=event.status,
                        event_description=event.description,
                    )
                    self.db.update_folder_path(event.id, str(folder))
                    changed += 1
            return changed

        def on_success(changed: int) -> None:
            notice = self.workspace.last_notice
            if notice:
                self.floating.set_status(notice, ttl_ms=2600)
            elif changed > 0:
                self.floating.set_status(f"已更新 {changed} 个事件的分组", ttl_ms=1800)
            else:
                self.floating.set_status("当前分组已经一致", ttl_ms=1600)
            self.refresh_deadlines()

        self._run_async("重新归类", task, on_success, steps=["AI 分析中", "正在重新归类"])

    def generate_strategy(self) -> None:
        if not self._ensure_write_access("生成规划建议"):
            return
        if not self._ensure_feature("llm", "生成规划建议"):
            return
        events = self.db.list_upcoming(limit=max(12, self.deadline_top_k))
        current_hash = self._compute_events_hash(events)

        # P3-03: serve from cache if events unchanged and cache is < 4 hours old
        cached_text = self.db.get_setting("plan_cache_text")
        cached_at_str = self.db.get_setting("plan_cache_at")
        cached_hash = self.db.get_setting("plan_cache_hash")
        if cached_text and cached_at_str and cached_hash == current_hash:
            try:
                cached_at = datetime.fromisoformat(cached_at_str)
                age_hours = (datetime.now() - cached_at).total_seconds() / 3600
                if age_hours < 4:
                    self.floating.set_deadline_insight(cached_text, generated_at=cached_at)
                    if self.floating.content_mode != "deadline":
                        self.floating.set_content_mode("deadline")
                        self.db.set_setting("last_mode", "deadline")
                    self.show_panel()
                    age_min = int(age_hours * 60)
                    self.floating.set_status(f"显示缓存建议（{age_min} 分钟前生成）", ttl_ms=2_200)
                    return
            except Exception:
                pass  # bad cache → fall through to LLM

        def task() -> str:
            return self.strategy.recommend(events)

        def on_success(text: str) -> None:
            now = datetime.now()
            self.floating.set_deadline_insight(text, generated_at=now)
            # Persist cache
            self.db.set_setting("plan_cache_text", text)
            self.db.set_setting("plan_cache_at", now.isoformat(timespec="seconds"))
            self.db.set_setting("plan_cache_hash", current_hash)
            if self.floating.content_mode != "deadline":
                self.floating.set_content_mode("deadline")
                self.db.set_setting("last_mode", "deadline")
            self.show_panel()

        self._run_async("生成规划建议", task, on_success, steps=["AI 规划中"])

    def save_review_entry(
        self,
        entry_id: int,
        review_date_text: str,
        done_today: str,
        plan_tomorrow: str,
        ideas: str,
        status_color: str,
    ) -> None:
        if not self._ensure_write_access("保存复盘记录"):
            return
        if not self._ensure_feature("review", "保存复盘记录"):
            return
        try:
            review_day = date.fromisoformat(review_date_text)
        except ValueError:
            self.floating.set_status("复盘日期无效", error=True, ttl_ms=2200)
            return

        summary_line = self.reviews.build_summary_line(done_today, plan_tomorrow, ideas)
        saved_id = self.db.save_review_entry(
            entry_id=entry_id,
            review_date=review_day,
            done_today=done_today,
            plan_tomorrow=plan_tomorrow,
            ideas=ideas,
            status_color=status_color,
            summary_line=summary_line,
        )
        self.floating.set_status(f"复盘已保存：{review_day.isoformat()}", ttl_ms=1600)
        self.refresh_reviews()

    def delete_review_entry(self, entry_id: int) -> None:
        if not self._ensure_write_access("删除复盘记录"):
            return
        if not self._ensure_feature("review", "删除复盘记录"):
            return
        self.db.delete_review_entry(entry_id)
        self.floating.close_review_editor()
        self.floating.set_status(f"已删除复盘 #{entry_id}", ttl_ms=1500)
        self.refresh_reviews()

    def toggle_review_flag(self, entry_id: int) -> None:
        if not self._ensure_write_access("修改复盘标记"):
            return
        if not self._ensure_feature("review", "修改复盘标记"):
            return
        entry = self.db.get_review_entry(entry_id)
        if entry is None:
            self.floating.set_status("未找到该复盘", error=True, ttl_ms=1800)
            return
        new_color = "red" if entry.status_color == "blue" else "blue"
        self.db.set_review_color(entry_id, new_color)
        self.floating.set_status(
            f"复盘标记：{'重点' if new_color == 'red' else '普通'}",
            ttl_ms=1300,
        )
        self.refresh_reviews()

    def generate_review_summaries(self) -> None:
        if not self._ensure_write_access("总结复盘记录"):
            return
        if not self._ensure_feature("review", "总结复盘记录"):
            return
        if not self._ensure_feature("llm", "总结复盘记录"):
            return
        entries = self.db.list_review_entries(limit=self.review_top_k)
        if not entries:
            self.floating.set_status("暂无可总结的复盘记录", ttl_ms=1800)
            return

        def task() -> dict[int, str]:
            return self.reviews.summarize_entries(entries)

        def on_success(summaries: dict[int, str]) -> None:
            now = datetime.now()
            for entry_id, summary_line in summaries.items():
                self.db.set_review_summary(entry_id, summary_line, now)
            self.refresh_reviews()
            self.floating.set_review_insight(f"已更新 {len(summaries)} 条复盘摘要。")

        self._run_async("总结复盘", task, on_success, steps=["AI 总结中"])

    def _import_workspace_events(self, show_status: bool = False) -> tuple[int, int]:
        imported = 0
        refreshed = 0
        for folder_event in self.workspace.scan_event_folders():
            group_id = self.db.get_or_create_group(folder_event.group_name)
            _, created = self.db.import_event(
                title=folder_event.title,
                due_at=folder_event.due_at,
                status=folder_event.status,
                group_id=group_id,
                folder_path=str(folder_event.folder_path),
                preferred_id=folder_event.event_id,
            )
            if created:
                imported += 1
            else:
                refreshed += 1
        if show_status and (imported or refreshed):
            self.floating.set_status(
                f"工作区已同步：导入 {imported}，刷新 {refreshed}",
                ttl_ms=2600,
            )
        return imported, refreshed

    def show_license_dialog(self) -> None:
        self.open_settings()
        runtime = self.license_service.get_runtime_state()
        dialog = LicenseDialog(runtime, self.floating)
        dialog.set_license_code(self.license_service.saved_license_code())
        dialog.paste_btn.clicked.connect(lambda: self._paste_license_code_into(dialog.license_code_input))
        dialog.activate_btn.clicked.connect(lambda: self._activate_license(dialog))
        dialog.refresh_btn.clicked.connect(lambda: self._refresh_license(dialog))
        dialog.exec()

    def show_license_onboarding(self) -> None:
        self.open_settings()
        self.floating.set_status("激活授权后即可解锁商业版功能。", ttl_ms=3600)
        self.show_license_dialog()

    def activate_from_settings(self) -> None:
        code = self.floating.settings_license_code_input.text()
        self._run_license_action(
            "激活授权",
            lambda: self.license_service.activate(code),
            append_to_settings=True,
        )

    def refresh_from_settings(self) -> None:
        self._run_license_action(
            "刷新授权",
            self.license_service.refresh,
            append_to_settings=True,
        )

    def _activate_license(self, dialog: LicenseDialog) -> None:
        code = dialog.license_code_input.text()
        self._run_license_action(
            "激活授权",
            lambda: self.license_service.activate(code),
            dialog=dialog,
            append_to_settings=True,
        )

    def _refresh_license(self, dialog: LicenseDialog) -> None:
        self._run_license_action(
            "刷新授权",
            self.license_service.refresh,
            dialog=dialog,
            append_to_settings=True,
        )

    def _run_license_action(
        self,
        label: str,
        task: Callable[[], Any],
        dialog: LicenseDialog | None = None,
        append_to_settings: bool = False,
    ) -> None:
        self._run_async(
            label,
            task,
            lambda result: self._apply_license_result(
                result,
                dialog=dialog,
                append_to_settings=append_to_settings,
            ),
            steps=["正在连接授权服务器", "正在校验授权"],
        )

    def _apply_license_result(
        self,
        result,
        dialog: LicenseDialog | None = None,
        append_to_settings: bool = False,
    ) -> None:
        if dialog is not None:
            dialog.append_log(result.message)
            dialog.set_runtime(result.runtime)
        if append_to_settings:
            self.floating.append_license_log(result.message)
        self._apply_license_status()
        self.refresh_settings()
        self.floating.set_status(
            result.message,
            error=not result.ok,
            ttl_ms=3200 if not result.ok else 2200,
        )

    def _apply_license_status(self) -> None:
        runtime = self.license_service.get_runtime_state()
        self.tray.setToolTip(f"DDL Guardian | {runtime.message}")
        self.refresh_settings()
        if runtime.status == "trial":
            self.floating.set_status(runtime.message, ttl_ms=2200)
        elif runtime.status in {"expired", "invalid"}:
            self.floating.set_status(runtime.message, error=True, ttl_ms=3600)

    def _ensure_write_access(self, action_name: str) -> bool:
        runtime = self.license_service.get_runtime_state()
        if runtime.is_writable:
            return True
        self.floating.set_status(f"需要有效授权后才可{action_name}", error=True, ttl_ms=2600)
        QTimer.singleShot(0, self.show_license_dialog)
        return False

    def _ensure_feature(self, feature_name: str, action_name: str) -> bool:
        if self.license_service.has_feature(feature_name):
            return True
        self.floating.set_status(
            f"当前授权不包含「{self._describe_feature(feature_name)}」，暂不可{action_name}",
            error=True,
            ttl_ms=3200,
        )
        QTimer.singleShot(0, self.show_license_dialog)
        return False

    def _should_guide_license(self) -> bool:
        return self.license_service.should_prompt_activation()

    def _run_async(
        self,
        label: str,
        task: Callable[[], Any],
        on_success: Callable[[Any], None],
        steps: list[str] | None = None,
    ) -> bool:
        if self._active_future and not self._active_future.done():
            self.floating.set_status("已有网络任务正在进行，请稍候", error=True, ttl_ms=1500)
            return False

        self._active_label = label
        self._active_success_cb = on_success
        self._active_future = self._executor.submit(task)
        self.floating.start_loading(label, steps=steps)
        self._future_poll_timer.start()
        return True

    def _poll_active_future(self) -> None:
        if not self._active_future:
            self._future_poll_timer.stop()
            return
        if not self._active_future.done():
            return

        self._future_poll_timer.stop()
        self.floating.stop_loading()
        future = self._active_future
        success_cb = self._active_success_cb
        label = self._active_label

        self._active_future = None
        self._active_success_cb = None
        self._active_label = ""

        try:
            result = future.result()
        except Exception as exc:
            self.floating.set_status(
                self._format_network_error(label, exc),
                error=True,
                ttl_ms=6800,
            )
            self._refresh_usage_stats()
            return

        if success_cb:
            success_cb(result)
        self._refresh_usage_stats()

    @staticmethod
    def _format_network_error(label: str, exc: Exception) -> str:
        if isinstance(exc, (GroupingLLMRequiredError, StrategyLLMRequiredError, ReviewLLMRequiredError)):
            detail = str(exc)
        else:
            detail = f"{type(exc).__name__}: {exc}"

        # Map structured error codes (set by LLMClient) to friendly Chinese hints
        _HINTS: dict[str, str] = {
            "DMX_AUTH": "API Key 无效，请在设置中重新填写",
            "DMX_TIMEOUT": "AI 服务超时，请检查网络后重试",
            "DMX_RATE_LIMIT": "AI 请求过频，请稍候片刻再试",
            "DMX_NETWORK": "网络连接失败，请检查网络设置",
            "DMX_SERVER": "AI 服务端异常，请稍后重试",
        }
        for code, hint in _HINTS.items():
            if code in detail:
                return f"{label} 失败：{hint}"

        if "返回结果缺少" in detail or "未返回有效" in detail or "group_name 为空" in detail:
            return f"{label}失败：AI 返回结果异常，请稍后重试。"

        return f"{label}失败：{detail}。请检查 DMX_API_KEY / DMX_BASE_URL / 网络连接。"

    def _refresh_usage_stats(self) -> None:
        prompt_tokens, completion_tokens = self.llm.get_usage_stats()
        event_count = self.db.count_events()
        usage_pair = (prompt_tokens, completion_tokens)
        if usage_pair != self._last_persisted_usage:
            self.db.set_usage_totals(prompt_tokens, completion_tokens)
            self._last_persisted_usage = usage_pair
        total_cost = (
            (prompt_tokens / 1_000_000) * self.config.llm_input_price_per_m_tokens
            + (completion_tokens / 1_000_000) * self.config.llm_output_price_per_m_tokens
        )
        self.floating.set_stats(
            event_count=event_count,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_cost_usd=total_cost,
        )

    # ------------------------------------------------------------------
    # License auto-refresh (background, non-blocking)
    # ------------------------------------------------------------------

    def _auto_refresh_license(self) -> None:
        """Silently refresh the license token in a worker thread.

        Only runs if a token is already stored (i.e. the user has activated).
        On network failure the cached token continues to work; the next
        periodic tick (6 h) will retry automatically.
        """
        if not self.license_service.store.load_token():
            return  # trial or not activated — nothing to refresh
        if self._license_refresh_future and not self._license_refresh_future.done():
            return  # previous refresh still in progress

        self._license_refresh_future = self._executor.submit(self.license_service.refresh)
        self._license_refresh_poll_timer.start()

    def _poll_license_refresh(self) -> None:
        """Poll the background license-refresh future and apply result on the UI thread."""
        future = self._license_refresh_future
        if future is None or not future.done():
            return
        self._license_refresh_poll_timer.stop()
        self._license_refresh_future = None
        try:
            result = future.result()
            if result.ok:
                self._apply_license_status()
                self.refresh_settings()
            # On failure: silently keep the cached token; next timer tick will retry
        except Exception:
            pass

    # ------------------------------------------------------------------
    # P0-04 Onboarding welcome tip
    # ------------------------------------------------------------------

    def _maybe_show_welcome_tip(self) -> None:
        """Show a one-time hotkey/usage hint to first-time users (no events yet)."""
        if self.db.get_setting("onboarding_tip_shown"):
            return
        if self.db.count_events() > 0:
            # User already has data — skip tutorial, just mark done
            self.db.set_setting("onboarding_tip_shown", "1")
            return
        self.db.set_setting("onboarding_tip_shown", "1")
        quick_add = self.config.hotkey_quick_add
        toggle = self.config.hotkey_toggle_topk
        self.floating.set_status(
            f"欢迎！输入事件名 + 截止日期（例：3-20-14）点 + 即可添加  |  "
            f"快速添加 {quick_add}  展开/收起 {toggle}",
            error=False,
            ttl_ms=9_000,
        )

    def _maybe_show_review_tip(self) -> None:
        if self.db.get_setting("review_intro_shown"):
            return
        if self.db.count_review_entries() > 0:
            self.db.set_setting("review_intro_shown", "1")
            return
        self.db.set_setting("review_intro_shown", "1")
        self.floating.set_status(
            "复盘用来记录今日完成、明日计划和新想法。点击「新建」就能开始第一条记录。",
            ttl_ms=5_200,
        )

    def _fill_sample_deadline(self) -> None:
        sample_due = (datetime.now() + timedelta(days=3)).replace(minute=0, second=0, microsecond=0)
        if sample_due.hour < 9:
            sample_due = sample_due.replace(hour=14)
        title = "论文提交"
        due_text = sample_due.strftime("%y-%m-%d-%H")
        self.show_panel()
        if self.floating.content_mode != "deadline":
            self.floating.set_content_mode("deadline")
            self.db.set_setting("last_mode", "deadline")
        self.floating.populate_deadline_example(title, due_text)
        self.floating.set_status("示例已填入，你可以直接点“+”体验一次完整流程。", ttl_ms=3_600)

    def _paste_license_code_into(self, target_input) -> None:
        value = self.app.clipboard().text().strip()
        if not value:
            self.floating.set_status("剪贴板里没有可用的授权码", error=True, ttl_ms=2_200)
            return
        target_input.setText(value)
        self.floating.set_status("授权码已从剪贴板粘贴", ttl_ms=2_000)

    def _paste_license_code_to_settings(self) -> None:
        self._paste_license_code_into(self.floating.settings_license_code_input)

    # ------------------------------------------------------------------
    # P1-06  Undo mark-done
    # ------------------------------------------------------------------

    def _undo_mark_done(self, event_id: int) -> None:
        self.db.reopen_event(event_id)
        self.floating.set_status("已撤销，事件已重新打开", ttl_ms=2000)
        self.refresh_deadlines()

    # ------------------------------------------------------------------
    # P1-09 / P1-10  Settings actions
    # ------------------------------------------------------------------

    def _test_llm_connection(self) -> None:
        import time

        def task() -> str:
            t0 = time.monotonic()
            result = self.llm.chat_json('Reply with {"ok":true}', "ping")
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            if result:
                return f"正常（{elapsed_ms} ms）"
            return f"失败：{self.llm.last_error or '无响应'}"

        def on_success(msg: str) -> None:
            ok = msg.startswith("正常")
            self.floating.set_status(
                f"AI 连接：{msg}",
                error=not ok,
                ttl_ms=4_000,
            )

        self._run_async("测试连接", task, on_success)

    def _backup_database_now(self) -> None:
        try:
            bak = self.db.backup_now()
            self.floating.set_status(f"备份已保存：{bak.name}", ttl_ms=3_000)
        except Exception as exc:
            self.floating.set_status(
                self._format_local_error("执行备份", exc, "建议确认磁盘空间充足后再试。"),
                error=True,
                ttl_ms=4_000,
            )

    def _open_backup_dir(self) -> None:
        import subprocess

        try:
            subprocess.Popen(["explorer", str(self.db.backup_dir())])
        except Exception as exc:
            self.floating.set_status(
                self._format_local_error("打开备份目录", exc, "可稍后在文件资源管理器中手动打开。"),
                error=True,
                ttl_ms=3_600,
            )

    def _copy_device_id(self) -> None:
        self.app.clipboard().setText(self.license_service.device_id)
        self.floating.set_status("设备 ID 已复制到剪贴板", ttl_ms=2_000)

    def _purge_soft_deleted_events(self) -> None:
        try:
            count = self.db.purge_soft_deleted(days_old=30)
            self.floating.set_status(
                f"清理完成：永久删除 {count} 条记录" if count else "无超过 30 天的已删除记录",
                ttl_ms=3_000,
            )
        except Exception as exc:
            self.floating.set_status(
                self._format_local_error("清理已删除记录", exc, "可先执行一次备份后再重试。"),
                error=True,
                ttl_ms=4_000,
            )

    # ------------------------------------------------------------------
    # P2-03  Review suggestions from today's completed events
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # P3-01  Theme management
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_theme(pref: str) -> str:
        """Resolve a preference string to an actual theme name."""
        if pref == "light":
            return "light"
        if pref == "dark":
            return "dark"
        return detect_system_theme()  # "system" → read registry

    def _on_theme_changed(self, index: int) -> None:
        pref = {0: "system", 1: "dark", 2: "light"}.get(index, "system")
        self._theme_pref = pref
        self.db.set_setting("theme_preference", pref)
        if pref == "system":
            self._theme_poll_timer.start()
        else:
            self._theme_poll_timer.stop()
        theme = self._resolve_theme(pref)
        if theme != self._current_theme:
            self._current_theme = theme
            self.floating.apply_theme(theme)

    def _check_system_theme(self) -> None:
        """Called every 30 s when pref == 'system'; switches theme if OS changed."""
        if self._theme_pref != "system":
            return
        theme = detect_system_theme()
        if theme != self._current_theme:
            self._current_theme = theme
            self.floating.apply_theme(theme)

    # ------------------------------------------------------------------
    # P3-03  Plan cache helper
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_events_hash(events: list) -> str:
        """Return a short hash of the event list for cache invalidation."""
        import hashlib

        content = "|".join(
            f"{e.id}:{e.title}:{e.group_name}:{e.priority}:{e.status}:{e.due_at.isoformat()}"
            for e in events
        )
        return hashlib.md5(content.encode()).hexdigest()[:12]

    def _populate_review_suggestions(self) -> None:
        if not self._ensure_feature("review", "打开复盘编辑器"):
            return
        done_today = self.db.list_done_today()
        upcoming = self.db.list_upcoming(limit=5)

        done_text = ""
        if done_today:
            done_text = "\n".join(f"- {e.title}" for e in done_today)

        plan_text = ""
        if upcoming:
            now = datetime.now()
            parts = []
            for e in upcoming[:5]:
                days = max(0, int((e.due_at - now).total_seconds() // 86400))
                suffix = f"（{days} 天后）" if days > 0 else "（今天）"
                parts.append(f"- {e.title}{suffix}")
            plan_text = "\n".join(parts)

        self.floating.populate_review_editor_with_suggestions(done_text, plan_text)

    def quit(self) -> None:
        try:
            import keyboard

            keyboard.unhook_all_hotkeys()
        except Exception:
            pass

        try:
            self._executor.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass

        try:
            prompt_tokens, completion_tokens = self.llm.get_usage_stats()
            self.db.set_usage_totals(prompt_tokens, completion_tokens)
        except Exception:
            pass

        if self._pending_position is not None:
            self.db.set_setting("window_x", str(self._pending_position[0]))
            self.db.set_setting("window_y", str(self._pending_position[1]))
        persisted_mode = self.floating.content_mode if self.floating.content_mode in {"deadline", "review"} else "deadline"
        self.db.set_setting("last_mode", persisted_mode)
        self.db.set_setting("deadline_top_k", str(self.deadline_top_k))
        self.db.set_setting("review_top_k", str(self.review_top_k))
        self.db.set_setting("idle_ball_seconds", str(self.idle_ball_seconds))

        self.tray.hide()
        self.app.quit()
