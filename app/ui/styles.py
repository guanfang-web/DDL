from __future__ import annotations

# ---------------------------------------------------------------------------
# Application-wide base style (applied to QApplication)
# Font size constants (for reference):
#   FONT_TITLE   = 14px  (QLabel#Nearest)
#   FONT_BODY    = 12px  (QWidget default)
#   FONT_CAPTION = 10-11px (QLabel#Stats, QLabel#ModeLabel)
# ---------------------------------------------------------------------------

APP_STYLE = """
QWidget {
    font-family: 'Microsoft YaHei UI', 'Segoe UI';
    font-size: 13px;
    color: #0f172a;
}
QMessageBox {
    background-color: #ffffff;
}
"""

# ---------------------------------------------------------------------------
# Dark theme  (deep-navy palette)
# ---------------------------------------------------------------------------

_DARK = """
QWidget#FloatingRoot {
    background: transparent;
}
QWidget {
    color: #dbeafe;
    font-family: 'Microsoft YaHei UI', 'Segoe UI';
    font-size: 12px;
}
QFrame#BallCard {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #08121f,
        stop:1 #112f4d
    );
    border: 1px solid rgba(147, 197, 253, 0.10);
    border-radius: 44px;
}
QLabel#BallCountdown {
    color: #f8fafc;
    font-size: 18px;
    font-weight: 800;
}
QLabel#BallCaption {
    color: #93c5fd;
    font-size: 10px;
    letter-spacing: 1px;
}
QFrame#FloatCard {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #09131f,
        stop:0.6 #11233d,
        stop:1 #14324b
    );
    border: 1px solid rgba(147, 197, 253, 0.04);
    border-radius: 18px;
}
QWidget#DeadlinePage, QWidget#ReviewPage {
    background: transparent;
}
QLabel#Nearest {
    color: #f8fafc;
    font-size: 14px;
    font-weight: 700;
}
QLabel#DueChip {
    color: #e0f2fe;
    background: #0d1d31;
    border: 1px solid rgba(147, 197, 253, 0.10);
    border-radius: 10px;
    padding: 4px 10px;
}
QLabel#Loading {
    color: #99f6e4;
    background: rgba(13, 148, 136, 0.18);
    border: 1px solid rgba(45, 212, 191, 0.22);
    border-radius: 10px;
    padding: 4px 10px;
}
QLineEdit, QDateEdit, QPlainTextEdit, QSpinBox {
    background: #091224;
    color: #eff6ff;
    border: 1px solid rgba(148, 163, 184, 0.14);
    border-radius: 10px;
    padding: 6px 9px;
    selection-background-color: #2563eb;
}
QPlainTextEdit {
    padding: 8px 10px;
    line-height: 1.45em;
}
QPlainTextEdit#ReviewDoneEdit {
    border: 1px solid rgba(56, 189, 248, 0.26);
    background: rgba(8, 18, 36, 0.96);
}
QPlainTextEdit#ReviewDoneEdit:focus {
    border: 1px solid rgba(56, 189, 248, 0.58);
    background: rgba(10, 22, 40, 0.98);
}
QPlainTextEdit#ReviewPlanEdit {
    border: 1px solid rgba(245, 158, 11, 0.24);
    background: rgba(14, 18, 30, 0.96);
}
QPlainTextEdit#ReviewPlanEdit:focus {
    border: 1px solid rgba(245, 158, 11, 0.56);
    background: rgba(18, 22, 34, 0.98);
}
QPlainTextEdit#ReviewIdeasEdit {
    border: 1px solid rgba(167, 139, 250, 0.24);
    background: rgba(12, 16, 34, 0.96);
}
QPlainTextEdit#ReviewIdeasEdit:focus {
    border: 1px solid rgba(167, 139, 250, 0.56);
    background: rgba(15, 19, 38, 0.98);
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 14px;
    border: none;
    background: transparent;
}
QComboBox {
    background: #0b1830;
    color: #e2e8f0;
    border: 1px solid rgba(148, 163, 184, 0.14);
    border-radius: 10px;
    padding: 5px 9px;
    selection-background-color: #1d4ed8;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background: #0b1830;
    color: #e2e8f0;
    border: 1px solid rgba(148, 163, 184, 0.20);
    selection-background-color: #1d4ed8;
    selection-color: #eff6ff;
    outline: none;
}
QPushButton {
    background: #37a9e2;
    color: #08253a;
    border: none;
    border-radius: 10px;
    padding: 6px 10px;
    font-weight: 700;
}
QPushButton:hover {
    background: #59c3f3;
}
QPushButton#Subtle {
    background: #0b1830;
    color: #e2e8f0;
    border: 1px solid rgba(148, 163, 184, 0.08);
}
QPushButton#Subtle:hover {
    background: #12203b;
}
QPushButton#AccentWarn {
    background: #72401f;
    color: #fef3c7;
    border: 1px solid rgba(245, 158, 11, 0.10);
}
QPushButton#AccentWarn:hover {
    background: #8a4b24;
}
QPushButton#ModeSwitchDeadline {
    background: #1f55cc;
    color: #eff6ff;
    border: 1px solid rgba(125, 181, 255, 0.20);
}
QPushButton#ModeSwitchDeadline:hover {
    background: #2a67e0;
}
QPushButton#ModeSwitchReview {
    background: #0f766e;
    color: #ecfeff;
    border: 1px solid rgba(94, 234, 212, 0.18);
}
QPushButton#ModeSwitchReview:hover {
    background: #12958a;
}
QPushButton#SettingsBtnActive {
    background: #6d3f18;
    color: #fef3c7;
    border: 1px solid rgba(245, 158, 11, 0.20);
}
QPushButton#SettingsBtnActive:hover {
    background: #8a5220;
}
QLabel#SectionTitle {
    color: #bfdbfe;
    font-size: 12px;
    font-weight: 700;
}
QLabel#ReviewDoneTitle {
    color: #7dd3fc;
    font-size: 12px;
    font-weight: 800;
}
QLabel#ReviewPlanTitle {
    color: #fbbf24;
    font-size: 12px;
    font-weight: 800;
}
QLabel#ReviewIdeasTitle {
    color: #c4b5fd;
    font-size: 12px;
    font-weight: 800;
}
QLabel#Status {
    border-radius: 10px;
    padding: 5px 9px;
}
QScrollArea#CardArea {
    border: none;
    background: transparent;
}
QFrame#CardAreaInner {
    background: transparent;
}
QFrame#EventCard, QFrame#ReviewCard {
    background: #10213a;
    border: 1px solid rgba(148, 163, 184, 0.08);
    border-radius: 14px;
}
QFrame#ReviewEditor {
    background: #0f1e34;
    border: 1px solid rgba(148, 163, 184, 0.10);
    border-radius: 14px;
}
QLabel#CardTitle {
    color: #f8fafc;
    font-size: 12px;
    font-weight: 700;
}
QLabel#LeftChip {
    color: #fef3c7;
    background: rgba(120, 53, 15, 0.58);
    border: 1px solid rgba(245, 158, 11, 0.16);
    border-radius: 8px;
    padding: 2px 8px;
}
QLabel#MetaChip, QLabel#ReviewDate {
    color: #cbd5e1;
    background: #17253b;
    border: 1px solid rgba(148, 163, 184, 0.10);
    border-radius: 8px;
    padding: 2px 8px;
}
QLabel#DoneBadge {
    color: #bbf7d0;
    background: rgba(20, 83, 45, 0.62);
    border: 1px solid rgba(34, 197, 94, 0.14);
    border-radius: 8px;
    padding: 2px 8px;
}
QLabel#InsightLabel {
    color: #dbeafe;
    background: #14243b;
    border: 1px solid rgba(148, 163, 184, 0.10);
    border-radius: 10px;
    padding: 6px 9px;
}
QLabel#ReviewSummary {
    color: #dbeafe;
    line-height: 1.3em;
}
QPushButton#CardEditBtn {
    background: #2949b7;
    color: #dbeafe;
}
QPushButton#CardDoneBtn {
    background: #1d6a44;
    color: #dcfce7;
}
QPushButton#CardDeleteBtn {
    background: #7f2933;
    color: #ffe4e6;
}
QPushButton#CardFolderBtn {
    background: #0c1830;
    color: #bfdbfe;
    border: 1px solid rgba(96, 165, 250, 0.08);
}
QPushButton#ReviewFlagBlue {
    background: #2757cd;
    color: #dbeafe;
}
QPushButton#ReviewFlagRed {
    background: #b62b2b;
    color: #fee2e2;
}
QLabel#Stats {
    color: #93c5fd;
    font-size: 11px;
}
QLabel#GroupHeaderLabel {
    color: #94a3b8;
    font-size: 11px;
    font-weight: 700;
    background: transparent;
    border: none;
    padding: 0px;
}
QLabel#ModeLabel {
    color: #475569;
    font-size: 10px;
    padding: 0px 2px;
}
QLabel#EmptyState {
    color: #475569;
    font-size: 12px;
    padding: 22px 12px;
}
QLabel#DDLPreview {
    color: #34d399;
    font-size: 11px;
    padding: 1px 6px;
    background: transparent;
    border: none;
}
QLabel#DDLPreviewWarn {
    color: #f97316;
    font-size: 11px;
    padding: 1px 6px;
    background: transparent;
    border: none;
}
QLabel#DDLPreviewError {
    color: #f87171;
    font-size: 11px;
    padding: 1px 6px;
    background: transparent;
    border: none;
}
QPushButton#UndoBtn {
    background: #1e3a4a;
    color: #d1fae5;
    border: 1px solid rgba(52, 211, 153, 0.28);
    font-size: 11px;
    padding: 4px 8px;
}
QPushButton#UndoBtn:hover {
    background: #254a5e;
}
QPushButton#CardDeleteConfirmBtn {
    background: #b91c1c;
    color: #fee2e2;
    border: 1px solid rgba(239, 68, 68, 0.40);
}
QPushButton#CardDeleteConfirmBtn:hover {
    background: #dc2626;
}
"""

