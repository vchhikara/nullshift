"""SQLite safety-gate reference. Local synthetic use ONLY.
Actor/role arguments stand in for verified identities; never expose directly to a network.
A batch is immutable; release authorization and simulated delivery are separate.
"""
import hashlib, json, sqlite3, time
from contextlib import contextmanager

DDL='''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS batch(tenant TEXT NOT NULL, source TEXT NOT NULL, seq INTEGER NOT NULL,
 payload TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL,
 submitted_by TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0,
 model TEXT, decision TEXT, PRIMARY KEY(tenant,source,seq));
CREATE TABLE IF NOT EXISTS approval(tenant TEXT,source TEXT,seq INTEGER, digest TEXT, actor TEXT, reason TEXT,
 PRIMARY KEY(tenant,source,seq,actor), FOREIGN KEY(tenant,source,seq) REFERENCES batch);
CREATE TABLE IF NOT EXISTS outbox(tenant TEXT,source TEXT,seq INTEGER, digest TEXT, state TEXT NOT NULL,
 PRIMARY KEY(tenant,source,seq), FOREIGN KEY(tenant,source,seq) REFERENCES batch);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, ts REAL, tenant TEXT,source TEXT,seq INTEGER, actor TEXT, action TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS sink(tenant TEXT,source TEXT,seq INTEGER,digest TEXT,PRIMARY KEY(tenant,source,seq));
CREATE TRIGGER IF NOT EXISTS immutable_payload BEFORE UPDATE OF payload,digest,tenant,source,seq ON batch
 BEGIN SELECT RAISE(ABORT,'immutable batch'); END;
CREATE TRIGGER IF NOT EXISTS audit_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS audit_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'append only'); END;
'''

def canonical(payload):
    return json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)

