"""Monthly Summary workflow, layered over the shared job and tab controls."""
from pathlib import Path
import time,re,shutil
from PySide6 import QtCore,QtWidgets
from monthly_summary import core,summary_services as services,job_control

def enhanced_window(Base):
    class SummaryWindow(Base):
        def __init__(self):
            self.retry_task=None;self.retry_available=False
            self.ready=False
            super().__init__()
            self.resize(1380,950);self.tabs.setCurrentIndex(0)
            self.encoder.addItem('GPU + HDR tone mapping (experimental)','auto_hdr')
            self.encoder.setToolTip('Auto preserves existing HDR tone mapping. Experimental GPU HDR can change brightness/color; compare a short export first.')
            self.skip_bad_photos=QtWidgets.QCheckBox('Skip damaged photos (report)')
            self.settings.layout().insertWidget(4,self.skip_bad_photos)
            root=self.tabs.widget(0);layout=root.layout()
            self.setStyleSheet('''QMainWindow,QTabWidget::pane {background:#141c28;color:#e6edf7;}
                QWidget {font-size:13px;background:#141c28;color:#e6edf7;} QLabel,QGroupBox,QCheckBox {color:#e6edf7;}
                QGroupBox {border:1px solid #35445b;border-radius:8px;margin-top:12px;padding:14px;}
                QGroupBox::title {subcontrol-origin:margin;left:12px;}
                QLineEdit,QDateEdit,QSpinBox,QComboBox,QPlainTextEdit,QTableWidget {background:#1d293b;color:#e6edf7;border:1px solid #40516a;padding:5px;selection-background-color:#245e91;}
                QPushButton {background:#293b53;color:#e6edf7;border:1px solid #48607d;border-radius:5px;padding:8px 12px;}
                QPushButton:hover {background:#365576;} QPushButton:disabled {color:#8894a5;background:#242c39;}
                QPushButton#primary {background:#146fc0;border-color:#3699e9;font-weight:bold;}
                QHeaderView::section,QTabBar::tab {background:#25344a;color:#e6edf7;padding:8px;border:0;}
                QTabBar::tab:selected {background:#146fc0;}
                QProgressBar {border:1px solid #40516a;border-radius:4px;text-align:center;color:#fff;min-height:20px;}
                QProgressBar::chunk {background:#278bd7;}
            ''')
            self.inputs.setTitle('Individual folders (optional)');self.inputs.hide()
            sources=QtWidgets.QGroupBox('1  ·  Sources');grid=QtWidgets.QGridLayout(sources)
            self.parents={}
            for i,(source,label) in enumerate([('mobile','Phone folder'),('camera','Camera folder')]):
                edit=QtWidgets.QLineEdit();edit.setPlaceholderText('Select a month folder containing photos and videos')
                button=QtWidgets.QPushButton('Browse…');button.clicked.connect(lambda checked=False,e=edit:self.browse(e))
                grid.addWidget(QtWidgets.QLabel(label),i,0);grid.addWidget(edit,i,1);grid.addWidget(button,i,2)
                self.parents[source]=edit;edit.textChanged.connect(self.invalidate)
            self.advanced=QtWidgets.QCheckBox('Use individual photo / video folders');self.advanced.toggled.connect(self.inputs.setVisible);self.advanced.toggled.connect(self.invalidate)
            grid.addWidget(self.advanced,2,0,1,2)
            # Month remains visible in either folder mode.
            self.inputs.layout().removeWidget(self.month)
            datebar=QtWidgets.QHBoxLayout()
            self.filter_month=QtWidgets.QCheckBox('Filter to month');datebar.addWidget(self.filter_month);datebar.addWidget(self.month)
            self.month.setEnabled(False);self.filter_month.toggled.connect(self.month.setEnabled);self.filter_month.toggled.connect(self.invalidate)
            self.ordering=QtWidgets.QComboBox();self.ordering.addItem('All media by filename date','chronological');self.ordering.addItem('Videos first, then photos','videos_first')
            self.ordering.currentIndexChanged.connect(self.invalidate);datebar.addWidget(self.ordering);datebar.addStretch()
            grid.addLayout(datebar,3,0,1,3)
            self.source_hint=QtWidgets.QLabel('All media in the selected folders and their subfolders. Month filtering is optional.');self.source_hint.setWordWrap(True);grid.addWidget(self.source_hint,4,0,1,3)
            self.source_panel=sources;layout.insertWidget(2,sources)
            project_bar=QtWidgets.QHBoxLayout();layout.insertLayout(2,project_bar)
            self.open_project_button=QtWidgets.QPushButton('Open project…');self.save_project_button=QtWidgets.QPushButton('Save project…')
            project_bar.addWidget(self.open_project_button);project_bar.addWidget(self.save_project_button);project_bar.addStretch()
            self.open_project_button.clicked.connect(self.open_project);self.save_project_button.clicked.connect(self.save_project)
            self.scan_button.setText('Scan media');self.rename_button.setText('Rename files (optional)');self.export_button.setText('Export monthly video…');self.export_button.setObjectName('primary')
            review=QtWidgets.QHBoxLayout();layout.insertLayout(layout.indexOf(self.table),review)
            self.search=QtWidgets.QLineEdit();self.search.setPlaceholderText('Filter filenames, dates or flags…');self.search_timer=QtCore.QTimer(self);self.search_timer.setSingleShot(True);self.search_timer.setInterval(200);self.search_timer.timeout.connect(self.filter_rows);self.search.textChanged.connect(lambda:self.search_timer.start())
            self.duplicates=QtWidgets.QPushButton('Find exact duplicates');self.duplicates.clicked.connect(self.find_duplicates)
            self.include_all=QtWidgets.QPushButton('Include all');self.include_all.clicked.connect(lambda:self.include_rows(True))
            self.exclude_flags=QtWidgets.QPushButton('Exclude flagged');self.exclude_flags.clicked.connect(lambda:self.include_rows(False,True))
            for widget in [self.search,self.duplicates,self.include_all,self.exclude_flags]:review.addWidget(widget)
            from monthly_summary.media_table import MediaModel,MediaFilter,MediaView
            old=self.table;index=layout.indexOf(old);layout.removeWidget(old);old.deleteLater()
            self.table=MediaView();self.media_model=MediaModel(self);self.media_filter=MediaFilter(self);self.media_filter.setSourceModel(self.media_model);self.table.setModel(self.media_filter)
            self.table.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
            self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows);self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
            self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Interactive);self.table.horizontalHeader().setStretchLastSection(True)
            for col,width in enumerate([50,130,220,240,240,150,300]):self.table.setColumnWidth(col,width)
            layout.insertWidget(index,self.table,1);self.media_model.dataChanged.connect(lambda *args:(self.refresh_estimate(),self.update_buttons()))
            self.estimate_label=QtWidgets.QLabel();self.estimate_label.setWordWrap(True);layout.insertWidget(layout.indexOf(self.settings),self.estimate_label)
            outbar=QtWidgets.QHBoxLayout();layout.insertLayout(layout.indexOf(self.settings),outbar)
            self.output_dir=QtWidgets.QLineEdit(str(Path.home()/'Videos'));browse=QtWidgets.QPushButton('Output folder…');browse.clicked.connect(lambda:self.browse(self.output_dir))
            self.cache_button=QtWidgets.QPushButton('Retry cleanup');self.cache_button.clicked.connect(self.clear_cache)
            outbar.addWidget(self.output_dir,1);outbar.addWidget(browse);outbar.addWidget(self.cache_button);self.output_browse=browse
            workbar=QtWidgets.QHBoxLayout();layout.insertLayout(layout.indexOf(self.settings),workbar)
            self.working_dir=QtWidgets.QLineEdit();self.working_dir.setPlaceholderText('Working folder: same as output (or select an SSD)')
            self.work_browse=QtWidgets.QPushButton('Working folder...');self.work_browse.clicked.connect(lambda:self.browse(self.working_dir))
            self.recovery_button=QtWidgets.QPushButton('Resume / discard...');self.recovery_button.clicked.connect(self.recovery_dialog)
            workbar.addWidget(self.working_dir,1);workbar.addWidget(self.work_browse);workbar.addWidget(self.recovery_button)
            self.tune_button=QtWidgets.QPushButton('Tune render speed');self.tune_button.clicked.connect(self.tune_speed);workbar.addWidget(self.tune_button)
            toolsbar=QtWidgets.QHBoxLayout();layout.insertLayout(layout.indexOf(self.settings)+1,toolsbar)
            self.preview_button=QtWidgets.QPushButton('Preview selected...');self.preview_button.clicked.connect(self.preview_export)
            self.retry_button=QtWidgets.QPushButton('Retry last export');self.retry_button.clicked.connect(self.retry_export)
            self.stall_minutes=QtWidgets.QSpinBox();self.stall_minutes.setRange(1,30);self.stall_minutes.setValue(5);self.stall_minutes.setSuffix(' min without progress')
            self.stall_minutes.setToolTip('Paused time is excluded. Final MP4 faststart joining has a minimum 30-minute quiet grace period.')
            toolsbar.addWidget(self.preview_button);toolsbar.addWidget(self.retry_button);toolsbar.addStretch();toolsbar.addWidget(QtWidgets.QLabel('Stall detection:'));toolsbar.addWidget(self.stall_minutes)
            self.metrics=QtWidgets.QLabel('');layout.insertWidget(layout.indexOf(self.progress)+1,self.metrics)
            self.timer=QtCore.QTimer(self);self.timer.setInterval(1000);self.timer.timeout.connect(self.tick)
            self.elapsed=0;self.fraction=0;self.reused=set();self.last_tick=time.monotonic()
            self.preferences_timer=QtCore.QTimer(self);self.preferences_timer.setSingleShot(True);self.preferences_timer.timeout.connect(self.save_preferences)
            for e,_,_ in self.folders:e.textChanged.connect(self.changed)
            for e in self.parents.values():e.textChanged.connect(self.changed)
            for signal in [self.month.dateChanged,self.filter_month.toggled,self.ordering.currentIndexChanged,self.recursive.toggled,self.modified_fallback.toggled,self.advanced.toggled,self.resolution.currentTextChanged,self.seconds.valueChanged,self.zoom.toggled,self.skip_bad_photos.toggled,self.encoder.currentIndexChanged,self.output_dir.textChanged,self.working_dir.textChanged,self.stall_minutes.valueChanged]:signal.connect(self.changed)
            try:self.restore_settings(services.load_preferences())
            except (ValueError,TypeError,AttributeError):self.log.appendPlainText('Some saved settings were invalid; using defaults.')
            self.ready=True;self.update_buttons();self.refresh_estimate()
            # Preserve access to every control on smaller screens and high DPI displays.
            scroll=QtWidgets.QScrollArea();scroll.setWidgetResizable(True);self.tabs.removeTab(0);scroll.setWidget(root);self.tabs.insertTab(0,scroll,'Monthly Summary');self.tabs.setCurrentIndex(0)

        def settings_data(self):
            return dict(parents={k:e.text() for k,e in self.parents.items()},folders=[e.text() for e,_,_ in self.folders],advanced=self.advanced.isChecked(),month=self.month.date().toString('yyyy-MM'),filter_month=self.filter_month.isChecked(),ordering=self.ordering.currentData(),recursive=self.recursive.isChecked(),fallback=self.modified_fallback.isChecked(),resolution=self.resolution.currentText(),seconds=self.seconds.value(),zoom=self.zoom.isChecked(),encoder=self.encoder.currentData(),output_dir=self.output_dir.text(),skip_bad_photos=self.skip_bad_photos.isChecked(),working_dir=self.working_dir.text(),stall_minutes=self.stall_minutes.value())

        def restore_settings(self,data):
            self.stall_minutes.setValue(int(data.get('stall_minutes',5)))
            self.working_dir.setText(str(data.get('working_dir','')))
            self.skip_bad_photos.setChecked(bool(data.get('skip_bad_photos',False)))
            self.filter_month.setChecked(bool(data.get('filter_month',False)))
            self.ordering.setCurrentIndex(max(0,self.ordering.findData(data.get('ordering','chronological'))))
            for k,e in self.parents.items():e.setText(str(data.get('parents',{}).get(k,'')))
            for (e,_,_),value in zip(self.folders,data.get('folders',[])):e.setText(str(value))
            date=QtCore.QDate.fromString(str(data.get('month',''))+'-01','yyyy-MM-dd')
            if date.isValid():self.month.setDate(date)
            for widget,key,default in [(self.advanced,'advanced',False),(self.recursive,'recursive',True),(self.modified_fallback,'fallback',False),(self.zoom,'zoom',True)]:widget.setChecked(bool(data.get(key,default)))
            self.resolution.setCurrentText(data.get('resolution','4K'));self.seconds.setValue(int(data.get('seconds',5)))
            self.encoder.setCurrentIndex(max(0,self.encoder.findData(data.get('encoder','auto'))));self.output_dir.setText(str(data.get('output_dir',Path.home()/'Videos')))

        def changed(self,*args):
            if self.ready:self.preferences_timer.start(400);self.refresh_estimate()

        def save_preferences(self):
            try:services.save_json(services.preferences_path(),self.settings_data())
            except OSError as e:self.log.appendPlainText('Could not save preferences: '+str(e))

        def invalidate(self,*args):
            super().invalidate(*args)
            if self.ready:self.refresh_estimate()

        def update_buttons(self):
            super().update_buttons()
            if not self.ready:return
            busy=self.job is not None
            for widget in [self.source_panel,self.table,self.open_project_button,self.save_project_button,self.duplicates,self.include_all,self.exclude_flags,self.output_dir,self.output_browse,self.cache_button,self.working_dir,self.work_browse,self.recovery_button,self.tune_button]:widget.setEnabled(not busy)
            self.preview_button.setEnabled(not busy and bool(services.selected(self.rows)))
            self.retry_button.setEnabled(not busy and self.retry_available and self.retry_task is not None)
            self.stall_minutes.setEnabled(not busy)
            self.export_button.setEnabled(not busy and (bool(services.selected(self.rows)) or (not self.rows and (any(e.text().strip() for e in self.parents.values()) or any(e.text().strip() for e,_,_ in self.folders)))))

        def scan(self):
            sources=([dict(path=e.text().strip(),type=s,kind=k) for e,s,k in self.folders if e.text().strip()] if self.advanced.isChecked() else [dict(path=e.text().strip(),type=k,kind='auto') for k,e in self.parents.items() if e.text().strip()])
            if not sources:QtWidgets.QMessageBox.information(self,'Choose sources','Choose at least one phone or camera folder.');self.export_after_scan=False;return
            month=self.month.date().toString('yyyy-MM') if self.filter_month.isChecked() else '';fallback=self.modified_fallback.isChecked();ordering=self.ordering.currentData()
            self.rows=[];self.populate();self.start('scan',lambda p:core.scan(sources,month,True,p,modified_fallback=fallback,filename_dates=True,ordering=ordering))

        def populate(self):
            self.media_model.load(self.rows)
            if self.ready:self.filter_rows();self.refresh_estimate();self.update_buttons()

        def filter_rows(self,*args):self.media_filter.search_text(self.search.text())

        def include_rows(self,value,flagged=False):
            for row in self.rows:
                if not flagged or services.flags(row):row['included']=value
            self.populate()

        def refresh_estimate(self):
            e=services.estimate(self.rows,self.resolution.currentText(),self.seconds.value());free=''
            try:free=' · Free space: '+services.bytes_text(shutil.disk_usage(self.output_dir.text()).free)
            except OSError:pass
            if self.working_dir.text().strip():
                try:free+=' | Working drive free: '+services.bytes_text(shutil.disk_usage(self.working_dir.text()).free)
                except OSError:free+=' | Working folder not yet available'
            self.estimate_label.setText(f"2  ·  Review: {e['videos']} videos + {e['photos']} photos selected · Duration {services.duration(e['seconds'])}\nApproximate output {services.bytes_text(e['low'])}–{services.bytes_text(e['high'])} · Working space ~{services.bytes_text(e['working'])}{free}")

        def find_duplicates(self):self.start('duplicates',lambda p:services.find_duplicates(self.rows,p))

        def on_result(self,result):
            if self.action=='duplicates':
                for row in self.rows:row.pop('duplicate_of',None);row.update({'duplicate_of':result[row['path']]} if row['path'] in result else {})
                self.populate();self.status.setText(f'{len(result)} exact duplicates flagged. Review checkboxes before export.')
            elif self.action=='tune':self.status.setText(f"Tuning complete: {result['workers']} worker(s), {result['encoder']}. Synthetic sample; actual media may differ.")
            elif self.action=='cache':self.status.setText('Cleanup complete. Interrupted recovery data preserved where necessary.')
            else:
                super().on_result(result)
                if self.action in {'export','preview'} and getattr(self,'skipped_photos',0):self.status.setText(f'Complete with {self.skipped_photos} damaged photo(s) omitted: {result}. See skip report in app runtime/export-reports.')
                if self.action in {'export','preview'} and getattr(self,'cleanup_warning',''):self.status.setText('Completed - cleanup needs attention. '+self.cleanup_warning)
                if self.action=='detect':self.advanced.setChecked(True)
                if self.action=='scan':
                    self.status.setText(f'{len(self.rows)} media loaded from combined folders; {len(self.issues)} scan notes. Export uses the displayed order.')
            if self.action in {'export','preview'} and getattr(self,'chapter_warning',''):self.status.setText('Video complete. '+self.chapter_warning)
            self.refresh_estimate()

        def start(self,action,fn):
            if action in {'export','preview'}:self.retry_task=(action,fn);self.retry_available=False
            timeout=self.stall_minutes.value()*60
            original=fn
            def controlled(progress):
                control=job_control.current()
                if control:control.stall_seconds=timeout
                return original(progress)
            fn=controlled
            self.chapter_warning='';self.phase='Starting';self.cleanup_warning='';self.skipped_photos=0;self.in_preflight=False;self.elapsed=0;self.fraction=0;self.cached_fraction=0;self.reused=set();self.last_tick=time.monotonic();super().start(action,fn);self.timer.start()

        def on_progress(self,n,total,text):
            if text.startswith('SKIPPED unreadable photo:'):self.skipped_photos+=1;self.log.appendPlainText(text)
            if text.startswith('Cleanup '):self.cleanup_warning=text;self.log.appendPlainText(text)
            if text.startswith('Chapter '):
                self.log.appendPlainText(text)
                if text.startswith('Chapter warning:'):self.chapter_warning=text
            preflight=text.startswith('Preflight ')
            phase='Validating' if preflight else 'Joining' if text.startswith('Joining') else 'Copying' if text.startswith('Copying') else 'Verifying copy' if text.startswith('Verifying copied') else 'Cleanup' if text.startswith(('Cleaning','Cleanup')) else 'Complete' if text.startswith('Complete:') else 'Rendering' if text.startswith(('[h264','[libx','Rendered','Reusing')) else getattr(self,'phase','Starting')
            if phase!=getattr(self,'phase','Starting'):
                self.elapsed=0;self.fraction=0;self.cached_fraction=0;self.last_tick=time.monotonic()
            self.phase=phase;self.in_preflight=preflight
            super().on_progress(n,total,text)
            fraction=n/total if total else 0
            if text.startswith('Reusing verified segment'):self.cached_fraction+=max(0,fraction-self.fraction)
            self.fraction=fraction
            match=re.search(r'Reusing verified segment (\d+)',text)
            if match:self.reused.add(match.group(1))

        def tick(self):
            now=time.monotonic()
            if self.job and not self.job.control.paused:self.elapsed+=now-self.last_tick
            self.last_tick=now
            rendered=self.fraction-getattr(self,'cached_fraction',0)
            remaining=services.duration(self.elapsed*(1-self.fraction)/rendered) if self.elapsed>5 and rendered>.03 and self.fraction<1 else ('0:00:00' if self.fraction>=1 else 'Estimating…')
            self.metrics.setText(f"{getattr(self,'phase','Starting')} | Active time {services.duration(self.elapsed)} · Approx. remaining {remaining} · {len(self.reused)} segments reused")

        def on_finished(self):self.tick();self.timer.stop();super().on_finished()

        def tune_speed(self):
            from monthly_summary.tuning import benchmark
            directory=self.working_dir.text().strip() or self.output_dir.text();size=self.resolution.currentText()
            self.start('tune',lambda p:benchmark(directory,size,p))

        def clear_cache(self):
            from monthly_summary.cleanup import output_lock,clear_successful
            directory=self.working_dir.text().strip() or self.output_dir.text()
            def run(progress):
                with output_lock(directory):return clear_successful(directory)
            self.start('cache',run)

        def recovery_dialog(self):
            from monthly_summary import recovery
            from datetime import datetime
            directory=self.working_dir.text().strip() or self.output_dir.text()
            try:jobs=recovery.jobs(directory)
            except (OSError,ValueError) as error:QtWidgets.QMessageBox.warning(self,'Recovery',str(error));return
            dialog=QtWidgets.QDialog(self);dialog.setWindowTitle('Recovery jobs - '+directory);dialog.resize(850,400);box=QtWidgets.QVBoxLayout(dialog)
            box.addWidget(QtWidgets.QLabel('Job sizes exclude shared caches. Discard removes recovery data, never source media or exported videos.'))
            listing=QtWidgets.QListWidget();box.addWidget(listing)
            for job in jobs:listing.addItem(('Completed' if job['complete'] else 'Interrupted')+' | '+datetime.fromtimestamp(job['modified']).strftime('%Y-%m-%d %H:%M')+' | '+services.bytes_text(job['bytes'])+' | '+str(len(job['manifest']['files']))+' media | '+job['request'].get('output','Choose destination on resume'))
            buttons=QtWidgets.QHBoxLayout();box.addLayout(buttons);resume=QtWidgets.QPushButton('Resume');discard=QtWidgets.QPushButton('Discard');buttons.addWidget(resume);buttons.addWidget(discard)
            def selected():return jobs[listing.currentRow()] if 0<=listing.currentRow()<len(jobs) else None
            def resume_job():
                job=selected()
                if not job:return
                m=job['manifest'];request=job['request'];output=request.get('output','')
                if not output or Path(output).exists():output,_=QtWidgets.QFileDialog.getSaveFileName(dialog,'Resume export',str(Path(self.output_dir.text())/'resumed_summary.mp4'),'MP4 (*.mp4)')
                if not output:return
                dialog.accept();self.start('export',lambda p:core.export(m['files'],output,m['size'],m['photo_seconds'],m['zoom'],p,encoding_mode=request.get('encoding_mode','auto'),skip_bad_photos=request.get('skip_bad_photos',False),working_dir=directory,generate_chapters=request.get('generate_chapters',True)))
            def discard_job():
                job=selected()
                if not job:return
                if QtWidgets.QMessageBox.question(dialog,'Discard recovery data','Discard this job? Its completed segments will need to be rendered again.')!=QtWidgets.QMessageBox.Yes:return
                dialog.accept();self.start('cache',lambda p:recovery.discard(directory,job['folder']))
            resume.clicked.connect(resume_job);discard.clicked.connect(discard_job);dialog.exec()

        def save_project(self):
            path,_=QtWidgets.QFileDialog.getSaveFileName(self,'Save project','monthly-summary.json','Project (*.json)')
            if path:
                try:services.save_project(path,self.settings_data(),self.rows,self.issues);self.status.setText('Project saved: '+path)
                except (OSError,ValueError) as e:QtWidgets.QMessageBox.warning(self,'Save failed',str(e))

        def save_list(self):
            path,_=QtWidgets.QFileDialog.getSaveFileName(self,'Save included filenames','monthly-files.txt','Text (*.txt)')
            if path:
                try:Path(path).write_text('\n'.join(f'{i+1}. {r["kind"]} | {r["capture_local"]} | {r["path"]}' for i,r in enumerate(services.selected(self.rows))),encoding='utf-8')
                except OSError as e:QtWidgets.QMessageBox.warning(self,'Save failed',str(e))

        def open_project(self):
            path,_=QtWidgets.QFileDialog.getOpenFileName(self,'Open project','','Project (*.json)')
            if not path:return
            try:
                data=services.load_project(path);self.restore_settings(data['settings']);self.rows=data['rows'];self.issues=data['issues'];self.populate()
                missing=sum(not Path(r['path']).is_file() for r in self.rows);self.status.setText(f'Project loaded: {len(self.rows)} media, {missing} missing. Export also checks whether sources have changed.')
            except (OSError,ValueError,TypeError,KeyError) as e:QtWidgets.QMessageBox.warning(self,'Open failed',str(e))

        def on_error(self,text):
            if self.action in {'export','preview'}:self.retry_available=True
            super().on_error(text)

        def on_cancelled(self,text):
            if self.action in {'export','preview'}:self.retry_available=True
            super().on_cancelled(text)

        def retry_export(self):
            if self.retry_task and self.retry_available:self.start(*self.retry_task)

        def preview_export(self):
            from monthly_summary.preview import sample
            indices=sorted(self.media_filter.mapToSource(index).row() for index in self.table.selectionModel().selectedRows())
            rows=[self.rows[i] for i in indices if self.rows[i].get('included',True)]
            if not indices:
                included=services.selected(self.rows)
                rows=[included[i] for i in sorted({0,len(included)//2,len(included)-1})] if included else []
            try:rows=sample(rows)
            except ValueError as error:QtWidgets.QMessageBox.information(self,'Preview',str(error));return
            if QtWidgets.QMessageBox.question(self,'Short preview',f'Render {len(rows)} item(s), up to 5 seconds each, using current export settings? The full monthly selection is unchanged.')!=QtWidgets.QMessageBox.Yes:return
            output,_=QtWidgets.QFileDialog.getSaveFileName(self,'Save preview',str(Path(self.output_dir.text())/'monthly_preview.mp4'),'MP4 (*.mp4)')
            if not output:return
            size=self.resolution.currentText();seconds=min(5,self.seconds.value());zoom=self.zoom.isChecked();mode=self.encoder.currentData();skip=self.skip_bad_photos.isChecked();working=self.working_dir.text().strip() or None
            self.start('preview',lambda p:core.export(rows,output,size,seconds,zoom,p,encoding_mode=mode,skip_bad_photos=skip,working_dir=working,generate_chapters=False))

        def export(self):
            if not self.rows:self.export_after_scan=True;self.scan();return
            rows=services.render_rows(self.rows)
            if not rows:return
            months={r['capture_local'][:7] for r in rows}
            stem=next(iter(months)).replace('-','_') if len(months)==1 else 'combined'
            default=str(Path(self.output_dir.text())/(stem+'_summary.mp4'))
            output,_=QtWidgets.QFileDialog.getSaveFileName(self,'Export monthly summary',default,'MP4 (*.mp4)')
            if not output:return
            self.output_dir.setText(str(Path(output).parent));self.save_preferences()
            size=self.resolution.currentText();seconds=self.seconds.value();zoom=self.zoom.isChecked();mode=self.encoder.currentData()
            skip=self.skip_bad_photos.isChecked()
            working=self.working_dir.text().strip() or None
            self.start('export',lambda p:core.export(rows,output,size,seconds,zoom,p,encoding_mode=mode,skip_bad_photos=skip,working_dir=working))

        def closeEvent(self,event):
            super().closeEvent(event)
            if event.isAccepted():self.save_preferences()
    return SummaryWindow
