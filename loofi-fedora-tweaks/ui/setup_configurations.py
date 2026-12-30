"""Portable setup library page backed by existing reviewed app/profile flows."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QSortFilterProxyModel, Qt, pyqtSignal
from PyQt6.QtGui import QStandardItem, QStandardItemModel
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QTabWidget, QTableView, QVBoxLayout, QWidget,
)

from core.plugins.interface import PluginInterface
from core.plugins.metadata import PluginMetadata
from core.product_catalog import plugin_metadata_for_module
from core.tasks.setup_configurations import (
    SetupApplication, SetupDocument, SetupLibrary, SetupProgressStore, SetupRevision, parse_setup, serialize_setup, setup_app_from_installed,
)
from core.tasks.tweak_profiles import TweakProfile
from core.tasks.tweaks import TweakState
from services.software.installed_applications import InstalledApplication, InstalledInventory
from ui.components import Card, PageScaffold, PrimaryButton, QuietButton
from ui.components.layout import AdaptiveGrid


def setup_setting_status(status: str) -> str:
    if status in {"running", "succeeded", "skipped", "not_started", "unavailable"}:
        return status
    return "interrupted" if status in {"interrupted", "cancelled"} else "failed"


class SetupConfigurationsPage(QWidget):
    """Inspect selected applications and user settings; mutations go to the shell."""

    continueSetupRequested = pyqtSignal(str, str)
    refreshRequested = pyqtSignal()
    routeRequested = pyqtSignal(str, object)
    compareRequested = pyqtSignal(str)
    adaptRequested = pyqtSignal(str)
    applyRequested = pyqtSignal(str)
    settingsReviewRequested = pyqtSignal(str, object)
    importRequested = pyqtSignal(object)
    profileReviewRequested = pyqtSignal(str, object)
    bundleReviewRequested = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.owns_scroll = True
        self.setObjectName("setupConfigurationsPage")
        self.setAccessibleName(self.tr("Blueprint"))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.scaffold = PageScaffold(
            self.tr("Blueprint"),
            self.tr("Keep a portable copy of your apps and settings. Compare it with this computer before applying changes."),
            fluid=True,
        )
        outer.addWidget(self.scaffold)
        root = self.scaffold.content_layout
        top = QHBoxLayout()
        top.setSpacing(8)
        self.back_button = QuietButton(self.tr("Overview"))
        self.back_button.setAccessibleName(self.tr("Return to Overview"))
        self.back_button.setToolTip(self.tr("Return to Overview"))
        self.back_button.clicked.connect(lambda: self._navigate("overview"))
        top.addWidget(self.back_button)
        self.refresh_button = PrimaryButton(self.tr("Read computer"))
        self.refresh_button.setAccessibleName(self.tr("Read this computer"))
        self.refresh_button.setToolTip(self.tr("Read installed apps and supported settings on this computer"))
        self.refresh_button.clicked.connect(self.refreshRequested.emit)
        top.addWidget(self.refresh_button)
        self.import_button = QPushButton(self.tr("Import JSON…"))
        self.import_button.setAccessibleName(self.tr("Import JSON configuration"))
        self.import_button.clicked.connect(self._import_file)
        top.addWidget(self.import_button)
        self.sources_button = QPushButton(self.tr("Sources"))
        self.sources_button.setAccessibleName(self.tr("Review app sources"))
        self.sources_button.setToolTip(self.tr("Review app sources"))
        self.sources_button.clicked.connect(lambda: self.routeRequested.emit("software:repos", {}))
        top.addWidget(self.sources_button)
        top.addStretch(1)
        root.addLayout(top)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setObjectName("setupConfigurationStatus")
        root.addWidget(self.status)
        self.status.hide()

        self.setup_picker = QComboBox()
        self.setup_picker.setAccessibleName(self.tr("Saved Fedora configurations"))
        self.setup_picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setup_picker.setMinimumContentsLength(18)
        self.setup_picker.currentIndexChanged.connect(self._setup_changed)
        root.addWidget(self.setup_picker)
        self.progress_status = QLabel()
        self.progress_status.setWordWrap(True)
        self.progress_status.setObjectName("setupProgressStatus")
        root.addWidget(self.progress_status)

        actions = QHBoxLayout()
        self.compare_button = QPushButton(self.tr("Compare"))
        self.compare_button.setAccessibleName(self.tr("Compare with this computer"))
        self.compare_button.setToolTip(self.tr("Compare with this computer"))
        self.compare_button.clicked.connect(self._compare)
        actions.addWidget(self.compare_button)
        self.apply_button = PrimaryButton(self.tr("Review setup"))
        self.apply_button.setAccessibleName(self.tr("Review and apply"))
        self.apply_button.setToolTip(self.tr("Review and apply"))
        self.apply_button.clicked.connect(self._apply)
        actions.addWidget(self.apply_button)
        self.export_button = QPushButton(self.tr("Export"))
        self.export_button.setAccessibleName(self.tr("Export JSON configuration"))
        self.export_button.setToolTip(self.tr("Export JSON configuration"))
        self.export_button.clicked.connect(self._export_file)
        actions.addWidget(self.export_button)
        self.remove_button = QPushButton(self.tr("Remove"))
        self.remove_button.setAccessibleName(self.tr("Remove saved setup"))
        self.remove_button.setToolTip(self.tr("Remove saved setup"))
        self.remove_button.clicked.connect(self._remove)
        actions.addWidget(self.remove_button)
        actions.addStretch(1)
        root.addLayout(actions)

        intel_actions = QHBoxLayout()
        self.reference_button = QPushButton(self.tr("Set as reference"))
        self.reference_button.setObjectName("setupReferenceButton")
        self.reference_button.setAccessibleName(self.tr("Set selected configuration as drift reference"))
        self.reference_button.setToolTip(self.tr("Mark this configuration as your active drift reference"))
        self.reference_button.clicked.connect(self._set_as_reference)
        intel_actions.addWidget(self.reference_button)
        self.diff_saved_button = QPushButton(self.tr("Compare saved…"))
        self.diff_saved_button.setObjectName("setupDiffSavedButton")
        self.diff_saved_button.setAccessibleName(self.tr("Compare two saved configurations"))
        self.diff_saved_button.setToolTip(self.tr("Compare this saved configuration with another saved configuration"))
        self.diff_saved_button.clicked.connect(self._diff_saved_configurations)
        intel_actions.addWidget(self.diff_saved_button)
        self.adapt_button = QPushButton(self.tr("Adapt to this computer…"))
        self.adapt_button.clicked.connect(lambda: self.adaptRequested.emit(self._selected_setup_id))
        intel_actions.addWidget(self.adapt_button)
        self.history_button = QPushButton(self.tr("History…"))
        self.history_button.clicked.connect(self._variant_history)
        intel_actions.addWidget(self.history_button)
        intel_actions.addStretch(1)
        root.addLayout(intel_actions)

        self.comparison_card = Card(self.tr("Latest comparison"), parent=self)
        self.comparison_card.setObjectName("setupComparisonSummaryCard")
        self.comparison_summary_label = QLabel(self)
        self.comparison_summary_label.setTextFormat(Qt.TextFormat.PlainText)
        self.comparison_summary_label.setWordWrap(True)
        self.comparison_card.add_widget(self.comparison_summary_label)
        self.comparison_card.hide()
        root.addWidget(self.comparison_card)

        self.introduction = Card(self.tr("Create your first Blueprint"),
                                 self.tr("Read this computer to choose the apps and settings to keep, or import a portable JSON file."))
        intro_grid = AdaptiveGrid(min_column_width=240, column_breakpoints=((0, 1), (720, 3)))
        intro_grid.setObjectName("blueprintIntroGrid")
        for heading, text in (
            (self.tr("Save"), self.tr("Choose what belongs in your configuration. Your files and passwords stay private.")),
            (self.tr("Adapt"), self.tr("Save a variant for another computer while keeping the original.")),
            (self.tr("Review"), self.tr("Compare changes and approve each system operation before it runs.")),
        ):
            step_card = Card(heading, text, parent=self.introduction)
            step_card.setProperty("surfaceRole", "workflow")
            intro_grid.add_card(step_card)
        self.introduction.add_widget(intro_grid)
        root.addWidget(self.introduction)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self.app_search = QLineEdit()
        self.app_search.setPlaceholderText(self.tr("Filter installed desktop apps…"))
        self.app_search.setAccessibleName(self.tr("Filter installed apps"))
        self.app_model, self.app_proxy, self.app_table = self._make_table((self.tr("Include"), self.tr("App"), self.tr("Source"), self.tr("Installation")))
        app_tab = QWidget()
        app_layout = QVBoxLayout(app_tab)
        app_layout.addWidget(self.app_search)
        app_layout.addWidget(self.app_table)
        self.tabs.addTab(app_tab, self.tr("Applications"))
        self.setting_search = QLineEdit()
        self.setting_search.setPlaceholderText(self.tr("Filter supported settings…"))
        self.setting_search.setAccessibleName(self.tr("Filter supported settings"))
        self.profiles_button = QPushButton(self.tr("Tweak profiles"))
        self.profiles_button.setAccessibleName(self.tr("Open Tweak profiles"))
        self.profiles_button.setToolTip(self.tr("Browse and manage personal settings profiles"))
        self.profiles_button.setAutoDefault(False)
        self.profiles_button.clicked.connect(lambda: self.routeRequested.emit("tune", {"section": "profiles"}))
        self.settings_model, self.settings_proxy, self.settings_table = self._make_table((self.tr("Include"), self.tr("Setting"), self.tr("Current value")))
        settings_tab = QWidget()
        settings_layout = QVBoxLayout(settings_tab)
        settings_controls = QHBoxLayout()
        settings_controls.addWidget(self.setting_search, 1)
        settings_controls.addWidget(self.profiles_button)
        settings_layout.addLayout(settings_controls)
        settings_layout.addWidget(self.settings_table)
        self.tabs.addTab(settings_tab, self.tr("Settings"))
        self.app_search.textChanged.connect(self.app_proxy.setFilterFixedString)
        self.setting_search.textChanged.connect(self.settings_proxy.setFilterFixedString)

        create = QHBoxLayout()
        self.setup_name = QLineEdit()
        self.setup_name.setPlaceholderText(self.tr("For example: Work or Creative"))
        self.setup_name.setAccessibleName(self.tr("Configuration name"))
        create.addWidget(self.setup_name, 1)
        self.create_button = PrimaryButton(self.tr("Save selected items"))
        self.create_button.clicked.connect(self._create)
        create.addWidget(self.create_button)
        root.addLayout(create)
        root.addStretch()
        self._show_editor(False)
        self._inventory = InstalledInventory()
        self._states: dict[str, TweakState] = {}
        self._documents: dict[str, SetupDocument] = {}
        self._selected_setup_id = ""
        self._selected_revision: SetupRevision | None = None
        self._heads: dict[int, SetupRevision] = {}
        self._protected_ids: set[str] = set()
        self._pending_profile: TweakProfile | None = None
        self._pending_app: SetupApplication | None = None
        self._desktop_id = ""
        self._progress_records: tuple[dict[str, Any], ...] = ()
        self._active_progress_id = ""
        self._active_document_id = ""
        self._active_profile: TweakProfile | None = None
        self.main_window: QWidget | None = parent
        self._dialogs: list[QDialog] = []
        self.reload_setup_library()

    def reload_setup_library(self) -> None:
        try:
            self.set_setups(*SetupLibrary().snapshot())
        except (OSError, ValueError) as exc:
            self.set_setups(())
            self.set_status(self.tr("The local configuration library could not be read. It was left unchanged. %1")
                            .replace("%1", str(exc)))

    def _make_table(self, headers: tuple[str, ...]):
        model = QStandardItemModel(self)
        model.setHorizontalHeaderLabels(headers)
        proxy = QSortFilterProxyModel(self)
        proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        proxy.setFilterKeyColumn(-1)
        proxy.setSourceModel(model)
        table = QTableView()
        table.setModel(proxy)
        table.setAlternatingRowColors(True)
        table.setSortingEnabled(True)
        table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        vertical_header = table.verticalHeader()
        if vertical_header is not None:
            vertical_header.setVisible(False)
        header = table.horizontalHeader()
        if header is not None:
            header.setStretchLastSection(False)
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            for column in range(2, model.columnCount()):
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        table.setSortingEnabled(True)
        table.sortByColumn(1, Qt.SortOrder.AscendingOrder)
        table.setAccessibleName(headers[1] if len(headers) > 1 else self.tr("Setup items"))
        return model, proxy, table

    def _navigate(self, route: str):
        self.routeRequested.emit(route, {})

    def _set_as_reference(self) -> None:
        setup_id = self._selected_setup_id
        if not setup_id:
            self.set_status(self.tr("Select a saved configuration first."))
            return
        try:
            library = SetupLibrary()
            if library.get_active_reference() == setup_id:
                library.set_active_reference(None)
                self._refresh_reference_button()
                self._refresh_progress_status()
                self.set_status(self.tr("Reference cleared. Automatic comparisons are off."))
                return
            library.set_active_reference(setup_id)
            self._refresh_reference_button()
            self._refresh_progress_status()
            doc = self._documents.get(setup_id)
            name = doc.name if doc is not None else setup_id[:12]
            self.set_status(self.tr("Active drift reference set to %1.").replace("%1", name))
        except (OSError, ValueError) as exc:
            self.set_status(self.tr("Could not update active drift reference. %1").replace("%1", str(exc)))

    def _diff_saved_configurations(self) -> None:
        from PyQt6.QtWidgets import QInputDialog
        from core.tasks.setup_intelligence import compare_setups

        left_id = self._selected_setup_id
        if not left_id or left_id not in self._documents:
            self.set_status(self.tr("Select a saved configuration first."))
            return
        others = [(sid, doc) for sid, doc in self._documents.items() if sid != left_id]
        if not others:
            self.set_status(self.tr("Save at least two configurations to compare them side by side."))
            return
        labels = [f"{doc.name} ({sid[:8]})" for sid, doc in others]
        choice, accepted = QInputDialog.getItem(
            self,
            self.tr("Compare two saved configurations"),
            self.tr("Compare %1 against:").replace("%1", self._documents[left_id].name),
            labels,
            0,
            False,
        )
        if not accepted or choice not in labels:
            return
        right_id, right_doc = others[labels.index(choice)]
        diff = compare_setups(left_id, self._documents[left_id], right_id, right_doc)
        summary = diff.to_dict()["summary"]
        lines = [
            self.tr("%1 added · %2 removed · %3 changed · %4 unchanged")
            .replace("%1", str(summary["added"]))
            .replace("%2", str(summary["removed"]))
            .replace("%3", str(summary["changed"]))
            .replace("%4", str(summary["unchanged"]))
        ]
        if diff.desktop_mismatch:
            lines.append(self.tr("Desktop mismatch: these configurations target different desktop environments."))
        for item in diff.items:
            if item.change != "unchanged":
                lines.append(f"[{item.change}] {item.kind} {item.title}: {item.left_value} -> {item.right_value}")
        self.comparison_summary_label.setText("\n".join(lines))
        self.comparison_card.show()

    def show_adaptation(self, original: SetupDocument, items: tuple[Any, ...]) -> None:
        from core.tasks.setup_intelligence import adapt_document
        from ui.tweak_profiles import ProfileSelectionDialog

        previous = self._selected_revision
        current = self._documents[self._selected_setup_id]
        rows = [(item.identity, f"{item.title} · {item.category}\n{item.details}", item.selectable) for item in items]
        dialog = ProfileSelectionDialog(
            self.tr("Adapt to this computer"),
            self.tr("Keep compatible items in a local variant. Saving leaves your reference and computer unchanged."),
            rows, self, accept_label=self.tr("Save revision") if previous else self.tr("Save variant"), require_selection=True,
        )
        dialog.entries.setAccessibleName(self.tr("Compatible apps and settings"))
        name = QLineEdit(current.name if previous else original.name[:120] + self.tr(" · Local"))
        name.setAccessibleName(self.tr("Variant name"))
        name.setMaxLength(128)
        layout = dialog.layout()
        if isinstance(layout, QVBoxLayout):
            layout.insertWidget(1, name)
        if previous:
            included = {f"application:{app.identity}" for app in current.applications}
            included.update(f"setting:{key}" for key, _value in current.profile.settings)
            for index, item in enumerate(items):
                if item.selectable and item.identity not in included:
                    entry = dialog.entries.item(index)
                    if entry is not None:
                        entry.setCheckState(Qt.CheckState.Unchecked)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            self.set_status(self.tr("Adaptation cancelled. Nothing was saved."))
            return
        try:
            document = adapt_document(original, name.text().strip(), items, set(dialog.selected_ids()))
            head = SetupLibrary().save_revision(original.digest, document, previous=previous)
            self._select_revision(head)
            self.set_status(self.tr("No changes to save.") if head == previous else self.tr("Variant saved. Review before applying."))
        except (OSError, ValueError) as exc:
            self.set_status(str(exc))

    def _select_revision(self, head: SetupRevision) -> None:
        self._selected_revision = head
        self.reload_setup_library()

    def _variant_history(self) -> None:
        from core.tasks.setup_intelligence import compare_setups

        head = self._selected_revision
        if not head:
            return
        try:
            library = SetupLibrary()
            library.review_binding(head.setup_id, head)
            revisions = library.revisions(head.variant_id)
            dialog = QDialog(self)
            dialog.setWindowTitle(self.tr("Variant history"))
            layout = QVBoxLayout(dialog)
            picker = QComboBox()
            picker.setAccessibleName(self.tr("Saved revisions"))
            numbers = {row.revision_id: row.number for row in revisions}
            for row in revisions:
                stamp = datetime.fromtimestamp(row.created_at).strftime("%Y-%m-%d %H:%M")
                label = f"#{row.number} · {stamp} · {self._documents[row.setup_id].name}"
                if row.restored_from:
                    label += self.tr(" · restored from #%1").replace("%1", str(numbers[row.restored_from]))
                picker.addItem(label)
            layout.addWidget(picker)
            from PyQt6.QtWidgets import QPlainTextEdit
            details = QPlainTextEdit()
            details.setReadOnly(True)
            details.setAccessibleName(self.tr("Changes from the current revision"))
            layout.addWidget(details)
            layout.addWidget(QLabel(self.tr("Restore saves a new revision. It leaves the computer and reference unchanged.")))
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
            restore = buttons.addButton(self.tr("Restore as new revision"), QDialogButtonBox.ButtonRole.AcceptRole)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)

            def preview(index: int) -> None:
                source = revisions[index]
                diff = compare_setups(head.setup_id, self._documents[head.setup_id], source.setup_id, self._documents[source.setup_id])
                changes = [f"[{item.change}] {item.title} · {item.left_value} → {item.right_value}"
                           for item in diff.items if item.change != "unchanged"]
                details.setPlainText("\n".join(changes) or self.tr("Apps and settings match the current revision."))
                if restore is not None:
                    restore.setEnabled(source.setup_id != head.setup_id)

            picker.currentIndexChanged.connect(preview)
            picker.setCurrentIndex(len(revisions) - 1)
            preview(picker.currentIndex())
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._select_revision(library.restore_revision(head, revisions[picker.currentIndex()]))
                self.set_status(self.tr("Revision restored to your library. Review before applying."))
        except (OSError, ValueError, KeyError) as exc:
            self.set_status(str(exc))

    def _import_file(self):
        filename, _filter = QFileDialog.getOpenFileName(self, self.tr("Import configuration"), "", self.tr("JSON files (*.json)"))
        if not filename:
            return
        try:
            path = Path(filename)
            with path.open("rb") as stream:
                payload = stream.read(256 * 1024 + 1)
            if len(payload) > 256 * 1024:
                raise ValueError("Configuration file exceeds the size limit.")
            document = parse_setup(payload)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, self.tr("Cannot import configuration"), str(exc))
            return
        if self._show_import_preview(document):
            self.importRequested.emit(document)

    def _show_import_preview(self, document: SetupDocument) -> bool:
        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("Review imported configuration"))
        dialog.setAccessibleName(self.tr("Configuration import preview"))
        dialog.resize(760, 560)
        layout = QVBoxLayout(dialog)
        heading = QLabel(self.tr("%1 · %2 apps · %3 settings")
                         .replace("%1", document.name)
                         .replace("%2", str(len(document.applications)))
                         .replace("%3", str(len(document.profile.settings))))
        heading.setWordWrap(True)
        layout.addWidget(heading)
        note = QLabel(self.tr("Importing adds this data to the local Loofi library. No applications or settings will change."))
        note.setWordWrap(True)
        layout.addWidget(note)
        table = QTableView(dialog)
        table.setAccessibleName(self.tr("Imported application and setting values"))
        model = QStandardItemModel(dialog)
        model.setHorizontalHeaderLabels((self.tr("Kind"), self.tr("Item"), self.tr("Source or desktop"), self.tr("Saved target")))
        for app in document.applications:
            scope = app.installation
            hint = f"{app.source_hint} · {scope}" if app.source_hint else scope
            model.appendRow([QStandardItem(self.tr("Application")), QStandardItem(app.name or app.app_id),
                             QStandardItem(app.source.upper() + " · " + hint), QStandardItem(app.ref)])
        for identifier, value in document.profile.settings:
            model.appendRow([QStandardItem(self.tr("Setting")), QStandardItem(identifier),
                             QStandardItem(document.profile.desktop.upper()), QStandardItem(value)])
        table.setModel(model)
        table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)
        header = table.horizontalHeader()
        if header is not None:
            header.setStretchLastSection(True)
        layout.addWidget(table, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok)
        accept = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if accept is not None:
            accept.setText(self.tr("Import to local library"))
            accept.setAutoDefault(False)
        cancel = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel is not None:
            cancel.setDefault(True)
            cancel.setAutoDefault(False)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        return dialog.exec() == QDialog.DialogCode.Accepted

    def _export_file(self):
        setup_id = self._selected_setup_id
        document = self._documents.get(setup_id)
        if document is None:
            return
        filename, _filter = QFileDialog.getSaveFileName(self, self.tr("Export configuration"), f"{document.name}.json", self.tr("JSON files (*.json)"))
        if not filename:
            return
        from core.state.atomic_io import atomic_write_bytes
        try:
            atomic_write_bytes(Path(filename), serialize_setup(document), keep_backup=False)
        except OSError as exc:
            QMessageBox.warning(self, self.tr("Export failed"), str(exc))
            return
        self.set_status(self.tr("Configuration exported. The file contains only selected app intents and settings."))

    def _remove(self):
        if not self._selected_setup_id:
            return
        if QMessageBox.question(self, self.tr("Remove saved setup"), self.tr("Remove this configuration from the local library?")) != QMessageBox.StandardButton.Yes:
            return
        from core.tasks.setup_configurations import SetupLibrary
        try:
            SetupLibrary().remove(self._selected_setup_id)
            self.set_setups(*SetupLibrary().snapshot())
            self.set_status(self.tr("Saved configuration removed."))
        except (OSError, ValueError) as exc:
            self.set_status(str(exc))

    def _compare(self):
        if self._selected_setup_id:
            self.compareRequested.emit(self._selected_setup_id)

    def _apply(self):
        if self._selected_setup_id:
            self.applyRequested.emit(self._selected_setup_id)

    def _create(self):
        name = self.setup_name.text().strip()
        if not name:
            self.set_status(self.tr("Enter a name before saving this configuration."))
            return
        if not self._states and self._pending_profile is None and self._pending_app is None:
            self.set_status(self.tr("Read the computer before selecting configuration items."))
            return
        applications = self.selected_applications()
        if len(applications) > 200:
            self.set_status(self.tr("Choose 200 applications or fewer."))
            return
        if self._pending_profile is not None:
            profile = TweakProfile(name, self._pending_profile.desktop, self._pending_profile.settings)
        else:
            selected_ids = self.selected_setting_ids()
            settings = tuple((identifier, self._states[identifier].value) for identifier in selected_ids
                             if identifier in self._states and self._states[identifier].status == "ready")
            profile = TweakProfile(name, self._desktop(), settings)
        if not applications and not profile.settings:
            self.set_status(self.tr("Select at least one application or supported setting."))
            return
        document = SetupDocument(name, applications, profile)
        self._pending_profile = None
        self.importRequested.emit(document)

    def selected_applications(self) -> tuple[SetupApplication, ...]:
        values = []
        for row in range(self.app_model.rowCount()):
            if self.app_model.item(row, 0).checkState() == Qt.CheckState.Checked:
                app = self.app_model.item(row, 0).data(Qt.ItemDataRole.UserRole)
                if isinstance(app, SetupApplication):
                    values.append(app)
        if self._pending_app is not None:
            if all(app.identity != self._pending_app.identity for app in values):
                values.append(self._pending_app)
            self._pending_app = None
        return tuple(values)

    def selected_setting_ids(self) -> tuple[str, ...]:
        return tuple(self.settings_model.item(row, 0).data(Qt.ItemDataRole.UserRole)
                     for row in range(self.settings_model.rowCount())
                     if self.settings_model.item(row, 0).checkState() == Qt.CheckState.Checked)

    def _desktop(self) -> str:
        return str(self._desktop_id)

    def set_platform_profile(self, profile: object) -> None:
        self.platform_profile = profile
        from core.tasks.tweaks import _profile_desktop
        self._desktop_id = _profile_desktop(profile)

    def _show_editor(self, visible: bool) -> None:
        self.tabs.setVisible(visible)
        self.create_button.setVisible(visible)
        self.setup_name.setVisible(visible)
        self.introduction.setVisible(not visible and self.setup_picker.count() <= 1)

    def set_inventory(self, inventory: InstalledInventory, states: tuple[TweakState, ...]) -> None:
        self._show_editor(True)
        self._inventory = inventory
        previous_apps = {self.app_model.item(row, 0).data(Qt.ItemDataRole.UserRole).identity
                         for row in range(self.app_model.rowCount())
                         if self.app_model.item(row, 0).checkState() == Qt.CheckState.Checked}
        previous_settings = {self.settings_model.item(row, 0).data(Qt.ItemDataRole.UserRole)
                             for row in range(self.settings_model.rowCount())
                             if self.settings_model.item(row, 0).checkState() == Qt.CheckState.Checked}
        self.app_model.removeRows(0, self.app_model.rowCount())
        for installed in inventory.applications:
            try:
                intent = setup_app_from_installed(installed)
            except ValueError:
                continue
            include = QStandardItem()
            include.setCheckable(True)
            include.setCheckState(Qt.CheckState.Checked if intent.identity in previous_apps else Qt.CheckState.Unchecked)
            include.setData(intent, Qt.ItemDataRole.UserRole)
            source = "RPM" if intent.source == "fedora" else "Flatpak"
            row = (include, QStandardItem(installed.name), QStandardItem(source), QStandardItem(installed.installation))
            self.app_model.appendRow(list(row))
        self._states = {state.tweak.id: state for state in states}
        self.settings_model.removeRows(0, self.settings_model.rowCount())
        for state in states:
            if state.status != "ready" or state.tweak.system_wide or state.tweak.privileged:
                continue
            include = QStandardItem()
            include.setCheckable(True)
            include.setCheckState(Qt.CheckState.Checked if state.tweak.id in previous_settings else Qt.CheckState.Unchecked)
            include.setData(state.tweak.id, Qt.ItemDataRole.UserRole)
            self.settings_model.appendRow([include, QStandardItem(state.tweak.title), QStandardItem(state.value)])
        app_details = self.tr("%1 apps read.").replace("%1", str(len(inventory.applications)))
        if inventory.errors:
            app_details += " " + self.tr("Some sources are unknown; comparisons may be incomplete.")
        self.set_status(app_details + " " + self.tr("Choose items to save, or select a setup to compare."))
        self._refresh_progress_status()

    def set_setups(self, setups: tuple[tuple[str, SetupDocument], ...],
                   revisions: tuple[SetupRevision, ...] = (), active: str = "") -> None:
        previous = self._selected_setup_id
        self._documents = dict(setups)
        self.setup_picker.blockSignals(True)
        self.setup_picker.clear()
        self.setup_picker.addItem(self.tr("Choose a saved configuration"), "")
        self._heads.clear()
        heads = {row.variant_id: row for row in revisions}
        originals = {row.original_id for row in revisions}
        self._protected_ids = {row.setup_id for row in revisions} | originals
        historical = self._protected_ids - originals - {active}
        for identifier, document in setups:
            if identifier not in historical:
                self.setup_picker.addItem(document.name, identifier)
        index = self.setup_picker.findData(previous)
        for head in heads.values():
            if head.setup_id not in self._documents:
                continue
            position = self.setup_picker.count()
            self._heads[position] = head
            label = self.tr("%1 · revision %2").replace("%1", self._documents[head.setup_id].name).replace("%2", str(head.number))
            self.setup_picker.addItem(label, head.setup_id)
            if self._selected_revision and head.variant_id == self._selected_revision.variant_id:
                index = position
        self.setup_picker.setVisible(bool(setups))
        self.introduction.setVisible(not setups and self.tabs.isHidden())
        self.setup_picker.setCurrentIndex(index if index >= 0 else 0)
        self.setup_picker.blockSignals(False)
        self._setup_changed()

    def _setup_changed(self, _index: int = -1) -> None:
        if (self._selected_setup_id != self.setup_picker.currentData()
                or self._selected_revision != self._heads.get(self.setup_picker.currentIndex())):
            self.comparison_card.hide()
        self._selected_setup_id = str(self.setup_picker.currentData() or "")
        self._selected_revision = self._heads.get(self.setup_picker.currentIndex())
        self.adapt_button.setText(self.tr("Edit variant…") if self._selected_revision else self.tr("Adapt to this computer…"))
        self.adapt_button.setEnabled(bool(self._selected_setup_id))
        self.history_button.setEnabled(bool(self._selected_revision))
        selected = bool(self._selected_setup_id)
        for button in (self.compare_button, self.apply_button, self.export_button, self.reference_button, self.adapt_button):
            button.setVisible(selected)
        self.history_button.setVisible(self._selected_revision is not None)
        self.remove_button.setVisible(selected and self._selected_setup_id not in self._protected_ids)
        self.diff_saved_button.setVisible(selected and len(self._documents) > 1)
        self.compare_button.setEnabled(selected)
        self.apply_button.setEnabled(selected)
        self.export_button.setEnabled(selected)
        self.remove_button.setEnabled(selected and self._selected_setup_id not in self._protected_ids)
        self._refresh_reference_button()
        self._refresh_progress_status()

    def _refresh_reference_button(self) -> None:
        selected = self._selected_setup_id
        try:
            active = bool(selected) and SetupLibrary().get_active_reference() == selected
        except (OSError, ValueError):
            active = False
        label = self.tr("Clear reference") if active else self.tr("Set as reference")
        self.reference_button.setEnabled(bool(selected))
        self.reference_button.setText(label)
        self.reference_button.setAccessibleName(label)
        self.reference_button.setToolTip(label if active else self.tr("Mark this configuration as your active drift reference"))

    def _refresh_progress_status(self) -> None:
        self.progress_status.show()
        try:
            self._progress_records = SetupProgressStore().list()
            binding = (SetupLibrary().review_binding(self._selected_setup_id, self._selected_revision)
                       if self._selected_setup_id and self._progress_records else "")
        except (OSError, ValueError) as exc:
            self.progress_status.setText(self.tr("Saved setup progress is unavailable: %1").replace("%1", str(exc)))
            return
        records = [record for record in self._progress_records if record.get("setup_id") == self._selected_setup_id
                   and record.get("review_binding", "") == binding]
        if not records:
            self.progress_status.clear()
            self.progress_status.hide()
            return
        latest = max(records, key=lambda record: float(record.get("started_at", 0)))
        counts: dict[str, int] = {}
        for state in latest.get("steps", {}).values():
            status = str(state.get("status", "not_started"))
            counts[status] = counts.get(status, 0) + 1
        summary = ", ".join(f"{count} {status.replace('_', ' ')}" for status, count in sorted(counts.items()))
        self.progress_status.setText(self.tr("Previous review %1: %2. Compare with this computer before starting a new review.")
                                     .replace("%1", str(latest.get("status", "unknown")))
                                     .replace("%2", summary))

    def focus_reference(self, identifier: str, report: object = None) -> None:
        """Open only the requested active reference. Never start an apply flow."""
        self.reload_setup_library()
        index = self.setup_picker.findData(identifier)
        try:
            available = index > 0 and SetupLibrary().get_active_reference() == identifier
        except (OSError, ValueError):
            available = False
        if not available:
            self.setup_picker.setCurrentIndex(0)
            self.set_status(self.tr("This reference is no longer active. Refresh Overview and compare again."))
            return
        self.setup_picker.setCurrentIndex(index)
        if getattr(report, "reference_id", "") == identifier:
            self.show_comparison(report)
        else:
            self.compareRequested.emit(identifier)

    def show_comparison(self, comparison: object) -> None:
        entries = tuple(getattr(comparison, "entries", ()))
        counts: dict[str, int] = {}
        for entry in entries:
            status_name = str(getattr(entry, "category", getattr(entry, "status", "unknown")))
            counts[status_name] = counts.get(status_name, 0) + 1
        summary_parts = ", ".join(
            f"{count} {status_name.replace('_', ' ')}" for status_name, count in sorted(counts.items())
        )
        self.comparison_summary_label.setText(
            self.tr("%1 items compared (%2).")
            .replace("%1", str(len(entries)))
            .replace("%2", summary_parts or self.tr("no entries"))
        )
        self.comparison_card.show()
        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("Configuration comparison"))
        dialog.setAccessibleName(self.tr("Read-only comparison with this computer"))
        dialog.resize(760, 520)
        layout = QVBoxLayout(dialog)
        stamp = getattr(comparison, "sampled_at", 0)
        timestamp = QLabel(self.tr("Read at %1").replace("%1", datetime.fromtimestamp(stamp).astimezone().strftime("%Y-%m-%d %H:%M") if stamp else self.tr("Time unavailable")))
        layout.addWidget(timestamp)
        reference_id = getattr(comparison, "reference_id", "")
        if reference_id:
            name = QLabel(dialog)
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setText(getattr(comparison, "reference_name", ""))
            layout.addWidget(name)
        table = QTableView(dialog)
        table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        model = QStandardItemModel(dialog)
        model.setHorizontalHeaderLabels((self.tr("Type"), self.tr("Item"), self.tr("Status"), self.tr("Current"), self.tr("Target"), self.tr("Details")))
        for entry in getattr(comparison, "entries", ()):
            fields = ("kind", "title", "category" if reference_id else "status", "current", "desired", "message")
            model.appendRow([QStandardItem(self.tr(str(getattr(entry, key, "")).replace("_", " ")) if key in {"category", "status"}
                                           else str(getattr(entry, key, ""))) for key in fields])
        table.setModel(model)
        table.setSortingEnabled(True)
        layout.addWidget(table)
        table.resizeColumnsToContents()
        if (header := table.horizontalHeader()) is not None:
            header.setStretchLastSection(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        changed = tuple(entry.identity for entry in entries if reference_id and entry.kind == "setting"
                        and entry.category in {"drifted_unapplied", "drifted_externally"})
        if changed:
            review = buttons.addButton(self.tr("Review changed settings…"), QDialogButtonBox.ButtonRole.ActionRole)
            if review is not None:
                review.clicked.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        self._dialogs.append(dialog)
        dialog.finished.connect(lambda _result: self._dialogs.remove(dialog) if dialog in self._dialogs else None)
        if dialog.exec() == QDialog.DialogCode.Accepted and changed:
            self.settingsReviewRequested.emit(reference_id, changed)
        if dialog in self._dialogs:
            self._dialogs.remove(dialog)

    def begin_progress(self, progress_id: str, document_id: str, profile: TweakProfile | None = None) -> None:
        self._active_progress_id = progress_id
        self._active_document_id = document_id
        self._active_profile = profile

    def record_skipped_steps(self, progress_id: str, steps: tuple[str, ...], message: str) -> bool:
        """Persist explicit skips before any remaining setup step can mutate the host."""
        try:
            store = SetupProgressStore()
            for step in steps:
                store.update(progress_id, step, "skipped")
        except (OSError, ValueError) as exc:
            self.set_status(self.tr("An explicitly skipped step could not be saved. No setup changes were started. %1")
                            .replace("%1", str(exc)))
            self._refresh_progress_status()
            return False
        self.set_status(message)
        self._refresh_progress_status()
        return True

    def on_application_review_started(self, item: Any) -> bool:
        if not self._active_progress_id:
            return True
        from core.tasks.setup_configurations import SetupProgressStore
        try:
            SetupProgressStore().update(self._active_progress_id, f"app:{item.item_id}", "running")
        except (OSError, ValueError):
            self.set_status(self.tr("Progress could not be saved. Recheck installed apps before continuing."))
            return False
        return True

    def on_application_review_stopped(self, item: Any, status: str) -> None:
        if not self._active_progress_id:
            return
        try:
            SetupProgressStore().update(self._active_progress_id, f"app:{item.item_id}", status)
        except (OSError, ValueError):
            self.set_status(self.tr("The stopped review could not be saved in setup progress."))

    def on_setup_action_prepared(self, ticket: Any) -> bool:
        state = getattr(self.main_window, "_application_review_state", None)
        item = state.get("current") if isinstance(state, dict) else None
        if item is None or not self._active_progress_id:
            return True
        try:
            SetupProgressStore().update(self._active_progress_id, f"app:{item.item_id}", "running", plan_id=str(ticket.plan.plan_id))
        except (OSError, ValueError):
            self.set_status(self.tr("The exact review could not be linked to saved setup progress."))
            return False
        return True

    def on_application_item_finished(self, item: Any, outcome: Any) -> bool:
        if not self._active_progress_id:
            return True
        status = "succeeded" if bool(getattr(outcome, "success", False)) else "failed"
        try:
            SetupProgressStore().update(self._active_progress_id, f"app:{item.item_id}", status,
                                        plan_id=str(getattr(outcome, "plan_id", "")),
                                        action_run_id=str(getattr(outcome, "run_id", "")))
        except (OSError, ValueError):
            self.set_status(self.tr("The application result remains in Activity; setup progress could not be updated."))
            return False
        if status != "succeeded":
            self.set_status(self.tr("Application setup stopped after a failed step. Compare again before requesting a new review."))
        return status == "succeeded"

    def set_results(self, outcome: object) -> None:
        if not self._active_progress_id:
            return
        successful = str(getattr(outcome, "status", "")) == "succeeded"
        results = tuple(getattr(outcome, "results", ()))
        for item in results:
            if bool(getattr(item, "skipped", False)):
                continue
            status = "succeeded" if bool(getattr(item, "success", False)) else "failed"
            try:
                SetupProgressStore().update(self._active_progress_id, f"app:{item.item_id}", status,
                                            plan_id=str(getattr(item, "plan_id", "")),
                                            action_run_id=str(getattr(item, "run_id", "")))
            except (OSError, ValueError):
                successful = False
        if not successful:
            self.set_status(self.tr("Application setup stopped. Compare again before reviewing the remaining steps."))
            self._refresh_progress_status()
            return
        try:
            active_run = next((record for record in SetupProgressStore().list()
                               if record.get("id") == self._active_progress_id), None)
        except (OSError, ValueError) as exc:
            self.set_status(self.tr("Saved setup progress could not be checked, so later settings were not started. %1")
                            .replace("%1", str(exc)))
            return
        if active_run is not None and any(step.startswith("app:") and state.get("status") in {"not_started", "running"}
                                          for step, state in active_run.get("steps", {}).items()):
            self.set_status(self.tr("This app review batch is verified. Rechecking the remaining apps before desktop settings."))
            self._refresh_progress_status()
            self.continueSetupRequested.emit(self._active_document_id, self._active_progress_id)
            return
        try:
            document = SetupLibrary().get(self._active_document_id)
        except (OSError, ValueError) as exc:
            self.set_status(self.tr("The saved configuration could not be read, so later settings were not started. %1")
                            .replace("%1", str(exc)))
            return
        profile = self._active_profile or document.profile
        if profile.settings:
            self.profileReviewRequested.emit(self._active_progress_id, profile)
        else:
            skipped = any(state.get("status") == "skipped" for state in active_run.get("steps", {}).values()) if active_run else False
            self.set_status(self.tr("Selected applications are verified; some steps were explicitly skipped.") if skipped
                            else self.tr("Selected applications are verified. This configuration has no desktop settings."))
        self._refresh_progress_status()

    def set_status(self, message: str) -> None:
        self.status.setText(str(message))
        self.status.setVisible(bool(message))

    def set_profile_notice(self, message: str, error: bool = False) -> None:
        self.set_status(message)

    def set_pending_application(self, payload: object) -> None:
        if isinstance(payload, dict) and set(payload) == {"name", "app_id", "source", "installation", "ref", "version", "size"}:
            if any(not isinstance(value, str) for value in payload.values()):
                self.set_status(self.tr("The selected application could not be added."))
                return
            try:
                installed = InstalledApplication(**payload)
                self._pending_app = setup_app_from_installed(installed)
                self._show_editor(True)
                self.setup_name.setFocus()
                self.set_status(self.tr("Selected %1. Choose any settings and save it in a named configuration.").replace("%1", installed.name))
            except (TypeError, ValueError):
                self.set_status(self.tr("The selected application could not be added."))

    def set_pending_profile(self, profile: TweakProfile) -> None:
        self._pending_profile = profile
        self._show_editor(True)
        self.setup_name.setText(profile.name)
        self.set_status(self.tr("Selected settings profile %1. Add apps if you want, then save the configuration.").replace("%1", profile.name))

    def finish_profile(self, result: object) -> None:
        if not self._active_progress_id:
            return
        entries = tuple(getattr(result, "entries", ()))
        failed = getattr(result, "status", "") in {"blocked", "cancelled", "interrupted", "failed"}
        for item in entries:
            status = setup_setting_status(item.status)
            failed = failed or status in {"failed", "unavailable", "interrupted"}
            try:
                plan_id = ""
                run_id = str(getattr(item, "run_id", ""))
                if run_id:
                    from core.actions.stores import ActionRunStore
                    action_run = ActionRunStore().get(run_id)
                    plan_id = str(getattr(action_run, "plan_id", "")) if action_run is not None else ""
                SetupProgressStore().update(self._active_progress_id, f"setting:{item.id}", status,
                                            plan_id=plan_id, action_run_id=run_id)
            except (OSError, ValueError):
                failed = True
        skipped = any(getattr(item, "status", "") == "skipped" for item in entries)
        self.set_status(self.tr("Settings finished with a failure. Compare again before continuing.") if failed
                        else self.tr("Some settings were explicitly skipped. Compare again to verify the current computer.") if skipped
                        else self.tr("Configuration steps finished. Compare again to verify the current computer."))
        self._refresh_progress_status()

    def skip_profile_step(self, progress_id: str, profile: TweakProfile) -> None:
        for identifier, _value in profile.settings:
            try:
                SetupProgressStore().update(progress_id, f"setting:{identifier}", "skipped")
            except (OSError, ValueError):
                self.set_status(self.tr("Skipped settings could not be saved in setup progress."))
                break
        self.set_status(self.tr("Desktop settings were explicitly skipped. Compare again to check this computer."))
        self._refresh_progress_status()

    def record_profile_review_stopped(self, progress_id: str, profile: TweakProfile, status: str, message: str) -> None:
        for identifier, _value in profile.settings:
            try:
                SetupProgressStore().update(progress_id, f"setting:{identifier}", status)
            except (OSError, ValueError) as exc:
                self.set_status(self.tr("The stopped setting review could not be saved. %1").replace("%1", str(exc)))
                self._refresh_progress_status()
                return
        self.set_status(message)
        self._refresh_progress_status()

    def finish_setup_without_apps(self) -> None:
        if not self._active_progress_id:
            return
        document = SetupLibrary().get(self._active_document_id)
        profile = self._active_profile or document.profile
        if profile.settings:
            self.profileReviewRequested.emit(self._active_progress_id, profile)
        else:
            skipped = False
            try:
                record = next((item for item in SetupProgressStore().list() if item.get("id") == self._active_progress_id), None)
                skipped = bool(record and any(state.get("status") == "skipped" for state in record.get("steps", {}).values()))
            except (OSError, ValueError):
                pass
            self.set_status(self.tr("Some unavailable steps were explicitly skipped. Compare again to verify the computer.")
                            if skipped else self.tr("This configuration is already satisfied."))
        self._refresh_progress_status()

    def cleanup(self, timeout_ms: int = 1000) -> bool:
        del timeout_ms
        return True


class SetupConfigurationsPlugin(PluginInterface):
    """Hidden Overview child route discovered by global search and task cards."""

    def __init__(self):
        self._context: dict[str, Any] = {}
        self._widget: SetupConfigurationsPage | None = None

    def metadata(self) -> PluginMetadata:
        return plugin_metadata_for_module(__name__)

    def set_context(self, context: dict) -> None:
        self._context = dict(context)

    def create_widget(self) -> QWidget:
        if self._widget is None:
            main = self._context.get("main_window")
            self._widget = SetupConfigurationsPage(main)
            self._widget.main_window = main
            if main is not None:
                self._widget.set_platform_profile(getattr(main, "_platform_profile", None))
        return self._widget