# ---------------------------------------------------------------------------
# Light theme  (white / slate palette)
# ---------------------------------------------------------------------------

_LIGHT = """
QWidget#FloatingRoot {
    background: transparent;
}
QWidget {
    color: #1e293b;
    font-family: 'Microsoft YaHei UI', 'Segoe UI';
    font-size: 12px;
}
QFrame#BallCard {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #dbeafe,
        stop:1 #eff6ff
    );
    border: 1px solid rgba(59, 130, 246, 0.25);
    border-radius: 44px;
}
QLabel#BallCountdown {
    color: #1e40af;
    font-size: 18px;
    font-weight: 800;
}
QLabel#BallCaption {
    color: #3b82f6;
    font-size: 10px;
    letter-spacing: 1px;
}
QFrame#FloatCard {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #f8fafc,
        stop:0.6 #f1f5f9,
        stop:1 #e8ecf2
    );
    border: 1px solid rgba(148, 163, 184, 0.28);
    border-radius: 18px;
}
QWidget#DeadlinePage, QWidget#ReviewPage {
    background: transparent;
}
QLabel#Nearest {
    color: #0f172a;
    font-size: 14px;
    font-weight: 700;
}
QLabel#DueChip {
    color: #1d4ed8;
    background: #dbeafe;
    border: 1px solid rgba(59, 130, 246, 0.22);
    border-radius: 10px;
    padding: 4px 10px;
}
QLabel#Loading {
    color: #0f766e;
    background: rgba(204, 251, 241, 0.85);
    border: 1px solid rgba(20, 184, 166, 0.35);
    border-radius: 10px;
    padding: 4px 10px;
}
QLineEdit, QDateEdit, QPlainTextEdit, QSpinBox {
    background: #ffffff;
    color: #0f172a;
    border: 1px solid rgba(148, 163, 184, 0.40);
    border-radius: 10px;
    padding: 6px 9px;
    selection-background-color: #3b82f6;
}
QPlainTextEdit {
    padding: 8px 10px;
    line-height: 1.45em;
}
QPlainTextEdit#ReviewDoneEdit {
    border: 1px solid rgba(56, 189, 248, 0.45);
    background: #f0f9ff;
}
QPlainTextEdit#ReviewDoneEdit:focus {
    border: 1px solid rgba(56, 189, 248, 0.75);
    background: #e0f2fe;
}
QPlainTextEdit#ReviewPlanEdit {
    border: 1px solid rgba(245, 158, 11, 0.40);
    background: #fffbeb;
}
QPlainTextEdit#ReviewPlanEdit:focus {
    border: 1px solid rgba(245, 158, 11, 0.70);
    background: #fef3c7;
}
QPlainTextEdit#ReviewIdeasEdit {
    border: 1px solid rgba(167, 139, 250, 0.40);
    background: #faf5ff;
}
QPlainTextEdit#ReviewIdeasEdit:focus {
    border: 1px solid rgba(167, 139, 250, 0.70);
    background: #f3e8ff;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 14px;
    border: none;
    background: transparent;
}
QComboBox {
    background: #ffffff;
    color: #1e293b;
    border: 1px solid rgba(148, 163, 184, 0.40);
    border-radius: 10px;
    padding: 5px 9px;
    selection-background-color: #3b82f6;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background: #ffffff;
    color: #1e293b;
    border: 1px solid rgba(148, 163, 184, 0.30);
    selection-background-color: #dbeafe;
    selection-color: #1d4ed8;
    outline: none;
}
QPushButton {
    background: #3b82f6;
    color: #ffffff;
    border: none;
    border-radius: 10px;
    padding: 6px 10px;
    font-weight: 700;
}
QPushButton:hover {
    background: #2563eb;
}
QPushButton#Subtle {
    background: #f1f5f9;
    color: #334155;
    border: 1px solid rgba(148, 163, 184, 0.32);
}
QPushButton#Subtle:hover {
    background: #e2e8f0;
}
QPushButton#AccentWarn {
    background: #d97706;
    color: #fffbeb;
    border: none;
}
QPushButton#AccentWarn:hover {
    background: #b45309;
}
QPushButton#ModeSwitchDeadline {
    background: #dbeafe;
    color: #1d4ed8;
    border: 1px solid rgba(59, 130, 246, 0.30);
}
QPushButton#ModeSwitchDeadline:hover {
    background: #bfdbfe;
}
QPushButton#ModeSwitchReview {
    background: #ccfbf1;
    color: #0f766e;
    border: 1px solid rgba(20, 184, 166, 0.32);
}
QPushButton#ModeSwitchReview:hover {
    background: #99f6e4;
}
QPushButton#SettingsBtnActive {
    background: #fef3c7;
    color: #92400e;
    border: 1px solid rgba(245, 158, 11, 0.32);
}
QPushButton#SettingsBtnActive:hover {
    background: #fde68a;
}
QLabel#SectionTitle {
    color: #1e40af;
    font-size: 12px;
    font-weight: 700;
}
QLabel#ReviewDoneTitle {
    color: #0369a1;
    font-size: 12px;
    font-weight: 800;
}
QLabel#ReviewPlanTitle {
    color: #b45309;
    font-size: 12px;
    font-weight: 800;
}
QLabel#ReviewIdeasTitle {
    color: #6d28d9;
    font-size: 12px;
    font-weight: 800;
}
QLabel#Status {
    border-radius: 10px;
    padding: 5px 9px;
}
QScrollArea#CardArea {
    border: none;
    background: transparent;
}
QFrame#CardAreaInner {
    background: transparent;
}
QFrame#EventCard, QFrame#ReviewCard {
    background: #ffffff;
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 14px;
}
QFrame#ReviewEditor {
    background: #f8fafc;
    border: 1px solid rgba(148, 163, 184, 0.28);
    border-radius: 14px;
}
QLabel#CardTitle {
    color: #0f172a;
    font-size: 12px;
    font-weight: 700;
}
QLabel#LeftChip {
    color: #92400e;
    background: rgba(254, 243, 199, 0.95);
    border: 1px solid rgba(245, 158, 11, 0.28);
    border-radius: 8px;
    padding: 2px 8px;
}
QLabel#MetaChip, QLabel#ReviewDate {
    color: #475569;
    background: #f1f5f9;
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 8px;
    padding: 2px 8px;
}
QLabel#DoneBadge {
    color: #166534;
    background: rgba(220, 252, 231, 0.95);
    border: 1px solid rgba(34, 197, 94, 0.28);
    border-radius: 8px;
    padding: 2px 8px;
}
QLabel#InsightLabel {
    color: #1e293b;
    background: #f8fafc;
    border: 1px solid rgba(148, 163, 184, 0.28);
    border-radius: 10px;
    padding: 6px 9px;
}
QLabel#ReviewSummary {
    color: #334155;
    line-height: 1.3em;
}
QPushButton#CardEditBtn {
    background: #dbeafe;
    color: #1d4ed8;
}
QPushButton#CardDoneBtn {
    background: #dcfce7;
    color: #166534;
}
QPushButton#CardDeleteBtn {
    background: #fee2e2;
    color: #991b1b;
}
QPushButton#CardFolderBtn {
    background: #f8fafc;
    color: #475569;
    border: 1px solid rgba(148, 163, 184, 0.22);
}
QPushButton#ReviewFlagBlue {
    background: #dbeafe;
    color: #1d4ed8;
}
QPushButton#ReviewFlagRed {
    background: #fee2e2;
    color: #991b1b;
}
QLabel#Stats {
    color: #64748b;
    font-size: 11px;
}
QLabel#GroupHeaderLabel {
    color: #64748b;
    font-size: 11px;
    font-weight: 700;
    background: transparent;
    border: none;
    padding: 0px;
}
QLabel#ModeLabel {
    color: #94a3b8;
    font-size: 10px;
    padding: 0px 2px;
}
QLabel#EmptyState {
    color: #94a3b8;
    font-size: 12px;
    padding: 22px 12px;
}
QLabel#DDLPreview {
    color: #059669;
    font-size: 11px;
    padding: 1px 6px;
    background: transparent;
    border: none;
}
QLabel#DDLPreviewWarn {
    color: #d97706;
    font-size: 11px;
    padding: 1px 6px;
    background: transparent;
    border: none;
}
QLabel#DDLPreviewError {
    color: #dc2626;
    font-size: 11px;
    padding: 1px 6px;
    background: transparent;
    border: none;
}
QPushButton#UndoBtn {
    background: #d1fae5;
    color: #065f46;
    border: 1px solid rgba(5, 150, 105, 0.32);
    font-size: 11px;
    padding: 4px 8px;
}
QPushButton#UndoBtn:hover {
    background: #a7f3d0;
}
QPushButton#CardDeleteConfirmBtn {
    background: #ef4444;
    color: #ffffff;
    border: 1px solid rgba(220, 38, 38, 0.40);
}
QPushButton#CardDeleteConfirmBtn:hover {
    background: #dc2626;
}
"""


def get_float_style(theme: str) -> str:
    """Return the floating-widget QSS for *theme* (``'dark'`` or ``'light'``)."""
    return _LIGHT if theme == "light" else _DARK


def detect_system_theme() -> str:
    """Detect the current Windows system colour scheme via the registry.

    Returns ``'light'`` when the user has chosen a light app theme, ``'dark'``
    otherwise (including on non-Windows platforms or when the registry read
    fails).
    """
    try:
        import winreg  # Windows-only standard-library module

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        )
        value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        winreg.CloseKey(key)
        return "light" if value == 1 else "dark"
    except Exception:
        return "dark"
