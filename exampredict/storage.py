"""Local transactional snapshots; no API keys or original PDFs in the database."""
import json
import sqlite3
from pathlib import Path
from .models import Exam, Material, CourseTopic

class WorkspaceStore:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)')
    def connect(self):
        return sqlite3.connect(self.path,timeout=10)
    def save(self,exams,materials,catalogs):
        data={'version':2,'exams':[e.model_dump() for e in exams], 'materials':[m.model_dump() for m in materials],
              'catalogs':{k:[t.model_dump() for t in v] for k,v in catalogs.items()}}
        with self.connect() as db:
            db.execute('INSERT INTO workspace VALUES (1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(json.dumps(data,ensure_ascii=False),))
    def load(self):
        with self.connect() as db:
            row=db.execute('SELECT payload FROM workspace WHERE id=1').fetchone()
        if row is None:
            return [],[],{}
        data=json.loads(row[0])
        return ([Exam.model_validate(e) for e in data['exams']], [Material.model_validate(m) for m in data.get('materials',[])],
                {k:[CourseTopic.model_validate(t) for t in v] for k,v in data.get('catalogs',{}).items()})


    def save_analysis(self,course,payload):
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS analyses (course TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            db.execute('INSERT INTO analyses VALUES (?,?) ON CONFLICT(course) DO UPDATE SET payload=excluded.payload',(course,json.dumps(payload,ensure_ascii=False)))

    def load_analysis(self,course):
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS analyses (course TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            row=db.execute('SELECT payload FROM analyses WHERE course=?',(course,)).fetchone()
        return json.loads(row[0]) if row else None
