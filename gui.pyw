"""AOT2 Weapon Data Editor — GUI.

Tabs: Blades / Scabbards / ODM Gear / Horses (all inside PATCH_000 entry 10).
Flow: Locate AOT2 exe -> archives derived -> entry 10 loaded in place
(backup created once) -> edit stats (clamped 0..65535) -> Save writes bytes
back into the archive. Names read live from REGION_EU entry 6.
"""
import json
import os
import sys
import traceback

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton, QLineEdit,
    QListWidget, QListWidgetItem, QTabWidget, QVBoxLayout, QHBoxLayout,
    QFormLayout, QFileDialog, QMessageBox, QStatusBar, QDialog,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QIntValidator, QIcon


def resource_path(rel):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run.ini")
CONFIG_KEY = "LINKDATA_PATCH_PATH"

import backup
import linkdata
import text_data
from weapon_table import EquipTable, SECTIONS, U16_MAX

BACKGROUND_COLOR = "#1e1e1e"
SIDEBAR_COLOR = "#262626"
PANEL_COLOR = "#2a2a2a"
HOVER_COLOR = "#3a3a3a"
ACCENT_COLOR = "#4a90d9"
TEXT_COLOR = "#e0e0e0"
SUBTLE_TEXT_COLOR = "#a0a0a0"
BORDER_COLOR = "#404040"
NAVBAR_COLOR = "#161616"
UNSAVED_COLOR = "#d7c94a"

STYLESHEET = f"""
QMainWindow {{ background-color: {BACKGROUND_COLOR}; }}
QWidget {{ background-color: {BACKGROUND_COLOR}; color: {TEXT_COLOR}; }}

#Navbar {{ background-color: {NAVBAR_COLOR}; }}
#PathLabel {{ color: {SUBTLE_TEXT_COLOR}; }}
#StatusLabel {{ color: {SUBTLE_TEXT_COLOR}; }}

QPushButton {{
    background-color: {ACCENT_COLOR};
    color: {TEXT_COLOR};
    border: none;
    padding: 8px 12px;
}}
QPushButton:hover {{ background-color: {HOVER_COLOR}; }}
QPushButton:disabled {{ background-color: {NAVBAR_COLOR}; color: {SUBTLE_TEXT_COLOR}; }}

#RestoreButton {{ background-color: #8a3333; }}
#RestoreButton:hover {{ background-color: #a24040; }}

#SaveButton {{ background-color: #4ca64c; color: #000000; }}
#SaveButton:hover {{ background-color: #3d8b3d; }}

QTabWidget::pane {{ background-color: {PANEL_COLOR}; border: 1px solid {BORDER_COLOR}; }}
QTabBar {{ background-color: {NAVBAR_COLOR}; }}
QTabBar::tab {{
    background-color: {NAVBAR_COLOR};
    color: {TEXT_COLOR};
    padding: 10px 16px;
    font-size: 16px;
}}
QTabBar::tab:selected {{ background-color: {ACCENT_COLOR}; }}
QTabBar::tab:hover {{ background-color: {HOVER_COLOR}; }}

QListWidget {{
    background-color: {SIDEBAR_COLOR};
    border: none;
    font-size: 13px;
}}
QListWidget::item:hover {{ background-color: {HOVER_COLOR}; }}
QListWidget::item:selected {{ background-color: {ACCENT_COLOR}; }}

QLineEdit {{
    background-color: {BACKGROUND_COLOR};
    color: {TEXT_COLOR};
    border: 1px solid {BORDER_COLOR};
    padding: 4px;
    font-size: 13px;
}}

QTabWidget QLabel {{ font-size: 13px; }}

#SelLabel {{ font-size: 17px; font-weight: bold; }}
#RangeLabel {{ color: {SUBTLE_TEXT_COLOR}; font-size: 13px; }}

QStatusBar {{ color: {SUBTLE_TEXT_COLOR}; }}
"""


