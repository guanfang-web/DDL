from __future__ import annotations

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class SettingsView(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("SettingsPage")

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 2)
        root.setSpacing(10)

        title = QLabel("Settings")
        title.setObjectName("SectionTitle")
        root.addWidget(title)

        hint = QLabel("Workspace, licensing, and commercial distribution controls.")
        hint.setWordWrap(True)
        hint.setObjectName("InsightLabel")
        root.addWidget(hint)

        self.workspace_card = QFrame()
        self.workspace_card.setObjectName("ReviewEditor")
        workspace_layout = QVBoxLayout(self.workspace_card)
        workspace_layout.setContentsMargins(14, 12, 14, 12)
        workspace_layout.setSpacing(8)

        workspace_title = QLabel("Workspace")
        workspace_title.setObjectName("SectionTitle")
        workspace_layout.addWidget(workspace_title)

        self.workspace_path_label = QLabel("--")
        self.workspace_path_label.setWordWrap(True)
        self.workspace_path_label.setObjectName("InsightLabel")
        workspace_layout.addWidget(self.workspace_path_label)

        workspace_actions = QHBoxLayout()
        workspace_actions.setSpacing(8)
        self.workspace_change_btn = QPushButton("Change Root")
        workspace_actions.addWidget(self.workspace_change_btn)
        workspace_actions.addStretch(1)
        workspace_layout.addLayout(workspace_actions)
        root.addWidget(self.workspace_card)

        self.license_card = QFrame()
        self.license_card.setObjectName("ReviewEditor")
        license_layout = QVBoxLayout(self.license_card)
        license_layout.setContentsMargins(14, 12, 14, 12)
        license_layout.setSpacing(8)

        license_title = QLabel("License")
        license_title.setObjectName("SectionTitle")
        license_layout.addWidget(license_title)

        self.license_status_label = QLabel("Status: --")
        self.license_status_label.setWordWrap(True)
        self.license_status_label.setObjectName("InsightLabel")
        license_layout.addWidget(self.license_status_label)

        self.license_device_label = QLabel("Device ID: --")
        self.license_device_label.setWordWrap(True)
        self.license_device_label.setObjectName("MetaChip")
        license_layout.addWidget(self.license_device_label)

        self.license_features_label = QLabel("Features: --")
        self.license_features_label.setWordWrap(True)
        self.license_features_label.setObjectName("MetaChip")
        license_layout.addWidget(self.license_features_label)

        self.license_code_input = QLineEdit()
        self.license_code_input.setPlaceholderText("Enter license code")
        license_layout.addWidget(self.license_code_input)

        license_actions = QHBoxLayout()
        license_actions.setSpacing(8)
        self.license_activate_btn = QPushButton("Activate")
        license_actions.addWidget(self.license_activate_btn)
        self.license_refresh_btn = QPushButton("Refresh")
        self.license_refresh_btn.setObjectName("Subtle")
        license_actions.addWidget(self.license_refresh_btn)
        license_actions.addStretch(1)
        license_layout.addLayout(license_actions)

        self.license_log_box = QTextEdit()
        self.license_log_box.setReadOnly(True)
        self.license_log_box.setPlaceholderText("Activation and refresh messages will appear here.")
        self.license_log_box.setFixedHeight(96)
        license_layout.addWidget(self.license_log_box)
        root.addWidget(self.license_card)

        self.distribution_card = QFrame()
        self.distribution_card.setObjectName("ReviewEditor")
        distribution_layout = QVBoxLayout(self.distribution_card)
        distribution_layout.setContentsMargins(14, 12, 14, 12)
        distribution_layout.setSpacing(8)

        distribution_title = QLabel("Commercial Distribution")
        distribution_title.setObjectName("SectionTitle")
        distribution_layout.addWidget(distribution_title)

        self.distribution_hint_label = QLabel(
            "Bundle `license_public.pem` with the client build and keep `license_private.pem` only on your server."
        )
        self.distribution_hint_label.setWordWrap(True)
        self.distribution_hint_label.setObjectName("InsightLabel")
        distribution_layout.addWidget(self.distribution_hint_label)
        root.addWidget(self.distribution_card)

        root.addStretch(1)

    def set_workspace_path(self, path_text: str) -> None:
        self.workspace_path_label.setText(path_text)
        self.workspace_path_label.setToolTip(path_text)

    def set_license_snapshot(
        self,
        *,
        status_text: str,
        device_id: str,
        feature_text: str,
        license_code: str,
    ) -> None:
        self.license_status_label.setText(status_text)
        self.license_device_label.setText(f"Device ID: {device_id}")
        self.license_device_label.setToolTip(device_id)
        self.license_features_label.setText(f"Features: {feature_text}")
        self.license_code_input.setText(license_code)

    def append_license_log(self, text: str) -> None:
        self.license_log_box.append(text)
