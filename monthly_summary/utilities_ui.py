"""Preview and run the four adapted capture-date rename utilities."""
from pathlib import Path
import uuid
from PySide6 import QtWidgets
from monthly_summary import core, organizer
from monthly_summary.paths import runtime_dir

UTILITIES = [
    ('Rename phone videos', 'phone_video_rename.ps1', 'mobile', 'video'),
    ('Rename camera videos', 'renameByDateSingleFolder.ps1', 'camera', 'video'),
    ('Rename phone photos', 'phone_photo_rename.ps1', 'mobile', 'photo'),
    ('Rename camera photos', 'nameMediaWithDate.ps1', 'camera', 'photo'),
    ('Move camera media into year / month folders', 'Media Organizer', 'camera', 'move'),
    ('Move phone media into year / month folders', 'Media Organizer', 'mobile', 'move'),
    ('Rename all media — auto-detect phone/camera', 'renameAllMedia.ps1', 'auto', 'auto'),
]

class Utilities(QtWidgets.QWidget):
    def __init__(self, worker, tabs, parent=None):
        super().__init__(parent)
        self.worker=worker; self.tabs=tabs; self.job=None; self.rows=[]; self.plan=None; self.failed=False
        layout=QtWidgets.QVBoxLayout(self)
        title=QtWidgets.QLabel('UTILITIES'); title.setStyleSheet('font-size:24px;font-weight:bold'); layout.addWidget(title)
        note=QtWidgets.QLabel('Rename by capture date or move media from Dump into the corresponding year / month / Photos or Videos folders. Preview before applying. File contents and embedded metadata stay unchanged.'); note.setWordWrap(True); layout.addWidget(note)
        self.inputs=QtWidgets.QWidget(); form=QtWidgets.QFormLayout(self.inputs); layout.addWidget(self.inputs)
        self.utility=QtWidgets.QComboBox()
        for label,script,source,kind in UTILITIES: self.utility.addItem(label, (script,source,kind))
        self.utility.currentIndexChanged.connect(self.invalidate); form.addRow('Utility',self.utility)
        folder_row=QtWidgets.QWidget(); folder_layout=QtWidgets.QHBoxLayout(folder_row); folder_layout.setContentsMargins(0,0,0,0)
        self.folder=QtWidgets.QLineEdit(); self.folder.textChanged.connect(self.invalidate)
        browse=QtWidgets.QPushButton('Browse…'); browse.clicked.connect(self.browse)
        folder_layout.addWidget(self.folder); folder_layout.addWidget(browse); form.addRow('Media folder',folder_row)
        self.month=QtWidgets.QLineEdit(); self.month.setPlaceholderText('All dates, or enter YYYY-MM'); self.month.textChanged.connect(self.invalidate); form.addRow('Month (optional)',self.month)
        self.recursive=QtWidgets.QCheckBox('Include subfolders'); self.recursive.toggled.connect(self.invalidate); form.addRow(self.recursive)
        self.modified_fallback=QtWidgets.QCheckBox('Use Date modified when capture date is missing'); self.modified_fallback.toggled.connect(self.invalidate); form.addRow(self.modified_fallback)
        self.timezone=QtWidgets.QComboBox(); self.timezone.setEditable(True)
        self.timezone.addItems(['Auto — embedded offset / travel profile','America/Chicago','America/New_York','America/Denver','America/Los_Angeles','Asia/Kolkata','UTC'])
        self.timezone.currentTextChanged.connect(self.invalidate); form.addRow('Capture timezone',self.timezone)
        zone_note=QtWidgets.QLabel('Auto keeps embedded offsets, uses your travel profile for UTC phone timestamps, and preserves camera local clocks. An override converts known instants; dates without offsets keep their clock time.'); zone_note.setWordWrap(True); form.addRow(zone_note)
        self.script=QtWidgets.QLabel(); form.addRow('Based on',self.script)
        buttons=QtWidgets.QHBoxLayout(); layout.addLayout(buttons)
        self.preview_button=QtWidgets.QPushButton('1. Preview filenames'); self.preview_button.clicked.connect(self.preview); buttons.addWidget(self.preview_button)
        self.apply_button=QtWidgets.QPushButton('2. Rename listed files'); self.apply_button.clicked.connect(self.apply); buttons.addWidget(self.apply_button)
        self.table=QtWidgets.QTableWidget(0,4); self.table.setHorizontalHeaderLabels(['Capture date','Current file','New filename','Notes'])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers); self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents); self.table.horizontalHeader().setStretchLastSection(True); layout.addWidget(self.table,1)
        self.status=QtWidgets.QLabel('Choose a utility and folder, then preview.'); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.progress=QtWidgets.QProgressBar(); self.progress.setRange(0,1000); layout.addWidget(self.progress)
        self.log=QtWidgets.QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(150); layout.addWidget(self.log)
        self.utility.setCurrentIndex(6)
        self.invalidate()

    def browse(self):
        path=QtWidgets.QFileDialog.getExistingDirectory(self,'Select media folder',self.folder.text())
        if path: self.folder.setText(path)

    def invalidate(self,*args):
        self.rows=[]; self.plan=None
        if hasattr(self,'table'):
            self.table.setRowCount(0); self.script.setText(self.utility.currentData()[0]); self.refresh()

    def refresh(self):
        busy=self.job is not None
        self.inputs.setEnabled(not busy); self.preview_button.setEnabled(not busy)
        moving=self.utility.currentData()[2]=='move'
        self.preview_button.setText('1. Preview moves' if moving else '1. Preview filenames')
        self.apply_button.setText('2. Move listed files' if moving else '2. Rename listed files')
        self.month.setEnabled(not moving)
        self.apply_button.setEnabled(not busy and (bool(self.plan and self.plan['rows']) if moving else any(Path(r['path']).name != r['proposed_name'] for r in self.rows)))
        self.tabs.tabBar().setEnabled(not busy)

    def start(self,action,fn):
        if self.job is not None:return
        self.action=action; self.failed=False; self.job=self.worker(fn,self); self.refresh(); self.progress.setRange(0,0)
        self.job.progress.connect(self.on_progress); self.job.result.connect(self.result); self.job.error.connect(self.error); self.job.finished.connect(self.finished); self.job.start()

    def on_progress(self,n,total,text):
        self.status.setText(text)
        if total: self.progress.setRange(0,1000); self.progress.setValue(round(1000*n/total))

    def preview(self):
        path=self.folder.text().strip()
        if not path: QtWidgets.QMessageBox.information(self,'Folder required','Choose a media folder.'); return
        _,source,kind=self.utility.currentData(); month=self.month.text().strip(); recursive=self.recursive.isChecked()
        self.invalidate(); self.log.clear()
        fallback=self.modified_fallback.isChecked()
        zone=self.timezone.currentText().strip(); zone=None if zone.startswith('Auto') else zone
        if kind=='move':
            self.start('preview_moves',lambda progress:organizer.plan(path,source,recursive,progress,timezone_override=zone,allow_other_years=True,modified_fallback=fallback))
        else:
            self.start('preview',lambda progress:core.scan([dict(path=path,type=source,kind=kind)],month,recursive,progress,timezone_override=zone,modified_fallback=fallback,allow_unreadable_fallback=True))

    def apply(self):
        if self.job is not None:return
        if self.utility.currentData()[2]=='move':
            if not self.plan or not self.plan['rows']:return
            plan=self.plan; self.journal=runtime_dir()/'utilities'/f'moves-{uuid.uuid4().hex}.jsonl'
            self.start('move',lambda progress:organizer.move(plan,self.journal,progress)); return
        if not self.rows:return
        rows=list(self.rows); self.journal=runtime_dir()/'utilities'/f'renames-{uuid.uuid4().hex}.jsonl'
        self.start('rename',lambda progress:core.rename(rows,self.journal,progress))

    def result(self,result):
        if self.action=='preview_moves':
            self.plan=result; self.rows=[]
            self.table.setHorizontalHeaderLabels(['Capture date','Current file','Destination','Notes'])
            self.table.setRowCount(len(result['rows']))
            for i,row in enumerate(result['rows']):
                for j,key in enumerate(['capture','source','destination','warning']):
                    item=QtWidgets.QTableWidgetItem(row.get(key,'')); item.setToolTip(row.get(key,'')); self.table.setItem(i,j,item)
            self.log.setPlainText('\n'.join(r['path']+' — '+r['reason'] for r in result['issues']))
            self.status.setText(f"{len(result['rows'])} files ready to move; {len(result['issues'])} issues. Timezone and date determine the year and month."); return
        if self.action=='move':
            self.plan=None; self.rows=[]; self.table.setRowCount(0)
            self.status.setText(f"Moved {result['completed']} files."); self.log.appendPlainText('Move journal: '+str(self.journal)); return
        self.table.setHorizontalHeaderLabels(['Capture date','Current file','New filename','Notes'])
        if self.action=='preview':
            self.rows,issues=result
            self.log.setPlainText('\n'.join(r['path']+' — '+r['reason'] for r in issues))
            changes=sum(Path(r['path']).name!=r['proposed_name'] for r in self.rows)
            self.status.setText(f'{len(self.rows)} files found; {changes} names to change; {len(issues)} issues. Review the preview, then rename.')
        else:
            self.rows=result; self.status.setText('Renaming complete.'); self.log.appendPlainText('Rename journal: '+str(self.journal))
        self.table.setRowCount(len(self.rows))
        for i,row in enumerate(self.rows):
            for j,value in enumerate([row['capture_local'],row['path'],row['proposed_name'],row.get('warnings','')]):
                item=QtWidgets.QTableWidgetItem(value); item.setToolTip(value); self.table.setItem(i,j,item)

    def error(self,text):
        self.failed=True; self.rows=[]; self.plan=None; self.table.setRowCount(0); self.status.setText('Stopped: '+text); self.log.appendPlainText(text)
        if self.action in ('rename','move'): self.log.appendPlainText('Some changes may already be complete. Preview again before continuing. Journal: '+str(self.journal))
        QtWidgets.QMessageBox.warning(self,'Utility stopped',text)

    def finished(self):
        self.job.deleteLater(); self.job=None; self.progress.setRange(0,1000)
        if not self.failed:self.progress.setValue(1000)
        self.refresh()
