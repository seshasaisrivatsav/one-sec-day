"""Simple desktop UI: folders, rename preview, ordered list and export progress."""
from pathlib import Path
from datetime import datetime
import sys,uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6 import QtCore,QtWidgets,QtGui
from monthly_summary import core,job_control
from monthly_summary.paths import runtime_dir

def configure_font(app):
    font_path=Path('C:/Windows/Fonts/segoeui.ttf')
    if font_path.exists():
        font_id=QtGui.QFontDatabase.addApplicationFont(str(font_path))
        families=QtGui.QFontDatabase.applicationFontFamilies(font_id)
        if families:app.setFont(QtGui.QFont(families[0],10))

class Job(QtCore.QThread):
    progress=QtCore.Signal(float,float,str)
    result=QtCore.Signal(object)
    error=QtCore.Signal(str)
    cancelled=QtCore.Signal(str)
    def __init__(self,fn,parent=None): super().__init__(parent);self.fn=fn;self.control=job_control.Control()
    def run(self):
        def progress(*args):self.control.checkpoint();self.progress.emit(*args)
        try:
            with job_control.active(self.control):
                self.control.checkpoint();result=self.fn(progress);self.control.checkpoint();self.result.emit(result)
        except job_control.Cancelled as e:self.cancelled.emit(str(e))
        except Exception as e:self.error.emit(str(e))