class SectionTab(QWidget):
    """One tab: item list on the left, stat editor on the right."""

    def __init__(self, app, section):
        super().__init__()
        self.app = app
        self.section = section
        self.row = None
        self.dirty = {}          # row -> {off: typed_value}
        self.name_labels = {}    # row -> QLabel (sidebar name)
        self.item_names = []     # row -> name (for search)

        layout = QHBoxLayout(self)

        left = QWidget()
        left.setFixedWidth(320)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search Name")
        self.search.textChanged.connect(self._on_search)
        left_layout.addWidget(self.search)
        self.list_widget = QListWidget()
        self.list_widget.currentRowChanged.connect(self.select)
        left_layout.addWidget(self.list_widget)
        layout.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)

        self.sel_label = QLabel("Change Stats:")
        self.sel_label.setObjectName("SelLabel")
        self.sel_label.setWordWrap(True)
        right_layout.addWidget(self.sel_label)

        form = QFormLayout()
        self.entries = {}
        for name, off in section.fields:
            row_widget = QWidget()
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 0, 0, 0)
            entry = QLineEdit()
            entry.setFixedWidth(100)
            entry.setValidator(QIntValidator(0, U16_MAX))
            entry.textEdited.connect(self._on_edit)
            row_layout.addWidget(entry)
            range_label = QLabel(f"(0 - {U16_MAX})")
            range_label.setObjectName("RangeLabel")
            row_layout.addWidget(range_label)
            row_layout.addStretch()
            form.addRow(name, row_widget)
            self.entries[off] = entry
        right_layout.addLayout(form)

        right_layout.addSpacing(4)
        btn_row = QHBoxLayout()
        self.save_btn = QPushButton("APPLY CHANGES")
        self.save_btn.setObjectName("SaveButton")
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self.save)
        btn_row.addWidget(self.save_btn)
        self.reset_btn = QPushButton("RESET VALUES")
        self.reset_btn.setObjectName("RestoreButton")
        self.reset_btn.setEnabled(False)
        self.reset_btn.clicked.connect(self.reset)
        btn_row.addWidget(self.reset_btn)
        btn_row.addStretch()
        right_layout.addLayout(btn_row)
        right_layout.addStretch()

        layout.addWidget(right)

    # ---- data binding ----

    def fill_list(self, names):
        self.list_widget.clear()
        self.dirty = {}
        self.name_labels = {}
        self.item_names = []
        num_width = 10 * len(str(self.section.slots))
        for i in range(self.section.slots):
            name = names[i] if i < len(names) else f"{self.section.label} #{i}"
            self.item_names.append(name)

            row_widget = QWidget()
            row_widget.setStyleSheet("background: transparent;")
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(6, 6, 6, 6)
            num_label = QLabel(f"{i+1}.")
            num_label.setFixedWidth(num_width)
            num_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            num_label.setStyleSheet("background: transparent;")
            row_layout.addWidget(num_label)
            name_label = QLabel(name)
            name_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            name_label.setStyleSheet("background: transparent;")
            row_layout.addWidget(name_label)
            row_layout.addStretch()
            self.name_labels[i] = name_label

            item = QListWidgetItem()
            item.setSizeHint(row_widget.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, row_widget)
        self.save_btn.setEnabled(True)
        self.reset_btn.setEnabled(True)

    def _on_search(self, text):
        text = text.strip().lower()
        for row in range(len(self.item_names)):
            self.list_widget.item(row).setHidden(
                text not in self.item_names[row].lower())

    def select(self, row):
        if row < 0:
            return
        self.row = row
        names = self.app.names.get(self.section.name_section, [])
        name = names[row] if row < len(names) else f"{self.section.label} #{row}"
        self.sel_label.setText(name)
        pending = self.dirty.get(row, {})
        for fname, off in self.section.fields:
            if off in pending:
                self.entries[off].setText(pending[off])
            else:
                self.entries[off].setText(
                    str(self.app.table.get(self.section, row, off)))
        self.app.set_status("Editing — values clamp to 0..65535 on save.")

    def _set_row_color(self, row, color):
        label = self.name_labels.get(row)
        if label is not None:
            label.setStyleSheet(f"background: transparent; color: {color};")

    def _on_edit(self, _text):
        # normalize leading zeros and clamp to the max as the user types
        for fname, off in self.section.fields:
            typed = self.entries[off].text().strip()
            if typed.isdigit():
                normalized = str(min(int(typed), U16_MAX))
                if normalized != typed:
                    self.entries[off].setText(normalized)
        if self.row is None or self.app.table is None:
            return
        row = self.row
        pending = {}
        for fname, off in self.section.fields:
            typed = self.entries[off].text().strip()
            if typed != str(self.app.table.get(self.section, row, off)):
                pending[off] = typed
        if pending:
            self.dirty[row] = pending
            self._set_row_color(row, UNSAVED_COLOR)
        else:
            self.dirty.pop(row, None)
            self._set_row_color(row, TEXT_COLOR)

    def save(self):
        app = self.app
        if app.table is None or self.row is None:
            app.set_status("Select an item first.")
            return
        try:
            for fname, off in self.section.fields:
                raw = self.entries[off].text().strip()
                if not raw.lstrip("-").isdigit():
                    raise ValueError(f"{fname}: '{raw}' is not a number")
                app.table.set(self.section, self.row, off, int(raw))
            # reflect clamping back into the fields
            for fname, off in self.section.fields:
                self.entries[off].setText(
                    str(app.table.get(self.section, self.row, off)))
            app.patch.write_entry_raw(linkdata.WEAPON_ENTRY, app.table.bytes())
            self.dirty.pop(self.row, None)
            self._set_row_color(self.row, TEXT_COLOR)
            app.set_status(f"Saved {self.section.label} row {self.row} "
                           "to LINKDATA_PATCH_000.BIN.")
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Save failed", str(e))

    def reset(self):
        app = self.app
        if app.table is None or self.row is None:
            app.set_status("Select an item first.")
            return
        data = backup.load_backup(linkdata.WEAPON_ENTRY)
        if data is None:
            QMessageBox.critical(self, "Reset failed", "No backup found.")
            return
        try:
            original = EquipTable(data)
            for fname, off in self.section.fields:
                app.table.set(self.section, self.row, off,
                              original.get(self.section, self.row, off))
            app.patch.write_entry_raw(linkdata.WEAPON_ENTRY, app.table.bytes())
            for fname, off in self.section.fields:
                self.entries[off].setText(
                    str(app.table.get(self.section, self.row, off)))
            self.dirty.pop(self.row, None)
            self._set_row_color(self.row, TEXT_COLOR)
            app.set_status(f"Reset {self.section.label} row {self.row} "
                           "to original values.")
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Reset failed", str(e))

    def refresh_selection(self):
        if self.row is not None:
            self.select(self.row)


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("About")
        self.setWindowIcon(QIcon(resource_path("icon/icon.png")))
        self.setFixedWidth(360)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        text = QLabel(
            "<b>About:</b><br><br>"
            "Made By Thunderlol.<br>"
            "Discord: __Thunderlol__<br>"
            "Reddit: <a href=\"https://www.reddit.com/user/_Thunderlol_/\">"
            "u/_Thunderlol_</a><br>"
            "Youtube: <a href=\"https://www.youtube.com/@thunderlol_real\">"
            "@thunderlol_real</a><br><br>"
            
            "Join Out Discord: <a href=\"https://discord.gg/4AebVf5Xur\">AoT3: Subjects Of Ymir</a>"
            
            "<br><br><b>Special Thanks to:</b><br><br>"
            "UnnamedOmen for documenting all the data for weapons and horses "
            "in the game and storing them in a csv file, which helped in "
            "finding the weapon/horse data files"
            "<br><br>"
            "Version 1.0.1<br>"
            "July 9, 2026"
        )
        text.setTextFormat(Qt.RichText)
        text.setOpenExternalLinks(True)
        text.setWordWrap(True)
        layout.addWidget(text)

        layout.addSpacing(10)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn, alignment=Qt.AlignRight)


