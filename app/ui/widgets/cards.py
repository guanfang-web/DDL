from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.models import Event, ReviewEntry


class GroupHeaderWidget(QWidget):
    """Thin separator row shown above the first card in each group."""

    def __init__(self, group_name: str, count: int, color: str) -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 2)
        lay.setSpacing(8)

        bar = QFrame()
        bar.setFixedWidth(4)
        bar.setMinimumHeight(14)
        bar.setStyleSheet(f"background: {color}; border-radius: 2px; border: none;")
        lay.addWidget(bar)

        name_lbl = QLabel(group_name)
        name_lbl.setObjectName("GroupHeaderLabel")
        lay.addWidget(name_lbl)

        cnt_lbl = QLabel(f"({count})")
        cnt_lbl.setObjectName("MetaChip")
        lay.addWidget(cnt_lbl)

        lay.addStretch(1)


class EventCard(QFrame):
    done_clicked = Signal(int)
    edit_clicked = Signal(int)
    open_folder_clicked = Signal(int)
    delete_clicked = Signal(int)

    def __init__(
        self,
        event: Event,
        countdown_text: str,
        group_color: str,
        urgency_color: str,
        urgency_strength: float,
        done_view: bool,
    ) -> None:
        super().__init__()
        self.event_data = event
        self.countdown_label = QLabel(countdown_text)
        self.countdown_label.setObjectName("LeftChip")
        self.title_label = QLabel(event.title)
        self.title_label.setObjectName("CardTitle")
        self.title_label.setWordWrap(True)
        self.due_label = QLabel(event.due_at.strftime("%Y-%m-%d %H:%M"))
        self.due_label.setObjectName("MetaChip")

        self._del_confirming = False
        self._del_timer = QTimer(self)
        self._del_timer.setSingleShot(True)
        self._del_timer.setInterval(3000)
        self._del_timer.timeout.connect(self._cancel_delete_confirm)

        self.setObjectName("EventCard")
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(7)

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(self.title_label, stretch=1)
        top.addWidget(self.countdown_label)

        if not done_view:
            edit_btn = QPushButton("编辑")
            edit_btn.setObjectName("CardEditBtn")
            edit_btn.clicked.connect(lambda: self.edit_clicked.emit(self.event_data.id))
            top.addWidget(edit_btn)

            done_btn = QPushButton("完成")
            done_btn.setObjectName("CardDoneBtn")
            done_btn.clicked.connect(lambda: self.done_clicked.emit(self.event_data.id))
            top.addWidget(done_btn)
        else:
            done_badge = QLabel("已完成")
            done_badge.setObjectName("DoneBadge")
            top.addWidget(done_badge)

        self._del_btn = QPushButton("删除")
        self._del_btn.setObjectName("CardDeleteBtn")
        self._del_btn.clicked.connect(self._handle_delete_click)
        top.addWidget(self._del_btn)
        root.addLayout(top)

        meta = QHBoxLayout()
        meta.setSpacing(6)
        group_chip = QLabel(event.group_name)
        group_chip.setObjectName("GroupChip")
        group_chip.setStyleSheet(
            f"color:#eff6ff;background:{group_color};border:1px solid {group_color};"
            "border-radius:8px;padding:2px 8px;"
        )
        meta.addWidget(group_chip)
        meta.addWidget(self.due_label)

        folder_btn = QPushButton("目录")
        folder_btn.setObjectName("CardFolderBtn")
        folder_btn.setEnabled(bool(event.folder_path))
        folder_btn.clicked.connect(lambda: self.open_folder_clicked.emit(self.event_data.id))
        meta.addWidget(folder_btn)
        meta.addStretch(1)
        root.addLayout(meta)

        if not done_view:
            bar = QProgressBar()
            bar.setObjectName("UrgencyBar")
            bar.setRange(0, 100)
            bar.setValue(max(6, min(100, int(round(urgency_strength * 100)))))
            bar.setTextVisible(False)
            bar.setFixedHeight(8)
            bar.setStyleSheet(
                """
                QProgressBar#UrgencyBar {
                    background: rgba(20, 30, 52, 0.65);
                    border: none;
                    border-radius: 4px;
                }
                QProgressBar#UrgencyBar::chunk {
                    border-radius: 4px;
                    background: """
                + urgency_color
                + """;
                }
                """
            )
            root.addWidget(bar)

    def refresh_time(self, text: str) -> None:
        self.countdown_label.setText(text)

    def _handle_delete_click(self) -> None:
        if not self._del_confirming:
            self._del_confirming = True
            self._del_btn.setText("确认?")
            self._del_btn.setObjectName("CardDeleteConfirmBtn")
            self._del_btn.style().unpolish(self._del_btn)
            self._del_btn.style().polish(self._del_btn)
            self._del_timer.start()
        else:
            self._del_timer.stop()
            self._del_confirming = False
            self.delete_clicked.emit(self.event_data.id)

    def _cancel_delete_confirm(self) -> None:
        self._del_confirming = False
        self._del_btn.setText("删除")
        self._del_btn.setObjectName("CardDeleteBtn")
        self._del_btn.style().unpolish(self._del_btn)
        self._del_btn.style().polish(self._del_btn)


class ReviewCard(QFrame):
    view_clicked = Signal(int)
    edit_clicked = Signal(int)
    delete_clicked = Signal(int)
    color_clicked = Signal(int)

    def __init__(self, entry: ReviewEntry) -> None:
        super().__init__()
        self.entry = entry
        self.setObjectName("ReviewCard")

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(7)

        top = QHBoxLayout()
        top.setSpacing(6)

        flag = QPushButton("重点")
        flag.setObjectName("ReviewFlagRed" if entry.status_color == "red" else "ReviewFlagBlue")
        flag.clicked.connect(lambda: self.color_clicked.emit(self.entry.id))
        top.addWidget(flag)

        date_label = QLabel(entry.review_date.strftime("%Y-%m-%d"))
        date_label.setObjectName("ReviewDate")
        top.addWidget(date_label)
        top.addStretch(1)

        view_btn = QPushButton("查看")
        view_btn.setObjectName("CardFolderBtn")
        view_btn.clicked.connect(lambda: self.view_clicked.emit(self.entry.id))
        top.addWidget(view_btn)

        edit_btn = QPushButton("编辑")
        edit_btn.setObjectName("CardEditBtn")
        edit_btn.clicked.connect(lambda: self.edit_clicked.emit(self.entry.id))
        top.addWidget(edit_btn)

        delete_btn = QPushButton("删除")
        delete_btn.setObjectName("CardDeleteBtn")
        delete_btn.clicked.connect(lambda: self.delete_clicked.emit(self.entry.id))
        top.addWidget(delete_btn)
        root.addLayout(top)

        summary = QLabel(entry.summary_line or "这一天暂未填写有效内容。")
        summary.setObjectName("ReviewSummary")
        summary.setWordWrap(True)
        root.addWidget(summary)
