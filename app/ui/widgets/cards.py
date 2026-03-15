from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from app.models import Event, ReviewEntry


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

        self.setObjectName("EventCard")
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(7)

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(self.title_label, stretch=1)
        top.addWidget(self.countdown_label)

        if not done_view:
            edit_btn = QPushButton("Edit")
            edit_btn.setObjectName("CardEditBtn")
            edit_btn.clicked.connect(lambda: self.edit_clicked.emit(self.event_data.id))
            top.addWidget(edit_btn)

            done_btn = QPushButton("Done")
            done_btn.setObjectName("CardDoneBtn")
            done_btn.clicked.connect(lambda: self.done_clicked.emit(self.event_data.id))
            top.addWidget(done_btn)
        else:
            done_badge = QLabel("Completed")
            done_badge.setObjectName("DoneBadge")
            top.addWidget(done_badge)

        del_btn = QPushButton("Del")
        del_btn.setObjectName("CardDeleteBtn")
        del_btn.clicked.connect(lambda: self.delete_clicked.emit(self.event_data.id))
        top.addWidget(del_btn)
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

        folder_btn = QPushButton("Dir")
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

        flag = QPushButton("FLAG")
        flag.setObjectName("ReviewFlagRed" if entry.status_color == "red" else "ReviewFlagBlue")
        flag.clicked.connect(lambda: self.color_clicked.emit(self.entry.id))
        top.addWidget(flag)

        date_label = QLabel(entry.review_date.strftime("%Y-%m-%d"))
        date_label.setObjectName("ReviewDate")
        top.addWidget(date_label)
        top.addStretch(1)

        view_btn = QPushButton("View")
        view_btn.setObjectName("CardFolderBtn")
        view_btn.clicked.connect(lambda: self.view_clicked.emit(self.entry.id))
        top.addWidget(view_btn)

        edit_btn = QPushButton("Edit")
        edit_btn.setObjectName("CardEditBtn")
        edit_btn.clicked.connect(lambda: self.edit_clicked.emit(self.entry.id))
        top.addWidget(edit_btn)

        delete_btn = QPushButton("Del")
        delete_btn.setObjectName("CardDeleteBtn")
        delete_btn.clicked.connect(lambda: self.delete_clicked.emit(self.entry.id))
        top.addWidget(delete_btn)
        root.addLayout(top)

        summary = QLabel(entry.summary_line or "这一天暂未填写有效内容。")
        summary.setObjectName("ReviewSummary")
        summary.setWordWrap(True)
        root.addWidget(summary)
