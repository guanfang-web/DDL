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


class LicenseDialog(QDialog):
    def __init__(self, runtime: LicenseRuntimeState, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("DDL Guardian License")
        self.setModal(True)
        self.resize(460, 320)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        title = QLabel("License Activation")
        title.setObjectName("SectionTitle")
        root.addWidget(title)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        self.license_code_input = QLineEdit()
        self.license_code_input.setPlaceholderText("Enter license code")
        root.addWidget(self.license_code_input)

        actions = QHBoxLayout()
        self.activate_btn = QPushButton("Activate")
        actions.addWidget(self.activate_btn)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setObjectName("Subtle")
        actions.addWidget(self.refresh_btn)
        actions.addStretch(1)
        self.close_btn = QPushButton("Close")
        self.close_btn.setObjectName("Subtle")
        actions.addWidget(self.close_btn)
        root.addLayout(actions)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setPlaceholderText("Activation and refresh messages will appear here.")
        root.addWidget(self.log_box, stretch=1)

        self.close_btn.clicked.connect(self.reject)
        self.set_runtime(runtime)

    def set_runtime(self, runtime: LicenseRuntimeState) -> None:
        expires = runtime.expires_at.isoformat(sep=" ", timespec="minutes") if runtime.expires_at else "--"
        self.status_label.setText(
            f"Status: {runtime.status}\nEdition: {runtime.edition}\nExpires: {expires}\n{runtime.message}"
        )

    def append_log(self, text: str) -> None:
        self.log_box.append(text)

    def set_license_code(self, value: str) -> None:
        self.license_code_input.setText(value)
