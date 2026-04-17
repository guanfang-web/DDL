from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from app.models import LicenseRuntimeState


def _display_status(status: str) -> str:
    return {
        "active": "已激活",
        "trial": "试用中",
        "expired": "已过期",
        "invalid": "无效",
    }.get(status, status)


def _display_edition(edition: str) -> str:
    return {
        "Trial": "试用版",
        "Invalid": "无效授权",
        "Pro": "专业版",
        "Standard": "标准版",
        "Enterprise": "企业版",
    }.get(edition, edition)


class LicenseDialog(QDialog):
    def __init__(self, runtime: LicenseRuntimeState, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("授权管理")
        self.setModal(True)
        self.resize(460, 320)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        title = QLabel("授权激活")
        title.setObjectName("SectionTitle")
        root.addWidget(title)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        self.license_code_input = QLineEdit()
        self.license_code_input.setPlaceholderText("请输入授权码")
        root.addWidget(self.license_code_input)

        actions = QHBoxLayout()
        self.paste_btn = QPushButton("粘贴")
        self.paste_btn.setObjectName("Subtle")
        actions.addWidget(self.paste_btn)
        self.activate_btn = QPushButton("激活")
        actions.addWidget(self.activate_btn)
        self.refresh_btn = QPushButton("刷新")
        self.refresh_btn.setObjectName("Subtle")
        actions.addWidget(self.refresh_btn)
        actions.addStretch(1)
        self.close_btn = QPushButton("关闭")
        self.close_btn.setObjectName("Subtle")
        actions.addWidget(self.close_btn)
        root.addLayout(actions)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setPlaceholderText("激活和刷新消息将在此显示。")
        root.addWidget(self.log_box, stretch=1)

        self.close_btn.clicked.connect(self.reject)
        self.set_runtime(runtime)

    def set_runtime(self, runtime: LicenseRuntimeState) -> None:
        expires = runtime.expires_at.isoformat(sep=" ", timespec="minutes") if runtime.expires_at else "--"
        self.status_label.setText(
            f"状态：{_display_status(runtime.status)}\n"
            f"版本：{_display_edition(runtime.edition)}\n"
            f"到期：{expires}\n"
            f"{runtime.message}"
        )

    def append_log(self, text: str) -> None:
        self.log_box.append(text)

    def set_license_code(self, value: str) -> None:
        self.license_code_input.setText(value)
