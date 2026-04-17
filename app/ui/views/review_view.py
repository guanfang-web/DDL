from __future__ import annotations

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.ui.views.deadline_view import build_scroll_area
from app.ui.widgets import BulletTextEdit


class ReviewView(QWidget):
    def __init__(self, review_top_k: int) -> None:
        super().__init__()
        self.setObjectName("ReviewPage")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)
        root.setAlignment(Qt.AlignmentFlag.AlignTop)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)
        self.review_title_label = QLabel("TOP-0 复盘 (0)")
        self.review_title_label.setObjectName("SectionTitle")
        toolbar.addWidget(self.review_title_label)

        self.review_k_spin = QSpinBox()
        self.review_k_spin.setRange(1, 60)
        self.review_k_spin.setValue(review_top_k)
        self.review_k_spin.setFixedWidth(72)
        toolbar.addWidget(self.review_k_spin)
        toolbar.addStretch(1)

        self.review_new_btn = QPushButton("新建")
        self.review_new_btn.setObjectName("Subtle")
        toolbar.addWidget(self.review_new_btn)

        self.review_summary_btn = QPushButton("AI 总结")
        self.review_summary_btn.setObjectName("AccentWarn")
        toolbar.addWidget(self.review_summary_btn)
        root.addLayout(toolbar)

        self.review_editor = QFrame()
        self.review_editor.setObjectName("ReviewEditor")
        editor = QVBoxLayout(self.review_editor)
        editor.setContentsMargins(10, 10, 10, 10)
        editor.setSpacing(7)

        editor_head = QHBoxLayout()
        editor_head.setSpacing(6)
        self.review_date_input = QDateEdit()
        self.review_date_input.setCalendarPopup(True)
        self.review_date_input.setDisplayFormat("yyyy-MM-dd")
        self.review_date_input.setDate(QDate.currentDate())
        self.review_date_input.setMinimumWidth(148)
        editor_head.addWidget(self.review_date_input)

        self.review_flag_btn = QPushButton("重点")
        self.review_flag_btn.setObjectName("ReviewFlagBlue")
        editor_head.addWidget(self.review_flag_btn)
        editor_head.addStretch(1)

        self.review_save_btn = QPushButton("保存")
        editor_head.addWidget(self.review_save_btn)

        self.review_close_btn = QPushButton("返回")
        self.review_close_btn.setObjectName("Subtle")
        editor_head.addWidget(self.review_close_btn)
        editor.addLayout(editor_head)

        self.done_label = QLabel("今日完成")
        self.done_label.setObjectName("ReviewDoneTitle")
        editor.addWidget(self.done_label)
        self.review_done_text = BulletTextEdit()
        self.review_done_text.setObjectName("ReviewDoneEdit")
        self.review_done_text.set_accent_color("#38bdf8")
        self.review_done_text.setPlaceholderText("- 完成了 XX 的初稿\n- 卡在了 YY 问题上")
        editor.addWidget(self.review_done_text)

        self.plan_label = QLabel("明日计划")
        self.plan_label.setObjectName("ReviewPlanTitle")
        editor.addWidget(self.plan_label)
        self.review_plan_text = BulletTextEdit()
        self.review_plan_text.setObjectName("ReviewPlanEdit")
        self.review_plan_text.set_accent_color("#f59e0b")
        self.review_plan_text.setPlaceholderText("- 明天优先完成 XX\n- 需要联系 YY 确认")
        editor.addWidget(self.review_plan_text)

        self.ideas_label = QLabel("想法")
        self.ideas_label.setObjectName("ReviewIdeasTitle")
        editor.addWidget(self.ideas_label)
        self.review_ideas_text = BulletTextEdit()
        self.review_ideas_text.setObjectName("ReviewIdeasEdit")
        self.review_ideas_text.set_accent_color("#a78bfa")
        self.review_ideas_text.setPlaceholderText("- 新想法：可以用 XX 方式改进\n- 风险：ZZ 可能超期")
        editor.addWidget(self.review_ideas_text)

        self.review_editor.setVisible(False)
        self.review_save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self.review_editor)
        root.addWidget(self.review_editor)

        self.review_insight_label = QLabel("")
        self.review_insight_label.setObjectName("InsightLabel")
        self.review_insight_label.setWordWrap(True)
        self.review_insight_label.setVisible(False)
        root.addWidget(self.review_insight_label)

        self.review_scroll = build_scroll_area()
        self.review_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.review_layout = QVBoxLayout(self.review_scroll.widget())
        self.review_layout.setContentsMargins(2, 2, 2, 2)
        self.review_layout.setSpacing(6)
        self.review_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        root.addWidget(self.review_scroll)
