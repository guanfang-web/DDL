from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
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

        title = QLabel("设置")
        title.setObjectName("SectionTitle")
        root.addWidget(title)

        # ── AI 服务 ────────────────────────────────────────────────────
        self.ai_card = QFrame()
        self.ai_card.setObjectName("ReviewEditor")
        ai_layout = QVBoxLayout(self.ai_card)
        ai_layout.setContentsMargins(14, 12, 14, 12)
        ai_layout.setSpacing(8)

        ai_title = QLabel("AI 服务")
        ai_title.setObjectName("SectionTitle")
        ai_layout.addWidget(ai_title)

        self.ai_key_label = QLabel("API Key：未配置")
        self.ai_key_label.setWordWrap(True)
        self.ai_key_label.setObjectName("InsightLabel")
        ai_layout.addWidget(self.ai_key_label)

        ai_actions = QHBoxLayout()
        ai_actions.setSpacing(8)
        self.ai_test_btn = QPushButton("测试连接")
        self.ai_test_btn.setObjectName("Subtle")
        ai_actions.addWidget(self.ai_test_btn)
        ai_actions.addStretch(1)
        ai_layout.addLayout(ai_actions)
        root.addWidget(self.ai_card)

        # ── 外观 ────────────────────────────────────────────────────────
        self.appearance_card = QFrame()
        self.appearance_card.setObjectName("ReviewEditor")
        appearance_layout = QVBoxLayout(self.appearance_card)
        appearance_layout.setContentsMargins(14, 12, 14, 12)
        appearance_layout.setSpacing(8)

        appearance_title = QLabel("外观")
        appearance_title.setObjectName("SectionTitle")
        appearance_layout.addWidget(appearance_title)

        theme_row = QHBoxLayout()
        theme_row.setSpacing(8)
        theme_label = QLabel("主题")
        theme_label.setObjectName("InsightLabel")
        theme_row.addWidget(theme_label)
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["跟随系统", "深色", "浅色"])
        self.theme_combo.setToolTip("切换界面配色主题；跟随系统时在 Windows 浅色模式下自动切换")
        theme_row.addWidget(self.theme_combo, stretch=1)
        appearance_layout.addLayout(theme_row)
        root.addWidget(self.appearance_card)

        # ── 工作区 ─────────────────────────────────────────────────────
        self.workspace_card = QFrame()
        self.workspace_card.setObjectName("ReviewEditor")
        workspace_layout = QVBoxLayout(self.workspace_card)
        workspace_layout.setContentsMargins(14, 12, 14, 12)
        workspace_layout.setSpacing(8)

        workspace_title = QLabel("工作区")
        workspace_title.setObjectName("SectionTitle")
        workspace_layout.addWidget(workspace_title)

        self.workspace_path_label = QLabel("--")
        self.workspace_path_label.setWordWrap(True)
        self.workspace_path_label.setObjectName("InsightLabel")
        workspace_layout.addWidget(self.workspace_path_label)

        workspace_actions = QHBoxLayout()
        workspace_actions.setSpacing(8)
        self.workspace_change_btn = QPushButton("更改根目录")
        workspace_actions.addWidget(self.workspace_change_btn)
        workspace_actions.addStretch(1)
        workspace_layout.addLayout(workspace_actions)
        root.addWidget(self.workspace_card)

        # ── 授权 ───────────────────────────────────────────────────────
        self.license_card = QFrame()
        self.license_card.setObjectName("ReviewEditor")
        license_layout = QVBoxLayout(self.license_card)
        license_layout.setContentsMargins(14, 12, 14, 12)
        license_layout.setSpacing(8)

        license_title = QLabel("授权")
        license_title.setObjectName("SectionTitle")
        license_layout.addWidget(license_title)

        self.license_status_label = QLabel("状态：--")
        self.license_status_label.setWordWrap(True)
        self.license_status_label.setObjectName("InsightLabel")
        license_layout.addWidget(self.license_status_label)

        self.license_device_label = QLabel("设备 ID：--")
        self.license_device_label.setWordWrap(True)
        self.license_device_label.setObjectName("MetaChip")
        license_layout.addWidget(self.license_device_label)

        self.license_features_label = QLabel("功能：--")
        self.license_features_label.setWordWrap(True)
        self.license_features_label.setObjectName("MetaChip")
        license_layout.addWidget(self.license_features_label)

        self.license_code_input = QLineEdit()
        self.license_code_input.setPlaceholderText("输入授权码")
        license_layout.addWidget(self.license_code_input)

        license_actions = QHBoxLayout()
        license_actions.setSpacing(8)
        self.paste_license_btn = QPushButton("粘贴授权码")
        self.paste_license_btn.setObjectName("Subtle")
        license_actions.addWidget(self.paste_license_btn)
        self.license_activate_btn = QPushButton("激活")
        license_actions.addWidget(self.license_activate_btn)
        self.license_refresh_btn = QPushButton("刷新")
        self.license_refresh_btn.setObjectName("Subtle")
        license_actions.addWidget(self.license_refresh_btn)
        self.copy_device_id_btn = QPushButton("复制设备 ID")
        self.copy_device_id_btn.setObjectName("Subtle")
        license_actions.addWidget(self.copy_device_id_btn)
        license_actions.addStretch(1)
        license_layout.addLayout(license_actions)

        self.license_log_box = QTextEdit()
        self.license_log_box.setReadOnly(True)
        self.license_log_box.setPlaceholderText("激活和刷新消息将在此显示。")
        self.license_log_box.setFixedHeight(80)
        license_layout.addWidget(self.license_log_box)
        root.addWidget(self.license_card)

        # ── 数据备份 ───────────────────────────────────────────────────
        self.backup_card = QFrame()
        self.backup_card.setObjectName("ReviewEditor")
        backup_layout = QVBoxLayout(self.backup_card)
        backup_layout.setContentsMargins(14, 12, 14, 12)
        backup_layout.setSpacing(8)

        backup_title = QLabel("数据备份")
        backup_title.setObjectName("SectionTitle")
        backup_layout.addWidget(backup_title)

        self.backup_hint_label = QLabel(
            "每次启动自动备份至 ddls.db.bak；每日首次启动创建带日期备份，保留最近 7 份。"
        )
        self.backup_hint_label.setWordWrap(True)
        self.backup_hint_label.setObjectName("InsightLabel")
        backup_layout.addWidget(self.backup_hint_label)

        backup_actions = QHBoxLayout()
        backup_actions.setSpacing(8)
        self.backup_now_btn = QPushButton("立即备份")
        backup_actions.addWidget(self.backup_now_btn)
        self.backup_open_dir_btn = QPushButton("打开备份目录")
        self.backup_open_dir_btn.setObjectName("Subtle")
        backup_actions.addWidget(self.backup_open_dir_btn)
        self.purge_deleted_btn = QPushButton("清理已删除")
        self.purge_deleted_btn.setObjectName("AccentWarn")
        self.purge_deleted_btn.setToolTip("永久删除 30 天前软删除的事件（不可恢复）")
        backup_actions.addWidget(self.purge_deleted_btn)
        backup_actions.addStretch(1)
        backup_layout.addLayout(backup_actions)
        root.addWidget(self.backup_card)

        # ── 商业分发说明 ────────────────────────────────────────────────
        self.distribution_card = QFrame()
        self.distribution_card.setObjectName("ReviewEditor")
        distribution_layout = QVBoxLayout(self.distribution_card)
        distribution_layout.setContentsMargins(14, 12, 14, 12)
        distribution_layout.setSpacing(8)

        distribution_title = QLabel("商业分发")
        distribution_title.setObjectName("SectionTitle")
        distribution_layout.addWidget(distribution_title)

        self.distribution_hint_label = QLabel(
            "将 `license_public.pem` 随客户端分发，`license_private.pem` 仅保留在服务端。"
        )
        self.distribution_hint_label.setWordWrap(True)
        self.distribution_hint_label.setObjectName("InsightLabel")
        distribution_layout.addWidget(self.distribution_hint_label)
        root.addWidget(self.distribution_card)

        root.addStretch(1)

    def set_current_theme(self, pref: str) -> None:
        """Set the theme combo selection without triggering its signal."""
        mapping = {"system": 0, "dark": 1, "light": 2}
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentIndex(mapping.get(pref, 0))
        self.theme_combo.blockSignals(False)

    def set_workspace_path(self, path_text: str) -> None:
        self.workspace_path_label.setText(path_text)
        self.workspace_path_label.setToolTip(path_text)

    def set_ai_key_status(self, key_prefix: str) -> None:
        if key_prefix:
            self.ai_key_label.setText(f"API Key：{key_prefix}... (已配置)")
        else:
            self.ai_key_label.setText("API Key：未配置，请在 .env 中设置 DMX_API_KEY")

    def set_license_snapshot(
        self,
        *,
        status_text: str,
        device_id: str,
        feature_text: str,
        license_code: str,
    ) -> None:
        self.license_status_label.setText(status_text)
        self.license_device_label.setText(f"设备 ID：{device_id}")
        self.license_device_label.setToolTip(device_id)
        self.license_features_label.setText(f"功能：{feature_text}")
        self.license_code_input.setText(license_code)

    def append_license_log(self, text: str) -> None:
        self.license_log_box.append(text)
