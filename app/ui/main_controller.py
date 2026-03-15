from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date, datetime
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

        self.floating = FloatingWidget(deadline_top_k=self.deadline_top_k, review_top_k=self.review_top_k)
        self.floating.move(self.last_x, self.last_y)
        self.floating.set_content_mode("review" if self.last_mode == "review" else "deadline")
        self.floating.set_workspace_label(str(self.workspace_root))
        self.floating.add_requested.connect(self.add_event_from_input)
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
        self.floating.settings_license_activate_btn.clicked.connect(self.activate_from_settings)
        self.floating.settings_license_refresh_btn.clicked.connect(self.refresh_from_settings)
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

        self._import_workspace_events(show_status=False)
        self.refresh_all()
        self.show_panel()
        self.floating.show()
        self._apply_license_status()
        if self._should_guide_license():
            QTimer.singleShot(0, self.show_license_onboarding)
        if self.workspace.warning:
            self.floating.set_status(self.workspace.warning, error=True, ttl_ms=4200)

    def _create_tray_icon(self) -> QSystemTrayIcon:
        tray = QSystemTrayIcon(self)
        icon = self.app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        tray.setIcon(icon)
        tray.setToolTip("DDL Guardian")

        menu = QMenu()
        show_action = QAction("Ball/Panel", self)
        show_action.triggered.connect(self.toggle_panel_state)
        hide_action = QAction("Show/Hide", self)
        hide_action.triggered.connect(self.toggle_float)
        mode_action = QAction("Switch Mode", self)
        mode_action.triggered.connect(self.toggle_mode)
        strategy_action = QAction("Plan", self)
        strategy_action.triggered.connect(self.generate_strategy)
        license_action = QAction("License", self)
        license_action.triggered.connect(self.show_license_dialog)
        quit_action = QAction("Quit", self)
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
            self.floating.set_status(f"Hotkeys unavailable: {exc}", error=True, ttl_ms=3600)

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
        if new_mode == "review" and not self._ensure_feature("review", "open review mode"):
            return
        self.floating.set_content_mode(new_mode)
        self.db.set_setting("last_mode", new_mode)
        self.refresh_current_mode()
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

    def choose_workspace_root(self) -> None:
        if not self._ensure_write_access("change workspace root"):
            return
        if not self._ensure_feature("core", "change workspace root"):
            return
        chosen = QFileDialog.getExistingDirectory(
            self.floating,
            "Choose Workspace Root",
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
            suffix = f" | imported {imported}, refreshed {refreshed}" if (imported or refreshed) else ""
            self.floating.set_status(f"Workspace root: {new_root}{suffix}", ttl_ms=2600)
            self.refresh_all()
        except Exception as exc:
            self.floating.set_status(f"Workspace root update failed: {exc}", error=True, ttl_ms=4200)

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
        feature_text = ", ".join(sorted(runtime.feature_flags)) if runtime.feature_flags else "--"
        expires = runtime.expires_at.isoformat(sep=" ", timespec="minutes") if runtime.expires_at else "--"
        status_text = (
            f"Status: {runtime.status}\n"
            f"Edition: {runtime.edition}\n"
            f"Expires: {expires}\n"
            f"{runtime.message}"
        )
        self.floating.set_workspace_label(str(self.workspace_root))
        self.floating.set_license_snapshot(
            status_text=status_text,
            device_id=self.license_service.device_id,
            feature_text=feature_text,
            license_code=self.license_service.saved_license_code(),
        )

    def add_event_from_input(self, title: str, due_text: str) -> None:
        if not self._ensure_write_access("add deadlines"):
            return
        if not self._ensure_feature("core", "add deadlines"):
            return
        if not title:
            self.floating.set_status("Title required", error=True)
            return

        try:
            due_at = parse_due_text(due_text)
        except ValueError as exc:
            self.floating.set_status(str(exc), error=True, ttl_ms=3200)
            return

        if due_at <= datetime.now():
            self.floating.set_status("DDL should be in the future", error=True)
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
            return {"event_id": event_id, "title": title}

        def on_success(result: dict[str, Any]) -> None:
            self.floating.cancel_edit_mode()
            self.floating.title_input.clear()
            self.floating.ddl_input.clear()
            notice = self.workspace.last_notice
            self.floating.set_status(
                notice if notice else f"Added: {result['title']}",
                error=False,
                ttl_ms=2200,
            )
            self.refresh_deadlines()
            self._trigger_group_sync()

        self._run_async("LLM classify", task, on_success)

    def update_event_from_input(self, event_id: int, title: str, due_text: str) -> None:
        if not self._ensure_write_access("edit deadlines"):
            return
        if not self._ensure_feature("core", "edit deadlines"):
            return
        event = self.db.get_event(event_id)
        if not event:
            self.floating.set_status("Event not found", error=True)
            return

        clean_title = title.strip()
        if not clean_title:
            self.floating.set_status("Title required", error=True)
            return

        try:
            due_at = parse_due_text(due_text) if due_text.strip() else event.due_at
        except ValueError as exc:
            self.floating.set_status(str(exc), error=True, ttl_ms=3200)
            return

        if due_at <= datetime.now():
            self.floating.set_status("DDL should be in the future", error=True)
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
            return {"title": clean_title}

        def on_success(result: dict[str, Any]) -> None:
            self.floating.cancel_edit_mode()
            notice = self.workspace.last_notice
            self.floating.set_status(
                notice if notice else f"Updated: {result['title']}",
                error=False,
                ttl_ms=2400,
            )
            self.refresh_deadlines()

        self._run_async("LLM update", task, on_success)

    def open_event_folder(self, event_id: int) -> None:
        event = self.db.get_event(event_id)
        if not event or not event.folder_path:
            self.floating.set_status("Folder not set for this event", error=True, ttl_ms=2200)
            return
        try:
            self.workspace.open_folder(event.folder_path)
        except Exception as exc:
            self.floating.set_status(f"Open folder failed: {exc}", error=True, ttl_ms=3600)
            return
        self.floating.set_status(f"Folder opened: #{event_id}", ttl_ms=1400)

    def delete_event(self, event_id: int) -> None:
        if not self._ensure_write_access("delete deadlines"):
            return
        if not self._ensure_feature("core", "delete deadlines"):
            return
        event = self.db.get_event(event_id)
        if not event:
            self.floating.set_status("Event not found", error=True, ttl_ms=1800)
            return
        if event.folder_path:
            try:
                self.workspace.delete_event_folder(event.folder_path)
            except Exception as exc:
                self.floating.set_status(f"Delete folder failed: {exc}", error=True, ttl_ms=4200)
                return
        self.db.delete_event(event_id)
        self.floating.cancel_edit_mode()
        self.floating.set_status(f"Deleted #{event_id}", ttl_ms=1500)
        self.refresh_deadlines()

    def mark_done(self, event_id: int) -> None:
        if not self._ensure_write_access("mark deadlines done"):
            return
        if not self._ensure_feature("core", "mark deadlines done"):
            return
        event = self.db.get_event(event_id)
        self.db.mark_done(event_id)
        if event and event.folder_path:
            try:
                marked_path = self.workspace.mark_done(event.folder_path)
                if marked_path is not None:
                    self.db.update_folder_path(event_id, str(marked_path))
            except Exception as exc:
                self.floating.set_status(f"Folder mark failed: {exc}", error=True, ttl_ms=3600)
        self.floating.set_status(self.workspace.last_notice or f"Done #{event_id}", ttl_ms=1800)
        self.refresh_deadlines()

    def sync_groups(self) -> None:
        if not self._ensure_write_access("run regroup"):
            return
        if not self._ensure_feature("llm", "run regroup"):
            return
        self._trigger_group_sync()

    def _trigger_group_sync(self) -> None:
        all_open = self.db.list_all_open()
        if len(all_open) < 2:
            self.floating.set_status("Need at least 2 open events to regroup", ttl_ms=1800)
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
                self.floating.set_status(f"Regroup updated {changed} events", ttl_ms=1800)
            else:
                self.floating.set_status("Groups already aligned", ttl_ms=1600)
            self.refresh_deadlines()

        self._run_async("LLM regroup", task, on_success)

    def generate_strategy(self) -> None:
        if not self._ensure_write_access("generate strategy"):
            return
        if not self._ensure_feature("llm", "generate strategy"):
            return
        events = self.db.list_upcoming(limit=max(12, self.deadline_top_k))

        def task() -> str:
            return self.strategy.recommend(events)

        def on_success(text: str) -> None:
            self.floating.set_deadline_insight(text)
            if self.floating.content_mode != "deadline":
                self.floating.set_content_mode("deadline")
                self.db.set_setting("last_mode", "deadline")
            self.show_panel()

        self._run_async("LLM strategy", task, on_success)

    def save_review_entry(
        self,
        entry_id: int,
        review_date_text: str,
        done_today: str,
        plan_tomorrow: str,
        ideas: str,
        status_color: str,
    ) -> None:
        if not self._ensure_write_access("save review entries"):
            return
        if not self._ensure_feature("review", "save review entries"):
            return
        try:
            review_day = date.fromisoformat(review_date_text)
        except ValueError:
            self.floating.set_status("Invalid review date", error=True, ttl_ms=2200)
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
        self.floating.set_status(f"Review saved: {review_day.isoformat()}", ttl_ms=1600)
        self.refresh_reviews()

    def delete_review_entry(self, entry_id: int) -> None:
        if not self._ensure_write_access("delete review entries"):
            return
        if not self._ensure_feature("review", "delete review entries"):
            return
        self.db.delete_review_entry(entry_id)
        self.floating.close_review_editor()
        self.floating.set_status(f"Deleted review #{entry_id}", ttl_ms=1500)
        self.refresh_reviews()

    def toggle_review_flag(self, entry_id: int) -> None:
        if not self._ensure_write_access("edit review flags"):
            return
        if not self._ensure_feature("review", "edit review flags"):
            return
        entry = self.db.get_review_entry(entry_id)
        if entry is None:
            self.floating.set_status("Review not found", error=True, ttl_ms=1800)
            return
        new_color = "red" if entry.status_color == "blue" else "blue"
        self.db.set_review_color(entry_id, new_color)
        self.floating.set_status(f"Review flag: {new_color.upper()}", ttl_ms=1300)
        self.refresh_reviews()

    def generate_review_summaries(self) -> None:
        if not self._ensure_write_access("summarize review entries"):
            return
        if not self._ensure_feature("review", "summarize review entries"):
            return
        if not self._ensure_feature("llm", "summarize review entries"):
            return
        entries = self.db.list_review_entries(limit=self.review_top_k)
        if not entries:
            self.floating.set_status("No review entries to summarize", ttl_ms=1800)
            return

        def task() -> dict[int, str]:
            return self.reviews.summarize_entries(entries)

        def on_success(summaries: dict[int, str]) -> None:
            now = datetime.now()
            for entry_id, summary_line in summaries.items():
                self.db.set_review_summary(entry_id, summary_line, now)
            self.refresh_reviews()
            self.floating.set_review_insight(f"Updated {len(summaries)} review summaries.")

        self._run_async("LLM review summarize", task, on_success)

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
                f"Workspace synced: {imported} imported, {refreshed} refreshed",
                ttl_ms=2600,
            )
        return imported, refreshed

    def show_license_dialog(self) -> None:
        self.open_settings()
        runtime = self.license_service.get_runtime_state()
        dialog = LicenseDialog(runtime, self.floating)
        dialog.set_license_code(self.license_service.saved_license_code())
        dialog.activate_btn.clicked.connect(lambda: self._activate_license(dialog))
        dialog.refresh_btn.clicked.connect(lambda: self._refresh_license(dialog))
        dialog.exec()

    def show_license_onboarding(self) -> None:
        self.open_settings()
        self.floating.set_status("Activate your license to unlock the commercial build.", ttl_ms=3600)
        self.show_license_dialog()

    def activate_from_settings(self) -> None:
        result = self.license_service.activate(self.floating.settings_license_code_input.text())
        self._apply_license_result(result, append_to_settings=True)

    def refresh_from_settings(self) -> None:
        result = self.license_service.refresh()
        self._apply_license_result(result, append_to_settings=True)

    def _activate_license(self, dialog: LicenseDialog) -> None:
        result = self.license_service.activate(dialog.license_code_input.text())
        self._apply_license_result(result, dialog=dialog, append_to_settings=True)

    def _refresh_license(self, dialog: LicenseDialog) -> None:
        result = self.license_service.refresh()
        self._apply_license_result(result, dialog=dialog, append_to_settings=True)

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
        if result.ok:
            self.floating.set_status(result.message, ttl_ms=2200)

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
        self.floating.set_status(f"License required to {action_name}", error=True, ttl_ms=2600)
        QTimer.singleShot(0, self.show_license_dialog)
        return False

    def _ensure_feature(self, feature_name: str, action_name: str) -> bool:
        if self.license_service.has_feature(feature_name):
            return True
        self.floating.set_status(
            f"Your license does not include {feature_name} for {action_name}",
            error=True,
            ttl_ms=3200,
        )
        QTimer.singleShot(0, self.show_license_dialog)
        return False

    def _should_guide_license(self) -> bool:
        runtime = self.license_service.get_runtime_state()
        return not runtime.is_activated

    def _run_async(
        self,
        label: str,
        task: Callable[[], Any],
        on_success: Callable[[Any], None],
    ) -> bool:
        if self._active_future and not self._active_future.done():
            self.floating.set_status("Another network task is running", error=True, ttl_ms=1500)
            return False

        self._active_label = label
        self._active_success_cb = on_success
        self._active_future = self._executor.submit(task)
        self.floating.start_loading(label)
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
        return (
            f"{label} failed. {detail}. "
            "Check DMX_API_KEY / DMX_BASE_URL / DMX_MODEL and network."
        )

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
