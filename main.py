from __future__ import annotations
import sys
from PySide6.QtWidgets import QApplication
from app.ui.main_window import MainWindow

def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Global Research AI")
    app.setOrganizationName("Global Research AI")
    window = MainWindow()
    window.show()
    return app.exec()

if __name__ == "__main__":
    raise SystemExit(main())