class Gate:
    def __init__(self,path=':memory:'):
        self.db=sqlite3.connect(path,isolation_level=None)
        self.db.row_factory=sqlite3.Row; self.db.executescript(DDL)
    @contextmanager
    def tx(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
        except BaseException:
            self.db.rollback(); raise
        else: self.db.commit()
    def log(self,key,actor,action,detail):
        self.db.execute('INSERT INTO audit(ts,tenant,source,seq,actor,action,detail) VALUES(?,?,?,?,?,?,?)',(time.time(),*key,actor,action,detail))
    def get(self,key):
        r=self.db.execute('SELECT * FROM batch WHERE tenant=? AND source=? AND seq=?',key).fetchone()
        if r is None: raise KeyError(key)
        return r
    def stage(self,tenant,source,seq,payload,actor):
        if not tenant or not source or not actor or not isinstance(seq,int) or seq<1: raise ValueError('invalid envelope')
        key=(tenant,source,seq); text=canonical(payload); digest=hashlib.sha256(text.encode()).hexdigest()
        with self.tx():
            r=self.db.execute('SELECT digest FROM batch WHERE tenant=? AND source=? AND seq=?',key).fetchone()
            if r:
                if r['digest']!=digest: raise ValueError('sequence reused with different payload')
                return digest
            self.db.execute('INSERT INTO batch(tenant,source,seq,payload,digest,state,submitted_by) VALUES(?,?,?,?,?,?,?)',(*key,text,digest,'STAGED',actor))
            self.log(key,actor,'STAGED',digest)
        return digest
    def assess(self,key,digest,model,decision,actor='scorer'):
        # Only a trusted local policy worker calls this method. No direct pass if model unknown.
        if decision not in ('PASS','REVIEW','INVALID','UNAVAILABLE'): raise ValueError('invalid decision')
        if not model and decision in ('PASS','REVIEW'): raise ValueError('model required')
        with self.tx():
            r=self.get(key)
            if r['state']!='STAGED' or r['digest']!=digest: raise ValueError('stale assessment')
            state={'PASS':'ASSESSED_PASS','REVIEW':'QUARANTINED','INVALID':'INVALID','UNAVAILABLE':'HOLD'}[decision]
            self.db.execute('UPDATE batch SET state=?,model=?,decision=?,version=version+1 WHERE tenant=? AND source=? AND seq=?',(state,model,decision,*key))
            self.log(key,actor,state,canonical({'digest':digest,'model':model,'decision':decision}))
    def approve(self,key,digest,actor,role,reason):
        if role!='reviewer' or not actor or not reason: raise PermissionError('reviewer and reason required')
        with self.tx():
            r=self.get(key)
            if r['digest']!=digest or r['state']!='QUARANTINED': raise ValueError('wrong state or digest')
            if actor==r['submitted_by']: raise PermissionError('submitter cannot approve')
            self.db.execute('INSERT INTO approval VALUES(?,?,?,?,?,?)',(*key,digest,actor,reason))
            self.log(key,actor,'APPROVED',reason)
    def release(self,key,digest,expected_version,actor,role):
        if role!='release_worker': raise PermissionError('release worker required')
        with self.tx():
            r=self.get(key)
            if r['digest']!=digest or r['version']!=expected_version: raise ValueError('stale version or digest')
            if r['state'] not in ('ASSESSED_PASS','QUARANTINED'): raise ValueError('not releasable')
            if r['state']=='QUARANTINED':
                count=self.db.execute('SELECT count(*) FROM approval WHERE tenant=? AND source=? AND seq=? AND digest=?',(*key,digest)).fetchone()[0]
                if count<2: raise PermissionError('two distinct reviewers required')
            # Strict sequencing from genesis. Rejected or uncertain predecessor blocks.
            if key[2]>1:
                prev=self.get((key[0],key[1],key[2]-1))
                if prev['state']!='APPLIED': raise ValueError('predecessor not applied; reconcile/rebase')
            self.db.execute('UPDATE batch SET state=?,version=version+1 WHERE tenant=? AND source=? AND seq=?',('RELEASE_AUTHORIZED',*key))
            self.db.execute('INSERT INTO outbox VALUES(?,?,?,?,?)',(*key,digest,'PENDING'))
            self.log(key,actor,'RELEASE_AUTHORIZED',digest)
    def reject(self,key,digest,actor,role,reason):
        if role!='reviewer' or not reason: raise PermissionError('reviewer and reason required')
        with self.tx():
            r=self.get(key)
            if r['digest']!=digest or r['state'] not in ('QUARANTINED','HOLD','INVALID'): raise ValueError('not rejectable')
            if actor==r['submitted_by']: raise PermissionError('submitter cannot reject')
            self.db.execute('UPDATE batch SET state=?,version=version+1 WHERE tenant=? AND source=? AND seq=?',('REJECTED',*key))
            self.log(key,actor,'REJECTED',reason)
    def deliver(self,key,simulate_lost_ack=False):
        # Separate transactions model a sink with durable idempotency ledger. Real IGA
        # may not provide this primitive; reconcile uncertain remote effects instead.
        with self.tx():
            r=self.get(key)
            if r['state']=='APPLIED': return 'already_applied'
            if r['state']!='RELEASE_AUTHORIZED': raise ValueError('not authorized')
            o=self.db.execute('SELECT digest,state FROM outbox WHERE tenant=? AND source=? AND seq=?',key).fetchone()
            if not o or o['digest']!=r['digest']: raise ValueError('outbox mismatch')
            self.db.execute('INSERT OR IGNORE INTO sink VALUES(?,?,?,?)',(*key,r['digest']))
            s=self.db.execute('SELECT digest FROM sink WHERE tenant=? AND source=? AND seq=?',key).fetchone()
            if s['digest']!=r['digest']: raise ValueError('sink conflict')
        if simulate_lost_ack: raise TimeoutError('simulated acknowledgement lost after sink commit')
        with self.tx():
            self.db.execute('UPDATE outbox SET state=? WHERE tenant=? AND source=? AND seq=?',('ACKED',*key))
            self.db.execute('UPDATE batch SET state=?,version=version+1 WHERE tenant=? AND source=? AND seq=?',('APPLIED',*key))
            self.log(key,'dispatcher','APPLIED',r['digest'])
        return 'applied'
