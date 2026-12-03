from pathlib import Path
from PySide6 import QtCore,QtWidgets
from monthly_summary import summary_services as services

class MediaModel(QtCore.QAbstractTableModel):
    headers=['Use','Type / source','Capture time','Filename','Planned name','Flags','Notes']
    def __init__(self,parent=None):super().__init__(parent);self.rows=[];self.text=[];self.search=[]
    def load(self,rows):
        self.beginResetModel();self.rows=rows
        self.text=[['',r['kind']+' / '+r['source'],services.timestamp(r['capture_local']),Path(r['path']).name,r['proposed_name'],', '.join(services.flags(r)),r.get('warnings','')] for r in rows]
        self.search=[(' '.join(str(v) for v in r.values())+' '+' '.join(t)).casefold() for r,t in zip(rows,self.text)]
        self.endResetModel()
    def rowCount(self,parent=QtCore.QModelIndex()):return 0 if parent.isValid() else len(self.rows)
    def columnCount(self,parent=QtCore.QModelIndex()):return 7
    def headerData(self,section,orientation,role):
        if role==QtCore.Qt.DisplayRole:return self.headers[section] if orientation==QtCore.Qt.Horizontal else section+1
    def data(self,index,role=QtCore.Qt.DisplayRole):
        if not index.isValid():return None
        r=self.rows[index.row()]
        if role==QtCore.Qt.DisplayRole:return self.text[index.row()][index.column()]
        if role==QtCore.Qt.CheckStateRole and index.column()==0:return QtCore.Qt.Checked if r.get('included',True) else QtCore.Qt.Unchecked
        if role==QtCore.Qt.ToolTipRole:return r['path']+'\n'+r['capture_local']
    def flags(self,index):return QtCore.Qt.ItemIsEnabled|QtCore.Qt.ItemIsSelectable|(QtCore.Qt.ItemIsUserCheckable if index.column()==0 else QtCore.Qt.NoItemFlags)
    def setData(self,index,value,role=QtCore.Qt.EditRole):
        if role!=QtCore.Qt.CheckStateRole or index.column()!=0:return False
        self.rows[index.row()]['included']=value in (QtCore.Qt.Checked,QtCore.Qt.Checked.value)
        self.dataChanged.emit(index,index,[role]);return True

class MediaFilter(QtCore.QSortFilterProxyModel):
    def __init__(self,parent=None):super().__init__(parent);self.query=''
    def filterAcceptsRow(self,row,parent):return self.query in self.sourceModel().search[row]
    def search_text(self,text):self.query=text.casefold();self.invalidateFilter()

class MediaView(QtWidgets.QTableView):
    def setRowCount(self,count):
        if count==0:self.model().sourceModel().load([])
