"""Small unchanged-source metadata cache; no media data is stored here."""
import json,hashlib,sqlite3
from contextlib import closing
from pathlib import Path
from monthly_summary.paths import runtime_dir

def cached(path,policy,produce):
    path=Path(path);before=path.stat()
    key=hashlib.sha256(json.dumps([str(path.resolve()),before.st_size,before.st_mtime_ns,policy],sort_keys=True).encode()).hexdigest()
    db=runtime_dir()/'metadata.sqlite';db.parent.mkdir(parents=True,exist_ok=True)
    try:
        with closing(sqlite3.connect(db,timeout=5)) as connection,connection:
            connection.execute('CREATE TABLE IF NOT EXISTS records (key TEXT PRIMARY KEY, value TEXT, accessed REAL)')
            row=connection.execute('SELECT value FROM records WHERE key=?',(key,)).fetchone()
            if row:return json.loads(row[0])
    except (sqlite3.Error,ValueError):pass
    result=produce();after=path.stat()
    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError('Source changed while reading metadata: '+str(path))
    try:
        with closing(sqlite3.connect(db,timeout=5)) as connection,connection:
            connection.execute("INSERT OR REPLACE INTO records VALUES (?,?,strftime('%s','now'))",(key,json.dumps(result)))
            connection.execute('DELETE FROM records WHERE key IN (SELECT key FROM records ORDER BY accessed DESC LIMIT -1 OFFSET 20000)')
    except sqlite3.Error:pass
    return result

def probe(path):
    from monthly_summary import core
    return cached(path,{'probe_version':1},lambda:core.reel.probe(path))