class Window(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('Media Toolkit');self.resize(1150,800)
        self.rows=[];self.issues=[];self.job=None;self.action='';self.problem=False;self.export_after_scan=False
        root=QtWidgets.QWidget();self.setCentralWidget(root);layout=QtWidgets.QVBoxLayout(root)
        title=QtWidgets.QLabel('MONTHLY SUMMARY');title.setStyleSheet('font-size:24px;font-weight:bold');layout.addWidget(title)
        layout.addWidget(QtWidgets.QLabel('All videos in capture order, followed by all photos in capture order. Original video audio is retained.'))
        self.inputs=QtWidgets.QGroupBox('Choose folders — any input may be left empty');grid=QtWidgets.QGridLayout(self.inputs);layout.addWidget(self.inputs)
        self.folders=[]
        for i,(label,source,kind) in enumerate([('Phone videos','mobile','video'),('Camera videos','camera','video'),('Phone photos','mobile','photo'),('Camera photos','camera','photo')]):
            edit=QtWidgets.QLineEdit();button=QtWidgets.QPushButton('Browse…')
            button.clicked.connect(lambda checked=False,e=edit:self.browse(e));edit.textChanged.connect(self.invalidate)
            grid.addWidget(QtWidgets.QLabel(label),i,0);grid.addWidget(edit,i,1);grid.addWidget(button,i,2);self.folders.append((edit,source,kind))
        self.month=QtWidgets.QDateEdit();self.month.setDisplayFormat('yyyy-MM');self.month.setCalendarPopup(True);self.month.setDate(QtCore.QDate.currentDate().addMonths(-1));self.month.dateChanged.connect(self.invalidate)
        self.recursive=QtWidgets.QCheckBox('Include subfolders');self.recursive.toggled.connect(self.invalidate)
        grid.addWidget(QtWidgets.QLabel('Month'),4,0);grid.addWidget(self.month,4,1);grid.addWidget(self.recursive,4,2)
        self.modified_fallback=QtWidgets.QCheckBox('Use Date modified when capture date is missing');self.modified_fallback.toggled.connect(self.invalidate)
        grid.addWidget(self.modified_fallback,6,0,1,3)
        detect_bar=QtWidgets.QHBoxLayout()
        auto=QtWidgets.QPushButton('Auto-detect archive month')
        auto.clicked.connect(lambda:self.detect())
        detect_bar.addWidget(auto)
        for label,source in [('Detect from phone parent…','mobile'),('Detect from camera parent…','camera')]:
            button=QtWidgets.QPushButton(label);button.clicked.connect(lambda checked=False,s=source:self.detect_parent(s));detect_bar.addWidget(button)
        grid.addLayout(detect_bar,5,0,1,3)
        bar=QtWidgets.QHBoxLayout();layout.addLayout(bar)
        self.scan_button=QtWidgets.QPushButton('1. Scan / preview names');self.rename_button=QtWidgets.QPushButton('2. Rename listed files');self.save_button=QtWidgets.QPushButton('Save file list…')
        for b in [self.scan_button,self.rename_button,self.save_button]:bar.addWidget(b)
        self.scan_button.clicked.connect(self.scan);self.rename_button.clicked.connect(self.rename);self.save_button.clicked.connect(self.save_list)
        self.table=QtWidgets.QTableWidget(0,6);self.table.setHorizontalHeaderLabels(['Order','Type / source','Capture timestamp','Current filename','Export / renamed filename','Notes'])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers);self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows);self.table.setSortingEnabled(False)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents);self.table.horizontalHeader().setStretchLastSection(True);layout.addWidget(self.table,1)
        self.settings=QtWidgets.QWidget();options=QtWidgets.QHBoxLayout(self.settings);layout.addWidget(self.settings)
        self.resolution=QtWidgets.QComboBox();self.resolution.addItems(core.SIZES);self.resolution.setCurrentText('4K')
        self.seconds=QtWidgets.QSpinBox();self.seconds.setRange(1,30);self.seconds.setValue(5);self.seconds.setSuffix(' seconds / photo')
        self.zoom=QtWidgets.QCheckBox('Gentle photo zoom');self.zoom.setChecked(True)
        self.encoder=QtWidgets.QComboBox();self.encoder.addItem('Auto GPU / CPU fallback','auto');self.encoder.addItem('CPU only','cpu')
        options.addWidget(QtWidgets.QLabel('Export at 30 fps:'));options.addWidget(self.resolution);options.addWidget(self.seconds);options.addWidget(self.zoom);options.addWidget(self.encoder);options.addStretch()
        self.export_button=QtWidgets.QPushButton('3. Export monthly video…');options.addWidget(self.export_button);self.export_button.clicked.connect(self.export)
        self.status=QtWidgets.QLabel('Choose folders, then scan. Scanning does not rename anything.');self.status.setWordWrap(True);layout.addWidget(self.status)
        self.progress=QtWidgets.QProgressBar();self.progress.setRange(0,1000);layout.addWidget(self.progress)
        controls=QtWidgets.QHBoxLayout();layout.addLayout(controls)
        self.pause_button=QtWidgets.QPushButton('Pause');self.stop_button=QtWidgets.QPushButton('Stop')
        controls.addWidget(self.pause_button);controls.addWidget(self.stop_button);controls.addStretch()
        self.pause_button.clicked.connect(self.toggle_pause);self.stop_button.clicked.connect(self.stop_job)
        self.log=QtWidgets.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumHeight(130);layout.addWidget(self.log)
        self.tabs=QtWidgets.QTabWidget()
        self.takeCentralWidget();self.tabs.addTab(root,'Monthly Summary')
        from monthly_summary.utilities_ui import Utilities
        self.utilities=Utilities(Job,self.tabs);self.tabs.addTab(self.utilities,'Utilities')
        from monthly_summary.organizer_ui import Organizer
        self.organizer=Organizer(Job,self.tabs);self.tabs.addTab(self.organizer,'Media Organizer')
        self.setCentralWidget(self.tabs);self.tabs.setCurrentIndex(2)
        self.update_buttons()
    def browse(self,edit):
        path=QtWidgets.QFileDialog.getExistingDirectory(self,'Select media folder',edit.text())
        if path:edit.setText(path)
    def invalidate(self,*args):
        self.rows=[];self.issues=[];self.table.setRowCount(0);self.update_buttons()
    def update_buttons(self):
        busy=self.job is not None
        self.pause_button.setEnabled(busy);self.stop_button.setEnabled(busy)
        if not busy:self.pause_button.setText('Pause')
        if hasattr(self,'tabs'):self.tabs.tabBar().setEnabled(not busy)
        self.inputs.setEnabled(not busy);self.settings.setEnabled(not busy);self.scan_button.setEnabled(not busy)
        for b in [self.rename_button,self.save_button]:b.setEnabled(not busy and bool(self.rows))
        self.export_button.setEnabled(not busy and (bool(self.rows) or any(e.text().strip() for e,_,_ in self.folders)))
    def start(self,action,fn):
        self.action=action;self.problem=False;self.job=Job(fn,self);self.update_buttons();self.progress.setRange(0,0)
        self.job.progress.connect(self.on_progress);self.job.result.connect(self.on_result);self.job.error.connect(self.on_error);self.job.cancelled.connect(self.on_cancelled);self.job.finished.connect(self.on_finished);self.job.start()
    def toggle_pause(self):
        if not self.job:return
        try:
            if self.job.control.paused:self.job.control.resume();self.pause_button.setText('Pause');self.status.setText('Resuming…')
            else:self.job.control.pause();self.pause_button.setText('Resume');self.status.setText('Paused — Resume to continue, or Stop to end this job.')
        except OSError as e:QtWidgets.QMessageBox.warning(self,'Pause unavailable',str(e))
    def stop_job(self):
        if self.job:
            self.job.control.stop();self.pause_button.setEnabled(False);self.stop_button.setEnabled(False);self.status.setText('Stopping…')
    def on_cancelled(self,text):
        self.problem=True;self.export_after_scan=False
        if self.action in {'scan','rename','detect'}:self.rows=[];self.table.setRowCount(0)
        self.status.setText(text);self.log.appendPlainText(text)
    def on_progress(self,n,total,text):
        if self.job and (self.job.control.paused or self.job.control.stopped):return
        self.status.setText(text)
        if total:self.progress.setRange(0,1000);self.progress.setValue(round(1000*n/total))
    def on_result(self,result):
        if self.action=='detect':
            sources,notes=result
            for edit,source,kind in self.folders:
                if source in self.detect_types:
                    match=next((r for r in sources if r['type']==source and r['kind']==kind),None)
                    edit.setText(match['path'] if match else '')
            self.recursive.setChecked(True);self.log.setPlainText('\n'.join(notes))
            self.status.setText('Folders detected. Click Scan / preview names to read dates and build the list.' if sources else 'No matching media folders found. See details below or choose folders manually.')
        elif self.action=='scan':
            self.rows,self.issues=result;self.populate();self.log.clear()
            for issue in self.issues:self.log.appendPlainText(issue['path']+' — '+issue['reason'])
            self.status.setText(f'{len(self.rows)} media for {self.month.date().toString("yyyy-MM")}; {len(self.issues)} issues. Review the list, then rename or export.')
        elif self.action=='rename':
            self.rows=result;self.populate();self.log.appendPlainText('Rename journal: '+str(self.journal))
        else:
            self.log.appendPlainText('Export complete: '+result);self.status.setText('Complete: '+result)
    def on_error(self,text):
        self.problem=True;self.status.setText('Stopped: '+text);self.log.appendPlainText(text)
        if self.action=='rename':self.invalidate();self.log.appendPlainText('Some files may already be renamed. Scan again; completed renames are safe to repeat.')
        QtWidgets.QMessageBox.warning(self,'Operation stopped',text)
    def on_finished(self):
        self.job.deleteLater();self.job=None;self.progress.setRange(0,1000)
        if not self.problem:self.progress.setValue(1000)
        self.update_buttons()
        if self.action=='scan' and self.export_after_scan:
            self.export_after_scan=False
            if not self.problem and self.rows:QtCore.QTimer.singleShot(0,self.export)
            elif not self.problem:
                self.status.setText('No dated media matched the selected month. Check the month, folders, Include subfolders, and issues below.')
                QtWidgets.QMessageBox.information(self,'No media to export',self.status.text())
    def populate(self):
        self.table.setRowCount(len(self.rows))
        for i,r in enumerate(self.rows):
            values=[str(i+1),r['kind']+' / '+r['source'],r['capture_local'],Path(r['path']).name,r['proposed_name'],r.get('warnings','')]
            for col,value in enumerate(values):
                item=QtWidgets.QTableWidgetItem(value);item.setToolTip(r['path']+'\n'+value);self.table.setItem(i,col,item)
    def scan(self):
        sources=[dict(path=e.text().strip(),type=s,kind=k) for e,s,k in self.folders if e.text().strip()]
        if not sources:QtWidgets.QMessageBox.information(self,'Folders','Choose at least one folder.');return
        month=self.month.date().toString('yyyy-MM');recursive=self.recursive.isChecked()
        fallback=self.modified_fallback.isChecked()
        self.rows=[];self.start('scan',lambda progress:core.scan(sources,month,recursive,progress,modified_fallback=fallback))
    def detect_parent(self,source):
        path=QtWidgets.QFileDialog.getExistingDirectory(self,'Choose '+source+' month or year folder')
        if path:self.detect({source:path})
    def detect(self,parents=None):
        self.detect_types=set(parents) if parents else {'mobile','camera'}
        month=self.month.date().toString('yyyy-MM')
        self.invalidate();self.start('detect',lambda progress:core.detect_folders(month,parents,progress))
    def rename(self):
        self.journal=runtime_dir()/'monthly-summary'/f'renames-{uuid.uuid4().hex}.jsonl'
        self.start('rename',lambda progress:core.rename(self.rows,self.journal,progress))
    def save_list(self):
        path,_=QtWidgets.QFileDialog.getSaveFileName(self,'Save ordered filenames','monthly-files.txt','Text (*.txt)')
        if path:
            try:Path(path).write_text('\n'.join(f'{i+1}. {r["kind"]} | {r["capture_local"]} | {r["path"]} | planned: {r["proposed_name"]}' for i,r in enumerate(self.rows)),encoding='utf-8')
            except OSError as e:QtWidgets.QMessageBox.warning(self,'Save failed',str(e))
    def export(self):
        if not self.rows:
            self.export_after_scan=True;self.scan();return
        default=str(Path.home()/'Videos'/(self.month.date().toString('yyyy_MM')+'_summary.mp4'))
        output,_=QtWidgets.QFileDialog.getSaveFileName(self,'Export monthly summary',default,'MP4 (*.mp4)')
        if not output:return
        size=self.resolution.currentText();seconds=self.seconds.value();zoom=self.zoom.isChecked();mode=self.encoder.currentData()
        self.start('export',lambda progress:core.export(self.rows,output,size,seconds,zoom,progress,encoding_mode=mode))
    def closeEvent(self,event):
        if self.job is not None or self.organizer.job is not None or self.utilities.job is not None:
            QtWidgets.QMessageBox.information(self,'Work in progress','Wait for the current operation to finish before closing.');event.ignore()
        else:event.accept()

from monthly_summary.summary_ui import enhanced_window
Window=enhanced_window(Window)

if __name__=='__main__':
    app=QtWidgets.QApplication(sys.argv);app.setStyle('Fusion');configure_font(app);window=Window();window.show();sys.exit(app.exec())