class App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AOT2 Weapon Data Editor")
        self.setWindowIcon(QIcon(resource_path("icon/icon.png")))
        self.resize(820, 620)
        self.setMinimumSize(700, 520)

        self.patch = None          # LinkData (PATCH_000)
        self.table = None          # EquipTable
        self.names = {}            # text section index -> [names]

        backup.init_dirs()
        self._build()
        self._autoload()

    def _build(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(10, 10, 10, 4)

        top = QWidget()
        top.setObjectName("Navbar")
        top_layout = QHBoxLayout(top)
        locate_btn = QPushButton("Locate AOT2 EXE")
        locate_btn.clicked.connect(self.locate_game)
        top_layout.addWidget(locate_btn)

        self.restore_btn = QPushButton("Restore original backup")
        self.restore_btn.setObjectName("RestoreButton")
        self.restore_btn.setEnabled(False)
        self.restore_btn.clicked.connect(self.restore)
        top_layout.addWidget(self.restore_btn)

        self.path_label = QLabel("No game loaded")
        self.path_label.setObjectName("PathLabel")
        top_layout.addWidget(self.path_label, stretch=1)

        about_btn = QPushButton("About")
        about_btn.clicked.connect(self.show_about)
        top_layout.addWidget(about_btn)

        outer.addWidget(top)

        self.tab_widget = QTabWidget()
        self.tabs = []
        for section in SECTIONS:
            tab = SectionTab(self, section)
            self.tab_widget.addTab(tab, section.label)
            self.tabs.append(tab)
        outer.addWidget(self.tab_widget, stretch=1)

        bottom = QWidget()
        bottom_layout = QHBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        self.import_btn = QPushButton("Import Changes")
        self.import_btn.setEnabled(False)
        self.import_btn.clicked.connect(self.import_changes)
        bottom_layout.addWidget(self.import_btn)
        self.export_btn = QPushButton("Export Changes")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self.export_changes)
        bottom_layout.addWidget(self.export_btn)
        bottom_layout.addStretch()
        self.save_all_btn = QPushButton("SAVE ALL CHANGES")
        self.save_all_btn.setObjectName("SaveButton")
        self.save_all_btn.setEnabled(False)
        self.save_all_btn.clicked.connect(self.save_all)
        bottom_layout.addWidget(self.save_all_btn)
        outer.addWidget(bottom)

        self.status_bar = QStatusBar()
        self.status_bar.setObjectName("StatusLabel")
        self.setStatusBar(self.status_bar)
        self.set_status("Locate your AOT2 exe to begin.")

    # ---- game loading ----

    def locate_game(self):
        exe, _ = QFileDialog.getOpenFileName(
            self, "Select your AOT2 executable", "", "AOT2 executable (*.exe)")
        if not exe:
            return
        try:
            patch_path, region_eden, region_base = linkdata.paths_from_exe(exe)
            created = self.load_paths(patch_path, region_eden, region_base)
            self._save_ini(patch_path)
            self.set_status("Backup created."
                            if created else "Backup already exists — kept.")
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Load failed", str(e))

    def load_paths(self, patch_path, region_eden, region_base):
        """Load the weapon table and names from resolved archive paths.
        Returns True if a fresh backup was created. Raises on failure."""
        self.patch = linkdata.LinkData(patch_path)
        blob = self.patch.read_entry(linkdata.WEAPON_ENTRY)
        if not linkdata.check_weapon_container(blob):
            raise ValueError("Entry 10 is not the weapon table — "
                             "wrong or modified archive.")
        created = backup.ensure_backup(linkdata.WEAPON_ENTRY, blob)
        self.table = EquipTable(blob)
        self.names = self._load_names(region_eden, region_base)
        for tab in self.tabs:
            tab.fill_list(self.names.get(tab.section.name_section, []))
        self.path_label.setText(patch_path)
        self.save_all_btn.setEnabled(True)
        self.import_btn.setEnabled(True)
        self.export_btn.setEnabled(True)
        self.restore_btn.setEnabled(True)
        return created

    def _autoload(self):
        """Reload the last-used patch path saved in run.ini, if still valid."""
        patch_path = self._read_ini()
        if not patch_path or not os.path.isfile(patch_path):
            return
        root = os.path.dirname(os.path.dirname(os.path.dirname(patch_path)))
        region_eden = os.path.join(root, linkdata.REGION_EDEN_REL)
        region_base = os.path.join(root, linkdata.REGION_REL)
        try:
            self.load_paths(patch_path, region_eden, region_base)
            self.set_status("Loaded last game path from run.ini.")
        except Exception:
            traceback.print_exc()

    def _read_ini(self):
        if not os.path.isfile(CONFIG_PATH):
            return None
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith(CONFIG_KEY + "="):
                        return line.split("=", 1)[1].strip()
        except Exception:
            traceback.print_exc()
        return None

    def _save_ini(self, patch_path):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                f.write(f"{CONFIG_KEY}={patch_path}\n")
        except Exception:
            traceback.print_exc()

    def _load_names(self, region_eden, region_base):
        """Prefer the EDEN (Final Battle) container — superset with gun/ammo/
        AP-ODM sections; fall back to the base container, then to no names."""
        wanted = [s.name_section for s in SECTIONS]
        for path in (region_eden, region_base):
            try:
                region = linkdata.LinkData(path)
                names = text_data.load_names(region, linkdata.NAMES_ENTRY,
                                             wanted)
                if names:
                    return names
            except Exception:
                traceback.print_exc()
        return {}

    # ---- backup ----

    def restore(self):
        data = backup.load_backup(linkdata.WEAPON_ENTRY)
        if data is None:
            QMessageBox.critical(self, "Restore failed", "No backup found.")
            return
        reply = QMessageBox.question(
            self, "Restore original",
            "Overwrite current equipment data with the original backup?")
        if reply != QMessageBox.Yes:
            return
        try:
            self.patch.write_entry_raw(linkdata.WEAPON_ENTRY, data)
            self.table = EquipTable(data)
            for tab in self.tabs:
                tab.refresh_selection()
            self.set_status("Original equipment data restored.")
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Restore failed", str(e))

    def save_all(self):
        if self.table is None:
            self.set_status("Load a game first.")
            return
        if not any(tab.dirty for tab in self.tabs):
            self.set_status("No unsaved changes.")
            return
        try:
            for tab in self.tabs:
                for row, pending in tab.dirty.items():
                    for off, raw in pending.items():
                        raw = raw.strip()
                        if not raw.lstrip("-").isdigit():
                            raise ValueError(
                                f"{tab.section.label} row {row}: "
                                f"'{raw}' is not a number")
                        self.table.set(tab.section, row, off, int(raw))
            self.patch.write_entry_raw(linkdata.WEAPON_ENTRY,
                                       self.table.bytes())
            for tab in self.tabs:
                for row in list(tab.dirty):
                    tab._set_row_color(row, TEXT_COLOR)
                tab.dirty = {}
                tab.refresh_selection()
            self.set_status("Saved all changes to LINKDATA_PATCH_000.BIN.")
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Save all failed", str(e))

    def export_changes(self):
        if self.table is None:
            self.set_status("Load a game first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export changes", "aot2_changes.json", "JSON (*.json)")
        if not path:
            return
        try:
            data = {}
            for tab in self.tabs:
                section = tab.section
                rows = []
                for row in range(section.slots):
                    entry = {"row": row}
                    for fname, off in section.fields:
                        entry[fname] = self.table.get(section, row, off)
                    rows.append(entry)
                data[section.label] = rows
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            self.set_status(f"Exported all data to {path}.")
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Export failed", str(e))

    def import_changes(self):
        if self.table is None:
            self.set_status("Load a game first.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Import changes", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            by_label = {s.label: s for s in SECTIONS}
            for label, rows in data.items():
                section = by_label.get(label)
                if section is None:
                    continue
                fields = dict(section.fields)
                for entry in rows:
                    row = entry["row"]
                    for fname, value in entry.items():
                        if fname in fields:
                            self.table.set(section, row, fields[fname], value)
            self.patch.write_entry_raw(linkdata.WEAPON_ENTRY,
                                       self.table.bytes())
            for tab in self.tabs:
                for r in list(tab.dirty):
                    tab._set_row_color(r, TEXT_COLOR)
                tab.dirty = {}
                tab.refresh_selection()
            self.set_status(f"Imported all changes from {path} and saved.")
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Import failed", str(e))

    def show_about(self):
        self.about_dlg = AboutDialog()
        self.about_dlg.move(self.geometry().center()
                            - self.about_dlg.rect().center())
        self.about_dlg.show()

    def set_status(self, text):
        self.status_bar.showMessage(text)


if __name__ == "__main__":
    qapp = QApplication(sys.argv)
    qapp.setStyleSheet(STYLESHEET)
    window = App()
    window.show()
    sys.exit(qapp.exec())
