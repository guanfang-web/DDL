from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.config import CONFIG
from app.services.grouping import GroupingService
from app.services.llm_client import LLMClient
from app.services.license_service import LicenseService
from app.services.review_service import ReviewService
from app.services.strategy import StrategyService
from app.services.workspace_service import WorkspaceService
from app.storage.db import Database
from app.storage.license_store import LicenseStore
from app.ui.main_controller import MainController
from app.ui.styles import APP_STYLE


def main() -> int:
    # P3-02: respect OS-level DPI scaling without rounding artefacts
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(APP_STYLE)

    db = Database(CONFIG.db_path)
    llm = LLMClient(CONFIG.dmx_base_url, CONFIG.dmx_api_key, CONFIG.dmx_model)
    prompt_total, completion_total = db.get_usage_totals()
    llm.set_usage_stats(prompt_total, completion_total)
    grouping = GroupingService(llm)
    reviews = ReviewService(llm)
    strategy = StrategyService(llm)
    workspace = WorkspaceService(CONFIG.artifact_root_dir, grouping)
    public_key_pem = ""
    if CONFIG.license_public_key_pem.strip():
        public_key_pem = CONFIG.license_public_key_pem
    elif CONFIG.license_public_key_path.exists():
        public_key_pem = CONFIG.license_public_key_path.read_text(encoding="utf-8")
    license_store = LicenseStore(db)
    license_service = LicenseService(
        store=license_store,
        server_url=CONFIG.license_server_url,
        product_code=CONFIG.license_product_code,
        public_key_pem=public_key_pem,
        trial_days=CONFIG.license_trial_days,
        enforce=CONFIG.license_enforce,
        app_version=CONFIG.app_version,
    )

    controller = MainController(app, CONFIG, db, llm, grouping, reviews, strategy, workspace, license_service)
    app.setProperty("main_controller", controller)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
