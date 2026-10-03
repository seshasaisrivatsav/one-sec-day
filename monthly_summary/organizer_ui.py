from monthly_summary.paths import runtime_dir
from pathlib import Path
import uuid
from PySide6 import QtWidgets
from monthly_summary import organizer

class Organizer(QtWidgets.QWidget):
    def __init__(self,worker,tabs,parent=None):
        super().__init__(parent);self.worker=worker;self.tabs=tabs;self.job=None;self.plan=None;self.failed=False
        layout=QtWidgets.QVBoxLayout(self)
        title=QtWidgets.QLabel('MEDIA ORGANIZER');title.setStyleSheet('font-size:24px;font-weight:bold');layout.addWidget(title)
        note=QtWidgets.QLabel('Move media from Dump into its parent year’s month folders, then Photos / Videos. Existing folder names are reused.');note.setWordWrap(True);layout.addWidget(note)
        self.inputs=QtWidgets.QWidget();form=QtWidgets.QGridLayout(self.inputs);layout.addWidget(self.inputs)
        self.dump=QtWidgets.QLineEdit('G:/HOME_MEDIA_POST_2024/CAMERA_UPLOADS/2026/Dump');self.dump.textChanged.connect(self.invalidate)
        browse=QtWidgets.QPushButton('Browse…');browse.clicked.connect(self.browse)
        form.addWidget(QtWidgets.QLabel('Dump folder'),0,0);form.addWidget(self.dump,0,1);form.addWidget(browse,0,2)
        self.source=QtWidgets.QComboBox();self.source.addItems(['Camera','Phone']);self.source.currentTextChanged.connect(self.invalidate)
        self.recursive=QtWidgets.QCheckBox('Include subfolders');self.recursive.setChecked(True);self.recursive.toggled.connect(self.invalidate)
        form.addWidget(QtWidgets.QLabel('Media source'),1,0);form.addWidget(self.source,1,1);form.addWidget(self.recursive,1,2)
        self.scan_button=QtWidgets.QPushButton('1. Preview organization');self.scan_button.clicked.connect(self.preview)
        self.move_button=QtWidgets.QPushButton('2. Move listed files');self.move_button.clicked.connect(self.move)
        buttons=QtWidgets.QHBoxLayout();buttons.addWidget(self.scan_button);buttons.addWidget(self.move_button);layout.addLayout(buttons)
        self.table=QtWidgets.QTableWidget(0,4);self.table.setHorizontalHeaderLabels(['Capture date','Type','Source file','Destination'])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents);self.table.horizontalHeader().setStretchLastSection(True);layout.addWidget(self.table,1)
        self.status=QtWidgets.QLabel('Preview first. Moving preserves file content and names, adding a suffix only for collisions.');self.status.setWordWrap(True);layout.addWidget(self.status)
        self.progress=QtWidgets.QProgressBar();self.progress.setRange(0,1000);layout.addWidget(self.progress)
        self.log=QtWidgets.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumHeight(150);layout.addWidget(self.log);self.refresh()
    def browse(self):
        path=QtWidgets.QFileDialog.getExistingDirectory(self,'Select Dump folder',self.dump.text())
        if path:
            self.dump.setText(path)
            if 'MOBILE' in path.upper():self.source.setCurrentText('Phone')
            elif 'CAMERA' in path.upper():self.source.setCurrentText('Camera')
    def invalidate(self,*args):
        self.plan=None
        if hasattr(self,'table'):self.table.setRowCount(0);self.refresh()
    def refresh(self):
        busy=self.job is not None;self.inputs.setEnabled(not busy);self.scan_button.setEnabled(not busy)
        self.move_button.setEnabled(not busy and bool(self.plan and self.plan['rows']))
        self.tabs.tabBar().setEnabled(not busy)
    def start(self,action,fn):
        self.action=action;self.failed=False;self.job=self.worker(fn,self);self.refresh();self.progress.setRange(0,0)
        self.job.progress.connect(self.on_progress);self.job.result.connect(self.result);self.job.error.connect(self.error);self.job.finished.connect(self.finished);self.job.start()
    def on_progress(self,n,total,text):
        self.status.setText(text)
        if total:self.progress.setRange(0,1000);self.progress.setValue(round(n/total*1000))
    def preview(self):
        path=self.dump.text().strip();source='mobile' if self.source.currentText()=='Phone' else 'camera';recursive=self.recursive.isChecked()
        self.invalidate();self.start('preview',lambda progress:organizer.plan(path,source,recursive,progress))
    def move(self):
        plan=self.plan;self.journal=runtime_dir()/'media-organizer'/f'moves-{uuid.uuid4().hex}.jsonl'
        self.start('move',lambda progress:organizer.move(plan,self.journal,progress))
    def result(self,result):
        if self.action=='preview':
            self.plan=result;self.table.setRowCount(len(result['rows']))
            for i,row in enumerate(result['rows']):
                for j,key in enumerate(['capture','kind','source','destination']):
                    item=QtWidgets.QTableWidgetItem(row[key]);item.setToolTip(row[key]+'\n'+row.get('warning',''));self.table.setItem(i,j,item)
            self.log.setPlainText('\n'.join(r['path']+' — '+r['reason'] for r in result['issues']))
            self.status.setText(f"{len(result['rows'])} files ready to move into {result['yearroot']}; {len(result['issues'])} left for review.")
        else:
            self.plan=None;self.status.setText(f"Moved {result['completed']} files. Journal: {result['journal']}")
            self.log.appendPlainText('Completed. Files with issues remain in Dump. Click Preview to refresh.');self.table.setRowCount(0)
    def error(self,text):
        self.failed=True;self.plan=None;self.status.setText('Stopped: '+text);self.log.appendPlainText(text)
        if self.action=='move':self.log.appendPlainText('Some moves may already be complete. Journal: '+str(self.journal)+'. Preview again before continuing.')
        QtWidgets.QMessageBox.warning(self,'Organizer stopped',text)
    def finished(self):
        self.job.deleteLater();self.job=None;self.progress.setRange(0,1000)
        if not self.failed:self.progress.setValue(1000)
        self.refresh()
