from __future__ import annotations

from PySide6.QtWidgets import QFileDialog


class QtDirectoryPicker:
    def choose(self) -> str | None:
        selected = QFileDialog.getExistingDirectory(
            None,
            "选择图库根目录",
            "",
            QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks,
        )
        return selected or None
