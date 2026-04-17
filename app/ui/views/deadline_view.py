from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
    QFrame,
)
from PySide6.QtCore import Qt


def build_scroll_area() -> QScrollArea:
    area = QScrollArea()
    area.setObjectName("CardArea")
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    inner = QFrame()
    inner.setObjectName("CardAreaInner")
    area.setWidget(inner)
    return area


class DeadlineView(QWidget):
    def __init__(self, deadline_top_k: int) -> None:
        super().__init__()
        self.setObjectName("DeadlinePage")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)
        root.setAlignment(Qt.AlignmentFlag.AlignTop)

        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("事件名称，如：论文提交")
        add_row.addWidget(self.title_input, stretch=4)

        self.ddl_input = QLineEdit()
        self.ddl_input.setPlaceholderText("截止时间：3-20-14（3月20日14时）")
        add_row.addWidget(self.ddl_input, stretch=3)

        self.add_btn = QPushButton("+")
        add_row.addWidget(self.add_btn)

        self.cancel_edit_btn = QPushButton("取消")
        self.cancel_edit_btn.setObjectName("Subtle")
        self.cancel_edit_btn.setVisible(False)
        add_row.addWidget(self.cancel_edit_btn)
        root.addLayout(add_row)

        self.ddl_preview_label = QLabel("")
        self.ddl_preview_label.setObjectName("DDLPreview")
        self.ddl_preview_label.setVisible(False)
        root.addWidget(self.ddl_preview_label)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)
        self.deadline_title_label = QLabel("TOP-0 (0)")
        self.deadline_title_label.setObjectName("SectionTitle")
        toolbar.addWidget(self.deadline_title_label)

        self.deadline_k_spin = QSpinBox()
        self.deadline_k_spin.setRange(1, 50)
        self.deadline_k_spin.setValue(deadline_top_k)
        self.deadline_k_spin.setFixedWidth(76)
        toolbar.addWidget(self.deadline_k_spin)
        toolbar.addStretch(1)

        self.sync_btn = QPushButton("同步")
        self.sync_btn.setObjectName("Subtle")
        toolbar.addWidget(self.sync_btn)

        self.plan_btn = QPushButton("规划")
        self.plan_btn.setObjectName("AccentWarn")
        toolbar.addWidget(self.plan_btn)
        root.addLayout(toolbar)

        self.deadline_open_scroll = build_scroll_area()
        self.deadline_open_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.deadline_open_layout = QVBoxLayout(self.deadline_open_scroll.widget())
        self.deadline_open_layout.setContentsMargins(2, 2, 2, 2)
        self.deadline_open_layout.setSpacing(6)
        self.deadline_open_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        root.addWidget(self.deadline_open_scroll)

        self.done_section = QWidget()
        done_lay = QVBoxLayout(self.done_section)
        done_lay.setContentsMargins(0, 0, 0, 0)
        done_lay.setSpacing(6)

        done_head = QHBoxLayout()
        self.done_toggle_btn = QPushButton("已完成 (0) >")
        self.done_toggle_btn.setObjectName("Subtle")
        done_head.addWidget(self.done_toggle_btn)
        done_head.addStretch(1)
        done_lay.addLayout(done_head)

        self.done_scroll = build_scroll_area()
        self.done_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.done_layout = QVBoxLayout(self.done_scroll.widget())
        self.done_layout.setContentsMargins(2, 2, 2, 2)
        self.done_layout.setSpacing(6)
        self.done_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        done_lay.addWidget(self.done_scroll)
        root.addWidget(self.done_section)

        self.deadline_insight_label = QLabel("")
        self.deadline_insight_label.setObjectName("InsightLabel")
        self.deadline_insight_label.setWordWrap(True)
        self.deadline_insight_label.setVisible(False)
        root.addWidget(self.deadline_insight_label)
