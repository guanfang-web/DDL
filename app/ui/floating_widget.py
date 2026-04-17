from __future__ import annotations

from pathlib import Path
from datetime import date, datetime
from math import ceil

from PySide6.QtCore import QDate, QEvent, QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from app.models import Event, ReviewEntry
from app.ui.styles import get_float_style
from app.ui.views import DeadlineView, ReviewView, SettingsView
from app.ui.widgets import EventCard, GroupHeaderWidget, ReviewCard


class FloatingWidget(QWidget):
    activity = Signal()
    ball_activated = Signal()
    position_changed = Signal(int, int)
    fill_sample_requested = Signal()
    add_requested = Signal(str, str)
    update_event_requested = Signal(int, str, str)
    mark_done_requested = Signal(int)
    open_folder_requested = Signal(int)
    delete_event_requested = Signal(int)
    strategy_requested = Signal()
    sync_groups_requested = Signal()
    change_workspace_requested = Signal()
    toggle_mode_requested = Signal()
    collapse_requested = Signal()
    deadline_topk_changed = Signal(int)
    review_topk_changed = Signal(int)
    save_review_requested = Signal(int, str, str, str, str, str)
    delete_review_requested = Signal(int)
    toggle_review_flag_requested = Signal(int)
    review_llm_summary_requested = Signal()
    settings_requested = Signal()
    undo_mark_done_requested = Signal(int)
    new_review_requested = Signal()

    _MODE_CYCLE: list[tuple[str, str]] = [
        ("auto", "自动"),
        ("minute", "分钟"),
        ("hour", "小时"),
        ("day", "天"),
    ]

    _GROUP_COLORS = [
        "#0ea5e9",
        "#14b8a6",
        "#22c55e",
        "#84cc16",
        "#f59e0b",
        "#f97316",
        "#ef4444",
        "#ec4899",
        "#8b5cf6",
    ]

    def __init__(self, deadline_top_k: int, review_top_k: int) -> None:
        super().__init__()
        self.deadline_top_k = deadline_top_k
        self.review_top_k = review_top_k
        self._countdown_mode_idx = 0
        self._display_state = "panel"
        self._content_mode = "deadline"
        self._drag_offset: QPoint | None = None
        self._ball_drag_ready = False
        self._ball_dragging = False
        self._last_open_events: list[Event] = []
        self._last_done_events: list[Event] = []
        self._last_review_entries: list[ReviewEntry] = []
        self._deadline_total = 0
        self._review_total = 0
        self._event_cards: dict[int, EventCard] = {}
        self._review_map: dict[int, ReviewEntry] = {}
        self._open_event_map: dict[int, Event] = {}
        self._editing_event_id: int | None = None
        self._editing_review_id = 0
        self._review_read_only = False
        self._review_color = "blue"
        self._is_adjusting_size = False
        self._done_collapsed = True
        self._onboarding_active = False

        self._loading_steps: list[str] = []
        self._loading_step_idx = 0
        self._undo_event_id: int | None = None

        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self._hide_status)

        self._loading_timer = QTimer(self)
        self._loading_timer.setInterval(180)
        self._loading_timer.timeout.connect(self._tick_loading)
        self._loading_base = "加载中"
        self._loading_step = 0

        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.timeout.connect(self._expire_undo)

        self._ball_hold_timer = QTimer(self)
        self._ball_hold_timer.setSingleShot(True)
        self._ball_hold_timer.setInterval(250)
        self._ball_hold_timer.timeout.connect(self._enable_ball_drag)

        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setObjectName("FloatingRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(500)
        self.resize(560, 560)

        self._current_theme = "dark"
        self.setStyleSheet(get_float_style("dark"))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(0)

        self.ball_card = self._build_ball_card()
        self.panel_card = self._build_panel_card()
        outer.addWidget(self.ball_card)
        outer.addWidget(self.panel_card)

        self._register_activity_widget(self)
        self._register_drag_widget(self.panel_card)
        self._register_drag_widget(self.ball_card)
        for widget in (
            self.mode_btn,
            self.switch_mode_btn,
            self.settings_btn,
            self.collapse_btn,
            self.title_input,
            self.ddl_input,
            self.add_btn,
            self.cancel_edit_btn,
            self.deadline_k_spin,
            self.sync_btn,
            self.plan_btn,
            self.done_toggle_btn,
            self.review_k_spin,
            self.review_new_btn,
            self.review_summary_btn,
            self.review_date_input,
            self.review_flag_btn,
            self.review_save_btn,
            self.review_close_btn,
            self.review_done_text,
            self.review_plan_text,
            self.review_ideas_text,
            self.workspace_btn,
            self.settings_workspace_change_btn,
            self.settings_license_code_input,
            self.settings_paste_license_btn,
            self.settings_license_activate_btn,
            self.settings_license_refresh_btn,
            self.undo_btn,
            self.settings_ai_test_btn,
            self.settings_backup_now_btn,
            self.settings_backup_open_dir_btn,
            self.settings_copy_device_id_btn,
            self.settings_purge_deleted_btn,
            self.settings_theme_combo,
        ):
            self._register_activity_widget(widget)
        self._update_mode_controls()
        self.set_display_state("panel")
        self._apply_responsive_layout()

    @property
    def display_state(self) -> str:
        return self._display_state

    @property
    def content_mode(self) -> str:
        return self._content_mode

    def set_onboarding_active(self, active: bool) -> None:
        if self._onboarding_active == active:
            return
        self._onboarding_active = active
        self._render_deadline_cards()
        self._render_review_cards()
        self._update_height()

    def _build_ball_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("BallCard")
        card.setFixedSize(92, 92)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(8, 10, 8, 10)
        lay.setSpacing(2)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.ball_countdown = QLabel("--")
        self.ball_countdown.setObjectName("BallCountdown")
        self.ball_countdown.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.ball_countdown)

        self.ball_caption = QLabel("下一截止")
        self.ball_caption.setObjectName("BallCaption")
        self.ball_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.ball_caption)
        return card

    def _build_panel_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("FloatCard")
        root = QVBoxLayout(card)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(6)
        self.nearest_label = QLabel("暂无即将到期事项")
        self.nearest_label.setObjectName("Nearest")
        top.addWidget(self.nearest_label, stretch=1)
        self._register_drag_widget(self.nearest_label)

        self.due_chip = QLabel("--")
        self.due_chip.setObjectName("DueChip")
        top.addWidget(self.due_chip)
        self._register_drag_widget(self.due_chip)

        self.loading_label = QLabel("")
        self.loading_label.setObjectName("Loading")
        self.loading_label.setVisible(False)
        top.addWidget(self.loading_label)

        self.mode_btn = QPushButton("自动")
        self.mode_btn.setObjectName("Subtle")
        self.mode_btn.clicked.connect(self._cycle_mode)
        top.addWidget(self.mode_btn)

        self.mode_label = QLabel("[自动]")
        self.mode_label.setObjectName("ModeLabel")
        top.addWidget(self.mode_label)

        self.switch_mode_btn = QPushButton("复盘")
        self.switch_mode_btn.setObjectName("Subtle")
        self.switch_mode_btn.clicked.connect(self.toggle_mode_requested.emit)
        top.addWidget(self.switch_mode_btn)

        self.settings_btn = QPushButton("设置")
        self.settings_btn.setObjectName("Subtle")
        self.settings_btn.clicked.connect(self.settings_requested.emit)
        top.addWidget(self.settings_btn)

        self.collapse_btn = QPushButton("小球")
        self.collapse_btn.setObjectName("Subtle")
        self.collapse_btn.clicked.connect(self.collapse_requested.emit)
        top.addWidget(self.collapse_btn)
        root.addLayout(top)

        self._status_container = QWidget()
        self._status_container.setVisible(False)
        _status_row = QHBoxLayout(self._status_container)
        _status_row.setContentsMargins(0, 0, 0, 0)
        _status_row.setSpacing(6)
        self.status_label = QLabel("")
        self.status_label.setObjectName("Status")
        self.status_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        _status_row.addWidget(self.status_label, stretch=1)
        self.undo_btn = QPushButton("撤销")
        self.undo_btn.setObjectName("UndoBtn")
        self.undo_btn.setVisible(False)
        self.undo_btn.setFixedWidth(54)
        self.undo_btn.clicked.connect(self._handle_undo_clicked)
        _status_row.addWidget(self.undo_btn)
        root.addWidget(self._status_container)

        self.content_stack = QStackedWidget()
        self.content_stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.deadline_page = self._build_deadline_page()
        self.review_page = self._build_review_page()
        self.settings_page = self._build_settings_page()
        self.content_stack.addWidget(self.deadline_page)
        self.content_stack.addWidget(self.review_page)
        self.content_stack.addWidget(self.settings_page)
        root.addWidget(self.content_stack)

        self.footer_widget = QWidget()
        footer = QHBoxLayout(self.footer_widget)
        footer.setContentsMargins(0, 0, 0, 0)
        self.workspace_btn = QPushButton("根目录")
        self.workspace_btn.setObjectName("Subtle")
        self.workspace_btn.clicked.connect(self.change_workspace_requested.emit)
        footer.addWidget(self.workspace_btn)
        footer.addStretch(1)
        self.stats_label = QLabel("事件:0 | 令牌:0 | ¥0.0000")
        self.stats_label.setObjectName("Stats")
        footer.addWidget(self.stats_label)
        root.addWidget(self.footer_widget)
        return card

    def _build_deadline_page(self) -> QWidget:
        page = DeadlineView(self.deadline_top_k)
        self.title_input = page.title_input
        self.ddl_input = page.ddl_input
        self.add_btn = page.add_btn
        self.cancel_edit_btn = page.cancel_edit_btn
        self.ddl_preview_label = page.ddl_preview_label
        self.deadline_title_label = page.deadline_title_label
        self.deadline_k_spin = page.deadline_k_spin
        self.sync_btn = page.sync_btn
        self.plan_btn = page.plan_btn
        self.deadline_open_scroll = page.deadline_open_scroll
        self.deadline_open_layout = page.deadline_open_layout
        self.done_section = page.done_section
        self.done_toggle_btn = page.done_toggle_btn
        self.done_scroll = page.done_scroll
        self.done_layout = page.done_layout
        self.deadline_insight_label = page.deadline_insight_label

        self.title_input.returnPressed.connect(self._focus_deadline_input)
        self.ddl_input.returnPressed.connect(self._emit_add_or_save)
        self.ddl_input.textChanged.connect(self._update_ddl_preview)
        self.add_btn.clicked.connect(self._emit_add_or_save)
        self.cancel_edit_btn.clicked.connect(self.cancel_edit_mode)
        self.deadline_k_spin.valueChanged.connect(self.deadline_topk_changed.emit)
        self.sync_btn.clicked.connect(self.sync_groups_requested.emit)
        self.plan_btn.clicked.connect(self.strategy_requested.emit)
        self.done_toggle_btn.clicked.connect(self._toggle_done_section)
        return page

    def _build_review_page(self) -> QWidget:
        page = ReviewView(self.review_top_k)
        self.review_title_label = page.review_title_label
        self.review_k_spin = page.review_k_spin
        self.review_new_btn = page.review_new_btn
        self.review_summary_btn = page.review_summary_btn
        self.review_editor = page.review_editor
        self.review_date_input = page.review_date_input
        self.review_flag_btn = page.review_flag_btn
        self.review_save_btn = page.review_save_btn
        self.review_close_btn = page.review_close_btn
        self.review_done_text = page.review_done_text
        self.review_plan_text = page.review_plan_text
        self.review_ideas_text = page.review_ideas_text
        self.review_save_shortcut = page.review_save_shortcut
        self.review_insight_label = page.review_insight_label
        self.review_scroll = page.review_scroll
        self.review_layout = page.review_layout

        self.review_k_spin.valueChanged.connect(self.review_topk_changed.emit)
        self.review_new_btn.clicked.connect(self.new_review_requested.emit)
        self.review_summary_btn.clicked.connect(self.review_llm_summary_requested.emit)
        self.review_flag_btn.clicked.connect(self._toggle_editor_flag)
        self.review_save_btn.clicked.connect(self._emit_save_review)
        self.review_close_btn.clicked.connect(self._close_review_editor)
        self.review_done_text.textChanged.connect(self._resize_review_editor_fields)
        self.review_plan_text.textChanged.connect(self._resize_review_editor_fields)
        self.review_ideas_text.textChanged.connect(self._resize_review_editor_fields)
        self.review_save_shortcut.activated.connect(self._emit_save_review)
        return page

    def _build_settings_page(self) -> QWidget:
        page = SettingsView()
        self.settings_workspace_path_label = page.workspace_path_label
        self.settings_workspace_change_btn = page.workspace_change_btn
        self.settings_license_status_label = page.license_status_label
        self.settings_license_device_label = page.license_device_label
        self.settings_license_features_label = page.license_features_label
        self.settings_license_code_input = page.license_code_input
        self.settings_paste_license_btn = page.paste_license_btn
        self.settings_license_activate_btn = page.license_activate_btn
        self.settings_license_refresh_btn = page.license_refresh_btn
        self.settings_license_log_box = page.license_log_box
        self.settings_distribution_hint_label = page.distribution_hint_label
        self.settings_ai_test_btn = page.ai_test_btn
        self.settings_backup_now_btn = page.backup_now_btn
        self.settings_backup_open_dir_btn = page.backup_open_dir_btn
        self.settings_copy_device_id_btn = page.copy_device_id_btn
        self.settings_purge_deleted_btn = page.purge_deleted_btn
        self.settings_theme_combo = page.theme_combo
        self.settings_workspace_change_btn.clicked.connect(self.change_workspace_requested.emit)
        return page

    def eventFilter(self, watched, event):  # noqa: N802
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress, QEvent.Type.FocusIn):
            self.activity.emit()

        drag_widgets = self.property("_drag_widgets") or set()
        if watched is self.ball_card:
            return self._handle_ball_event(event)
        if watched in drag_widgets:
            return self._handle_panel_drag(event)
        return super().eventFilter(watched, event)

    def moveEvent(self, event):  # noqa: N802
        super().moveEvent(event)
        self.position_changed.emit(self.x(), self.y())

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if not self._is_adjusting_size:
            self._apply_responsive_layout()

    def apply_theme(self, theme: str) -> None:
        """Switch between ``'dark'`` and ``'light'`` colour schemes at runtime."""
        self._current_theme = theme
        self.setStyleSheet(get_float_style(theme))

    def set_display_state(self, state: str) -> None:
        self._display_state = state
        is_ball = state == "ball"
        self.ball_card.setVisible(is_ball)
        self.panel_card.setVisible(not is_ball)
        if is_ball:
            self.setMinimumSize(100, 100)
            self.setMaximumSize(100, 100)
        else:
            self.setMinimumSize(528, 236)
            self.setMaximumSize(16777215, 16777215)
            self._update_mode_controls()
            self._update_height()

    def collapse_to_ball(self) -> None:
        panel_geometry = self.geometry()
        screen = QGuiApplication.screenAt(panel_geometry.center()) or self.screen()
        self.set_display_state("ball")
        if screen is None:
            return
        available = screen.availableGeometry()
        ball_w = self.width()
        ball_h = self.height()
        anchor_right = panel_geometry.center().x() > available.center().x()
        anchor_bottom = panel_geometry.center().y() > available.center().y()
        target_x = panel_geometry.right() - ball_w + 1 if anchor_right else panel_geometry.left()
        target_y = panel_geometry.bottom() - ball_h + 1 if anchor_bottom else panel_geometry.top()
        target_x = max(available.left(), min(target_x, available.right() - ball_w + 1))
        target_y = max(available.top(), min(target_y, available.bottom() - ball_h + 1))
        self.move(target_x, target_y)

    def expand_from_ball(self) -> None:
        ball_geometry = self.geometry()
        self.set_display_state("panel")
        self._update_height()
        screen = QGuiApplication.screenAt(ball_geometry.center()) or self.screen()
        if screen is None:
            return
        available = screen.availableGeometry()
        panel_w = self.width()
        panel_h = self.height()
        expand_left = ball_geometry.center().x() > available.center().x()
        expand_up = ball_geometry.center().y() > available.center().y()
        target_x = ball_geometry.right() - panel_w + 1 if expand_left else ball_geometry.left()
        target_y = ball_geometry.bottom() - panel_h + 1 if expand_up else ball_geometry.top()
        target_x = max(available.left(), min(target_x, available.right() - panel_w + 1))
        target_y = max(available.top(), min(target_y, available.bottom() - panel_h + 1))
        self.move(target_x, target_y)

    def set_content_mode(self, mode: str) -> None:
        self._content_mode = mode
        self._update_mode_controls()
        self._update_height()
        QTimer.singleShot(0, self._update_height)

    def start_edit_mode(self, event_id: int, title: str, due_at: datetime) -> None:
        self._editing_event_id = event_id
        self.title_input.setText(title)
        self.ddl_input.setText(due_at.strftime("%y-%m-%d-%H"))
        self.add_btn.setText("保存")
        self.cancel_edit_btn.setVisible(True)
        self.set_status(f"正在编辑事件 #{event_id}", ttl_ms=1500)

    def cancel_edit_mode(self) -> None:
        self._editing_event_id = None
        self.title_input.clear()
        self.ddl_input.clear()
        self.add_btn.setText("+")
        self.cancel_edit_btn.setVisible(False)
        self.ddl_preview_label.setVisible(False)

    def populate_deadline_example(self, title: str, due_text: str) -> None:
        self.cancel_edit_mode()
        self.title_input.setText(title)
        self.ddl_input.setText(due_text)
        self.title_input.setFocus()
        self.title_input.selectAll()

    def set_status(self, text: str, error: bool = False, ttl_ms: int = 2200) -> None:
        if not text:
            self._hide_status()
            return
        if error:
            self.status_label.setStyleSheet(
                "color:#fee2e2;background:rgba(127,29,29,0.75);border:1px solid rgba(248,113,113,0.25);"
            )
        else:
            self.status_label.setStyleSheet(
                "color:#dcfce7;background:rgba(20,83,45,0.70);border:1px solid rgba(74,222,128,0.22);"
            )
        self.status_label.setText(text)
        self._status_container.setVisible(True)
        self._status_timer.start(ttl_ms)
        self._update_height()

    def set_stats(self, event_count: int, prompt_tokens: int, completion_tokens: int, total_cost_usd: float) -> None:
        total_tokens = prompt_tokens + completion_tokens
        cny = total_cost_usd * 7.2
        self.stats_label.setText(f"事件:{event_count} | 令牌:{total_tokens} | ¥{cny:.4f}")

    def set_workspace_label(self, path_text: str) -> None:
        path = Path(path_text)
        label = f"{path.drive}\\{path.name}" if path.drive else path.name
        compact = self._clamp(label or str(path), 14)
        self.workspace_btn.setText(compact)
        self.workspace_btn.setToolTip(str(path))
        self.settings_page.set_workspace_path(str(path))

    def start_loading(self, label: str = "加载中", steps: list[str] | None = None) -> None:
        self._loading_base = label
        self._loading_step = 0
        self._loading_steps = steps or []
        self._loading_step_idx = 0
        self.loading_label.setVisible(True)
        self._set_interaction_enabled(False)
        self._tick_loading()
        self._loading_timer.start()

    def stop_loading(self) -> None:
        self._loading_timer.stop()
        self.loading_label.clear()
        self.loading_label.setVisible(False)
        self._set_interaction_enabled(True)

    def set_deadline_insight(self, text: str, generated_at: datetime | None = None) -> None:
        stripped = text.strip()
        if not stripped:
            self.deadline_insight_label.setVisible(False)
            self._update_height()
            return
        truncated = stripped[:600] + ("..." if len(stripped) > 600 else "")
        html = self._markdown_to_html(truncated)
        if generated_at is not None:
            ts = generated_at.strftime("%H:%M")
            html += f'<br/><span style="color:#475569;font-size:10px;">↻ {ts}</span>'
        self.deadline_insight_label.setText(html)
        self.deadline_insight_label.setVisible(True)
        self._update_height()

    def set_review_insight(self, text: str) -> None:
        compact = " ".join(text.split())
        self.review_insight_label.setText(compact[:280] + ("..." if len(compact) > 280 else ""))
        self.review_insight_label.setVisible(bool(compact))
        self._update_height()

    def set_deadline_topk(self, top_k: int) -> None:
        self.deadline_top_k = top_k
        self.deadline_k_spin.blockSignals(True)
        self.deadline_k_spin.setValue(top_k)
        self.deadline_k_spin.blockSignals(False)
        self.deadline_title_label.setText(f"TOP-{top_k} ({self._deadline_total})")

    def set_review_topk(self, top_k: int) -> None:
        self.review_top_k = top_k
        self.review_k_spin.blockSignals(True)
        self.review_k_spin.setValue(top_k)
        self.review_k_spin.blockSignals(False)
        self.review_title_label.setText(f"TOP-{top_k} Day ({self._review_total})")

    def close_review_editor(self) -> None:
        self._close_review_editor()

    def should_suspend_idle_collapse(self) -> bool:
        if self._editing_event_id is not None:
            return True
        if self.review_editor.isVisible() and not self._review_read_only:
            return True
        focus = self.focusWidget()
        return focus in {
            self.title_input,
            self.ddl_input,
            self.settings_license_code_input,
            self.review_date_input,
            self.review_done_text,
            self.review_plan_text,
            self.review_ideas_text,
        }

    def set_license_snapshot(
        self,
        *,
        status_text: str,
        device_id: str,
        feature_text: str,
        license_code: str,
    ) -> None:
        self.settings_page.set_license_snapshot(
            status_text=status_text,
            device_id=device_id,
            feature_text=feature_text,
            license_code=license_code,
        )

    def append_license_log(self, text: str) -> None:
        self.settings_page.append_license_log(text)

    def populate_deadlines(self, open_events: list[Event], done_events: list[Event], total_open: int) -> None:
        self._last_open_events = list(open_events)
        self._last_done_events = list(done_events)
        self._open_event_map = {event.id: event for event in open_events}
        self._deadline_total = total_open

        if self._editing_event_id is not None and self._editing_event_id not in self._open_event_map:
            self.cancel_edit_mode()

        self.deadline_title_label.setText(f"TOP-{self.deadline_top_k} ({total_open})")
        self._render_deadline_cards()
        self._render_done_cards()
        self.refresh_time_labels()
        self._update_height()

    def populate_reviews(self, entries: list[ReviewEntry], total_count: int) -> None:
        self._last_review_entries = list(entries)
        self._review_map = {entry.id: entry for entry in entries}
        self._review_total = total_count
        self.review_title_label.setText(f"TOP-{self.review_top_k} 复盘 ({total_count})")
        self._render_review_cards()
        self._update_height()
        QTimer.singleShot(0, self._update_height)

    def populate_review_editor(self, entry: ReviewEntry | None, read_only: bool = False) -> None:
        self._editing_review_id = entry.id if entry else 0
        self._review_read_only = read_only
        self._review_color = entry.status_color if entry else "blue"
        qdate = (
            QDate.currentDate()
            if entry is None
            else QDate(entry.review_date.year, entry.review_date.month, entry.review_date.day)
        )
        self.review_date_input.setDate(qdate)
        self.review_done_text.setPlainText(entry.done_today if entry else "")
        self.review_plan_text.setPlainText(entry.plan_tomorrow if entry else "")
        self.review_ideas_text.setPlainText(entry.ideas if entry else "")
        self.review_editor.setVisible(True)
        self._apply_review_editor_state()
        self._resize_review_editor_fields()
        self._update_height()
        QTimer.singleShot(0, self._update_height)

    def refresh_time_labels(self) -> None:
        now = datetime.now()
        if not self._last_open_events:
            self.nearest_label.setText("暂无即将到期事项")
            self.due_chip.setText("--")
            self.ball_countdown.setText("--")
            self.ball_caption.setText("下一截止")
            return

        nearest = self._last_open_events[0]
        nearest_countdown = self._countdown_text(nearest.due_at, now)
        clamped = self._clamp(nearest.title, self._nearest_title_max_len())
        self.nearest_label.setText(clamped)
        self.nearest_label.setToolTip(nearest.title if len(nearest.title) > len(clamped) else "")
        self.due_chip.setText(nearest_countdown)
        self.ball_countdown.setText(nearest_countdown)
        self.ball_caption.setText(self._clamp(nearest.title, 12).upper())

        for event_id, card in self._event_cards.items():
            event = self._open_event_map.get(event_id)
            if event:
                card.refresh_time(self._countdown_text(event.due_at, now))

    def _register_activity_widget(self, widget: QWidget) -> None:
        widget.installEventFilter(self)

    def _register_drag_widget(self, widget: QWidget) -> None:
        drag_widgets = self.property("_drag_widgets") or set()
        drag_widgets.add(widget)
        self.setProperty("_drag_widgets", drag_widgets)
        widget.installEventFilter(self)

    def _handle_ball_event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:  # type: ignore[attr-defined]
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()  # type: ignore[attr-defined]
            self._ball_drag_ready = False
            self._ball_dragging = False
            self._ball_hold_timer.start()
            return True
        if event.type() == QEvent.Type.MouseMove and self._ball_drag_ready and self._drag_offset is not None:  # type: ignore[attr-defined]
            if event.buttons() & Qt.MouseButton.LeftButton:  # type: ignore[attr-defined]
                self._ball_dragging = True
                self.move(event.globalPosition().toPoint() - self._drag_offset)  # type: ignore[attr-defined]
                return True
        if event.type() == QEvent.Type.MouseButtonRelease:
            self._ball_hold_timer.stop()
            self._drag_offset = None
            was_dragging = self._ball_dragging
            self._ball_drag_ready = False
            self._ball_dragging = False
            if not was_dragging:
                self.ball_activated.emit()
            return True
        return False

    def _handle_panel_drag(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:  # type: ignore[attr-defined]
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()  # type: ignore[attr-defined]
            return True
        if event.type() == QEvent.Type.MouseMove and self._drag_offset is not None:  # type: ignore[attr-defined]
            if event.buttons() & Qt.MouseButton.LeftButton:  # type: ignore[attr-defined]
                self.move(event.globalPosition().toPoint() - self._drag_offset)  # type: ignore[attr-defined]
                return True
        if event.type() == QEvent.Type.MouseButtonRelease:
            self._drag_offset = None
            return True
        return False

    def _enable_ball_drag(self) -> None:
        self._ball_drag_ready = True

    def _render_deadline_cards(self) -> None:
        self._event_cards.clear()
        self._clear_layout(self.deadline_open_layout)
        now = datetime.now()
        events = self._last_open_events[: self.deadline_top_k]
        if not events:
            self.deadline_open_layout.addWidget(self._build_deadline_empty_state())
            return
        # Pre-count events per group so headers can show accurate counts
        group_counts: dict[int | None, int] = {}
        for e in events:
            group_counts[e.group_id] = group_counts.get(e.group_id, 0) + 1
        show_headers = len(group_counts) > 1
        current_group_id: int | None | object = object()  # sentinel

        for event in events:
            if show_headers and event.group_id != current_group_id:
                current_group_id = event.group_id
                header = GroupHeaderWidget(
                    group_name=event.group_name,
                    count=group_counts[event.group_id],
                    color=self._group_color(event.group_name, event.group_id),
                )
                self.deadline_open_layout.addWidget(header)
            urgency_color, urgency_strength = self._urgency_style(event, now)
            card = EventCard(
                event=event,
                countdown_text=self._countdown_text(event.due_at, now),
                group_color=self._group_color(event.group_name, event.group_id),
                urgency_color=urgency_color,
                urgency_strength=urgency_strength,
                done_view=False,
            )
            self._register_dynamic_card(card)
            card.done_clicked.connect(self.mark_done_requested.emit)
            card.edit_clicked.connect(self._handle_edit_clicked)
            card.open_folder_clicked.connect(self.open_folder_requested.emit)
            card.delete_clicked.connect(self.delete_event_requested.emit)
            self._event_cards[event.id] = card
            self.deadline_open_layout.addWidget(card)

    def _render_done_cards(self) -> None:
        self._clear_layout(self.done_layout)
        if self._last_done_events:
            self.done_toggle_btn.setText(f"已完成 ({len(self._last_done_events)}) {'v' if not self._done_collapsed else '>'}")
        else:
            self.done_toggle_btn.setText("已完成 (暂无)")
        self.done_section.setVisible(bool(self._last_done_events))
        self.done_scroll.setVisible(not self._done_collapsed and bool(self._last_done_events))
        if self._done_collapsed:
            self.done_scroll.setMinimumHeight(0)
            self.done_scroll.setMaximumHeight(0)
            return

        now = datetime.now()
        for event in self._last_done_events:
            countdown = self._countdown_text(event.due_at, now).lstrip("-")
            text = f"已过 {countdown}" if event.due_at < now else f"提前 {countdown}"
            card = EventCard(
                event=event,
                countdown_text=text,
                group_color=self._group_color(event.group_name, event.group_id),
                urgency_color="#22c55e",
                urgency_strength=0.2,
                done_view=True,
            )
            self._register_dynamic_card(card)
            card.open_folder_clicked.connect(self.open_folder_requested.emit)
            card.delete_clicked.connect(self.delete_event_requested.emit)
            self.done_layout.addWidget(card)

    def _render_review_cards(self) -> None:
        self._clear_layout(self.review_layout)
        entries = self._last_review_entries[: self.review_top_k]
        if not entries:
            self.review_layout.addWidget(self._build_review_empty_state())
            return
        for entry in entries:
            card = ReviewCard(entry)
            self._register_dynamic_card(card)
            card.view_clicked.connect(self._handle_review_view)
            card.edit_clicked.connect(self._handle_review_edit)
            card.delete_clicked.connect(self.delete_review_requested.emit)
            card.color_clicked.connect(self.toggle_review_flag_requested.emit)
            self.review_layout.addWidget(card)

    def _register_dynamic_card(self, card: QWidget) -> None:
        self._register_activity_widget(card)
        self._register_drag_widget(card)
        for child in card.findChildren(QLabel):
            self._register_drag_widget(child)
        for child in card.findChildren(QPushButton):
            self._register_activity_widget(child)

    def _toggle_done_section(self) -> None:
        self._done_collapsed = not self._done_collapsed
        self._render_done_cards()
        self._refresh_deadline_layout_now()
        self._update_height()
        QTimer.singleShot(0, self._refresh_deadline_layout_now)
        QTimer.singleShot(0, self._update_height)

    def _handle_edit_clicked(self, event_id: int) -> None:
        event = self._open_event_map.get(event_id)
        if event is None:
            self.set_status("未找到该事件", error=True)
            return
        self.start_edit_mode(event.id, event.title, event.due_at)

    def _prepare_new_review(self) -> None:
        self.populate_review_editor(None, read_only=False)

    def _handle_review_view(self, entry_id: int) -> None:
        entry = self._review_map.get(entry_id)
        if entry is not None:
            self.populate_review_editor(entry, read_only=True)

    def _handle_review_edit(self, entry_id: int) -> None:
        entry = self._review_map.get(entry_id)
        if entry is not None:
            self.populate_review_editor(entry, read_only=False)

    def _toggle_editor_flag(self) -> None:
        self._review_color = "red" if self._review_color == "blue" else "blue"
        self._apply_review_flag_style()

    def _focus_deadline_input(self) -> None:
        self.ddl_input.setFocus()

    def _emit_add_or_save(self) -> None:
        title = self.title_input.text().strip()
        due_text = self.ddl_input.text().strip()
        if self._editing_event_id is not None:
            self.update_event_requested.emit(self._editing_event_id, title, due_text)
            return
        self.add_requested.emit(title, due_text)

    def _emit_save_review(self) -> None:
        if self._review_read_only:
            return
        review_date = self.review_date_input.date().toPython().isoformat()
        self.save_review_requested.emit(
            self._editing_review_id,
            review_date,
            self.review_done_text.toPlainText().strip(),
            self.review_plan_text.toPlainText().strip(),
            self.review_ideas_text.toPlainText().strip(),
            self._review_color,
        )
        if not self._review_read_only:
            self._close_review_editor()

    def _close_review_editor(self) -> None:
        self._editing_review_id = 0
        self._review_read_only = False
        self._review_color = "blue"
        self.review_date_input.setDate(QDate.currentDate())
        self.review_done_text.clear()
        self.review_plan_text.clear()
        self.review_ideas_text.clear()
        self.review_editor.setVisible(False)
        self._apply_review_editor_state()
        self._update_height()
        QTimer.singleShot(0, self._update_height)

    def _resize_review_editor_fields(self) -> None:
        for widget in (self.review_done_text, self.review_plan_text, self.review_ideas_text):
            doc = widget.document()
            lines = max(2, doc.blockCount())
            if self._review_read_only:
                target = min(92, 20 + lines * 18)
            else:
                target = min(128, 26 + lines * 20)
            widget.setFixedHeight(max(58, target))
        if self.review_editor.isVisible():
            self._update_height()

    def _apply_review_editor_state(self) -> None:
        editable = not self._review_read_only
        self.review_date_input.setEnabled(editable)
        self.review_done_text.setReadOnly(not editable)
        self.review_plan_text.setReadOnly(not editable)
        self.review_ideas_text.setReadOnly(not editable)
        self.review_save_btn.setVisible(editable)
        self.review_flag_btn.setEnabled(editable)
        self.review_close_btn.setText("返回" if self._review_read_only else "关闭")
        self._apply_review_flag_style()

    def _apply_review_flag_style(self) -> None:
        is_red = self._review_color == "red"
        self.review_flag_btn.setText("重点")
        self.review_flag_btn.setToolTip("重点关注日" if is_red else "普通记录")
        self.review_flag_btn.setObjectName("ReviewFlagRed" if is_red else "ReviewFlagBlue")
        self.review_flag_btn.style().unpolish(self.review_flag_btn)
        self.review_flag_btn.style().polish(self.review_flag_btn)

    def _hide_status(self) -> None:
        self.status_label.clear()
        self._status_container.setVisible(False)
        self._update_height()

    # ------------------------------------------------------------------
    # P1-03  Date preview
    # ------------------------------------------------------------------

    def _update_ddl_preview(self, text: str) -> None:
        from app.services.date_parser import parse_due_text

        text = text.strip()
        if not text:
            self.ddl_preview_label.setVisible(False)
            self._update_height()
            return
        try:
            dt = parse_due_text(text)
            now = datetime.now()
            total_sec = (dt - now).total_seconds()
            if total_sec < 0:
                self.ddl_preview_label.setText(f"⚠  {dt.strftime('%Y年%m月%d日 %H:00')} 已过去")
                self.ddl_preview_label.setObjectName("DDLPreviewWarn")
            else:
                days = int(total_sec // 86400)
                hours = int((total_sec % 86400) // 3600)
                remaining = f"距今 {days} 天 {hours} 小时" if days > 0 else f"距今 {hours} 小时"
                self.ddl_preview_label.setText(
                    f"→ {dt.strftime('%Y年%m月%d日 %H:00')}（{remaining}）"
                )
                self.ddl_preview_label.setObjectName("DDLPreview")
        except ValueError as exc:
            self.ddl_preview_label.setText(str(exc))
            self.ddl_preview_label.setObjectName("DDLPreviewError")
        self.ddl_preview_label.style().unpolish(self.ddl_preview_label)
        self.ddl_preview_label.style().polish(self.ddl_preview_label)
        self.ddl_preview_label.setVisible(True)
        self._update_height()

    # ------------------------------------------------------------------
    # P1-06  Done feedback + undo
    # ------------------------------------------------------------------

    def show_done_feedback(self, event_id: int, title: str) -> None:
        """Show status bar with undo button for 5 s after marking an event done."""
        self._undo_event_id = event_id
        self.undo_btn.setVisible(True)
        self.set_status(f"✓ 「{title}」已完成！", error=False, ttl_ms=5_000)
        self._undo_timer.start(5_000)

    def _expire_undo(self) -> None:
        self.undo_btn.setVisible(False)
        self._undo_event_id = None

    def _handle_undo_clicked(self) -> None:
        eid = self._undo_event_id
        self._undo_timer.stop()
        self._expire_undo()
        self._hide_status()
        if eid is not None:
            self.undo_mark_done_requested.emit(eid)

    def _tick_loading(self) -> None:
        self._loading_step = (self._loading_step + 1) % 4
        if self._loading_steps:
            # Advance to next step message every 12 ticks (~2.2 s at 180 ms/tick)
            phase = self._loading_step_idx // 12
            current = self._loading_steps[min(phase, len(self._loading_steps) - 1)]
            self._loading_step_idx += 1
            self.loading_label.setText(f"{current}{'.' * self._loading_step}")
        else:
            self.loading_label.setText(f"{self._loading_base}{'.' * self._loading_step}")

    def _cycle_mode(self) -> None:
        self._countdown_mode_idx = (self._countdown_mode_idx + 1) % len(self._MODE_CYCLE)
        mode_key, mode_text = self._MODE_CYCLE[self._countdown_mode_idx]
        self.mode_btn.setText(mode_text)
        _MODE_LABELS = {"auto": "自动", "minute": "分钟", "hour": "小时", "day": "天"}
        self.mode_label.setText(f"[{_MODE_LABELS.get(mode_key, mode_text)}]")
        self.refresh_time_labels()

    def _countdown_text(self, due_at: datetime, now: datetime) -> str:
        seconds = (due_at - now).total_seconds()
        abs_seconds = abs(seconds)
        mode = self._MODE_CYCLE[self._countdown_mode_idx][0]
        if mode == "auto":
            if abs_seconds < 86400:       # < 1 day → mm:ss
                mode = "second"
            elif abs_seconds < 604800:    # 1–7 days → hours
                mode = "hour"
            else:                         # > 7 days → days
                mode = "day"
        if mode == "second":
            m = int(abs_seconds // 60)
            s = int(abs_seconds % 60)
            text = f"{m}:{s:02d}"
        elif mode == "minute":
            text = f"{max(1, ceil(abs_seconds / 60))}分"
        elif mode == "hour":
            text = f"{max(0.1, abs_seconds / 3600):.1f}小时"
        else:
            text = f"{max(0.1, abs_seconds / 86400):.1f}天"
        return text if seconds >= 0 else f"-{text}"

    def _apply_responsive_layout(self) -> None:
        compact = self.width() < 620
        self.ddl_input.setPlaceholderText("例：3-20-14" if compact else "例：3-20-14 或 26-03-20-14")
        self.mode_btn.setFixedWidth(70 if compact else 76)
        self.switch_mode_btn.setFixedWidth(92 if compact else 106)
        self.settings_btn.setFixedWidth(84 if compact else 96)
        self.collapse_btn.setFixedWidth(60 if compact else 68)
        self.sync_btn.setFixedWidth(52 if compact else 56)
        self.plan_btn.setFixedWidth(60 if compact else 66)
        self.workspace_btn.setFixedWidth(132 if compact else 148)
        self.deadline_k_spin.setFixedWidth(68 if compact else 76)
        self.review_k_spin.setFixedWidth(68 if compact else 76)
        self.review_new_btn.setFixedWidth(56 if compact else 60)
        self.review_summary_btn.setFixedWidth(88 if compact else 96)

    def _update_mode_controls(self) -> None:
        is_deadline = self._content_mode == "deadline"
        is_review = self._content_mode == "review"
        is_settings = self._content_mode == "settings"
        self.content_stack.setCurrentIndex(0 if is_deadline else 1 if is_review else 2)
        self.mode_btn.setVisible(is_deadline)
        self.mode_label.setVisible(is_deadline)
        self.footer_widget.setVisible(is_deadline and self._display_state == "panel")
        self.switch_mode_btn.setText("复盘" if is_deadline else "截止")
        self.switch_mode_btn.setObjectName("ModeSwitchDeadline" if is_deadline else "ModeSwitchReview")
        self.switch_mode_btn.style().unpolish(self.switch_mode_btn)
        self.switch_mode_btn.style().polish(self.switch_mode_btn)
        self.settings_btn.setObjectName("SettingsBtnActive" if is_settings else "Subtle")
        self.settings_btn.style().unpolish(self.settings_btn)
        self.settings_btn.style().polish(self.settings_btn)
        self.deadline_insight_label.setVisible(is_deadline and bool(self.deadline_insight_label.text()))
        self.review_insight_label.setVisible(is_review and bool(self.review_insight_label.text()))

    def _update_height(self) -> None:
        if self._display_state == "ball" or self._is_adjusting_size:
            return
        self._is_adjusting_size = True
        try:
            self._apply_responsive_layout()
            if self._content_mode == "deadline":
                open_count = min(len(self._last_open_events), self.deadline_top_k)
                done_count = len(self._last_done_events) if not self._done_collapsed else 0
                open_h = self._section_height(open_count, min_h=0, max_h=332, card_h=110)
                done_h = self._section_height(done_count, min_h=0, max_h=224, card_h=92) if done_count else 0
                self.deadline_open_scroll.setMinimumHeight(open_h)
                self.deadline_open_scroll.setMaximumHeight(open_h)
                self.done_scroll.setMinimumHeight(done_h)
                self.done_scroll.setMaximumHeight(done_h)
                if self._last_done_events:
                    done_header_h = 44
                    section_h = done_header_h + (done_h if not self._done_collapsed else 0)
                    self.done_section.setMinimumHeight(section_h)
                    self.done_section.setMaximumHeight(section_h)
                else:
                    self.done_section.setMinimumHeight(0)
                    self.done_section.setMaximumHeight(0)
            elif self._content_mode == "review":
                review_count = min(len(self._last_review_entries), self.review_top_k)
                review_h = self._section_height(review_count, min_h=0, max_h=320, card_h=100)
                if self.review_editor.isVisible():
                    review_h = min(88 if self._review_read_only else 112, review_h)
                self.review_scroll.setMinimumHeight(review_h)
                self.review_scroll.setMaximumHeight(review_h)

            current_page = self.content_stack.currentWidget()
            if current_page is not None:
                current_page.updateGeometry()
                current_page.adjustSize()
                page_h = max(0, current_page.sizeHint().height())
                self.content_stack.setMinimumHeight(page_h)
                self.content_stack.setMaximumHeight(page_h)

            self.layout().activate()
            self.content_stack.updateGeometry()
            self.panel_card.updateGeometry()
            self.adjustSize()
            available = self.screen().availableGeometry() if self.screen() else None
            max_h = int((available.height() if available else 900) * 0.82)
            min_h = 186 if self._content_mode == "review" and self.review_editor.isVisible() else 198
            target_h = min(max_h, max(min_h, self.sizeHint().height()))
            max_w = int((available.width() if available else 1200) * 0.72)
            hint_w = max(528, self.panel_card.sizeHint().width() + 8)
            target_w = min(max_w, hint_w)
            self.resize(target_w, target_h)
        finally:
            self._is_adjusting_size = False

    @staticmethod
    def _section_height(count: int, min_h: int, max_h: int, card_h: int) -> int:
        if count <= 0:
            return 0
        return min(max_h, max(min_h, count * card_h + 10))

    def _refresh_deadline_layout_now(self) -> None:
        for widget in (
            self.done_scroll.widget(),
            self.done_scroll,
            self.done_section,
            self.deadline_open_scroll.widget(),
            self.deadline_open_scroll,
            self.deadline_page,
            self.panel_card,
        ):
            widget.updateGeometry()
            widget.adjustSize()
        page_layout = self.deadline_page.layout()
        if page_layout is not None:
            page_layout.invalidate()
            page_layout.activate()
        root_layout = self.layout()
        if root_layout is not None:
            root_layout.invalidate()
            root_layout.activate()

    def _set_interaction_enabled(self, enabled: bool) -> None:
        for widget in (
            self.content_stack,
            self.mode_btn,
            self.switch_mode_btn,
            self.settings_btn,
            self.collapse_btn,
            self.add_btn,
            self.cancel_edit_btn,
            self.title_input,
            self.ddl_input,
            self.sync_btn,
            self.plan_btn,
            self.done_toggle_btn,
            self.deadline_k_spin,
            self.review_k_spin,
            self.review_new_btn,
            self.review_summary_btn,
            self.review_save_btn,
            self.review_close_btn,
            self.review_flag_btn,
            self.review_date_input,
            self.review_done_text,
            self.review_plan_text,
            self.review_ideas_text,
            self.settings_workspace_change_btn,
            self.settings_license_code_input,
            self.settings_paste_license_btn,
            self.settings_license_activate_btn,
            self.settings_license_refresh_btn,
        ):
            widget.setEnabled(enabled)

    def _build_deadline_empty_state(self) -> QWidget:
        card = QFrame()
        card.setObjectName("ReviewEditor")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 18, 14, 18)
        lay.setSpacing(8)

        title = QLabel("🎯 添加你的第一个截止日期" if self._onboarding_active else "暂无截止日期，当下无忧 🌱")
        title.setObjectName("SectionTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)

        body = QLabel(
            "示例：论文提交 / 3-20-14\n点击下方按钮可自动填入示例，你也可以直接手动输入。"
            if self._onboarding_active
            else "先添加一个截止事项，AI 会自动帮你归类并整理到工作区目录。"
        )
        body.setObjectName("InsightLabel")
        body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.setWordWrap(True)
        lay.addWidget(body)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addStretch(1)
        fill_btn = QPushButton("填入示例" if self._onboarding_active else "添加第一个")
        fill_btn.setObjectName("AccentWarn")
        fill_btn.clicked.connect(self.fill_sample_requested.emit)
        actions.addWidget(fill_btn)
        actions.addStretch(1)
        lay.addLayout(actions)

        self._register_activity_widget(card)
        self._register_drag_widget(card)
        self._register_drag_widget(title)
        self._register_drag_widget(body)
        self._register_activity_widget(fill_btn)
        return card

    def _build_review_empty_state(self) -> QWidget:
        card = QFrame()
        card.setObjectName("ReviewEditor")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 18, 14, 18)
        lay.setSpacing(8)

        title = QLabel("写下今天的第一条复盘" if self._onboarding_active else "今天还没有复盘记录")
        title.setObjectName("SectionTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)

        body = QLabel(
            "记录今日完成、明日计划和想法，几分钟就够。\n系统会自动带出今天完成事项的建议。"
            if self._onboarding_active
            else "点击下方按钮开始记录今日复盘，慢慢形成自己的节奏。"
        )
        body.setObjectName("InsightLabel")
        body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.setWordWrap(True)
        lay.addWidget(body)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addStretch(1)
        create_btn = QPushButton("开始今日复盘" if self._onboarding_active else "新建今日复盘")
        create_btn.setObjectName("AccentWarn")
        create_btn.clicked.connect(self.new_review_requested.emit)
        actions.addWidget(create_btn)
        actions.addStretch(1)
        lay.addLayout(actions)

        self._register_activity_widget(card)
        self._register_drag_widget(card)
        self._register_drag_widget(title)
        self._register_drag_widget(body)
        self._register_activity_widget(create_btn)
        return card

    def _group_color(self, group_name: str, group_id: int | None) -> str:
        key = f"{group_id}-{group_name}".encode("utf-8", errors="ignore")
        hashed = sum(key) if key else 0
        return self._GROUP_COLORS[hashed % len(self._GROUP_COLORS)]

    @staticmethod
    def _urgency_style(event: Event, now: datetime) -> tuple[str, float]:
        hours_left = (event.due_at - now).total_seconds() / 3600
        if hours_left < 0:
            base, color = 1.0, "#7f1d1d"   # expired: dark crimson
        elif hours_left < 24:
            base, color = 1.0, "#ef4444"   # < 1 day: red
        elif hours_left < 72:
            base, color = 0.82, "#f97316"  # 1–3 days: orange
        elif hours_left < 168:
            base, color = 0.60, "#f59e0b"  # 3–7 days: yellow
        else:
            base, color = 0.35, "#22c55e"  # > 7 days: green
        strength = min(1.0, base + (max(1, min(5, event.priority)) - 3) * 0.12)
        return color, max(0.2, strength)

    def populate_review_editor_with_suggestions(self, done_text: str, plan_text: str) -> None:
        """Open a blank review editor pre-filled with AI-derived suggestion text."""
        self.populate_review_editor(None, read_only=False)
        if done_text:
            self.review_done_text.setPlainText(done_text)
        if plan_text:
            self.review_plan_text.setPlainText(plan_text)
        self._resize_review_editor_fields()
        self._update_height()
        QTimer.singleShot(0, self._update_height)

    @staticmethod
    def _markdown_to_html(text: str) -> str:
        import html as _html
        import re
        escaped = _html.escape(text)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
        return escaped.replace("\n", "<br/>")

    @classmethod
    def _clear_layout(cls, layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
                continue
            child_layout = item.layout()
            if child_layout is not None:
                cls._clear_layout(child_layout)  # type: ignore[arg-type]

    def _nearest_title_max_len(self) -> int:
        return max(18, min(52, int((self.width() - 210) / 8)))

    @staticmethod
    def _clamp(text: str, size: int) -> str:
        if len(text) <= size:
            return text
        return text[: size - 3] + "..."
