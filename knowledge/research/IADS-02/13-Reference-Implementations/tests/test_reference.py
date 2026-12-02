import unittest, tempfile
from pathlib import Path
import numpy as np
from nullshift.twin import stream
from nullshift.detect import TransitionModel, features, Rank
from nullshift.benchmark import tune
from nullshift.gate import Gate

class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'gate.db'; self.g=Gate(self.path); self.k=('tenant-a','hr',1); self.h=self.g.stage(*self.k,{'changes':[1]},'submitter')
    def tearDown(self): self.g.db.close(); self.tmp.cleanup()
    def assess(self,d='REVIEW'): self.g.assess(self.k,self.h,'v1' if d!='UNAVAILABLE' else None,d)
    def test_no_predecision_delivery(self):
        with self.assertRaises(ValueError): self.g.deliver(self.k)
        with self.assertRaises(ValueError): self.g.release(self.k,self.h,0,'worker','release_worker')
    def test_duplicate_and_conflict(self):
        self.assertEqual(self.h,self.g.stage(*self.k,{'changes':[1]},'submitter'))
        with self.assertRaises(ValueError): self.g.stage(*self.k,{'changes':[2]},'submitter')
    def test_review_and_lost_ack_restart(self):
        self.assess()
        with self.assertRaises(PermissionError): self.g.approve(self.k,self.h,'submitter','reviewer','reason')
        self.g.approve(self.k,self.h,'r1','reviewer','ticket 1')
        with self.assertRaises(PermissionError): self.g.release(self.k,self.h,1,'worker','release_worker')
        self.g.approve(self.k,self.h,'r2','reviewer','ticket 2')
        with self.assertRaises(ValueError): self.g.release(self.k,'wrong',1,'worker','release_worker')
        self.g.release(self.k,self.h,1,'worker','release_worker')
        with self.assertRaises(TimeoutError): self.g.deliver(self.k,True)
        self.assertEqual(self.g.get(self.k)['state'],'RELEASE_AUTHORIZED')
        self.g.db.close(); self.g=Gate(self.path)
        self.assertEqual(self.g.deliver(self.k),'applied'); self.assertEqual(self.g.deliver(self.k),'already_applied')
        self.assertEqual(self.g.db.execute('SELECT count(*) FROM sink').fetchone()[0],1)
    def test_invalid_never_release(self):
        self.assess('INVALID')
        with self.assertRaises(ValueError): self.g.approve(self.k,self.h,'r1','reviewer','reason')
        with self.assertRaises(ValueError): self.g.release(self.k,self.h,1,'worker','release_worker')
    def test_unavailable_holds(self):
        self.assess('UNAVAILABLE')
        self.assertEqual(self.g.get(self.k)['state'],'HOLD')
        with self.assertRaises(ValueError): self.g.release(self.k,self.h,1,'worker','release_worker')
    def test_ordering_and_rejection(self):
        self.assess(); self.g.reject(self.k,self.h,'r','reviewer','bad upstream')
        k2=('tenant-a','hr',2); h=self.g.stage(*k2,{'changes':[2]},'submitter'); self.g.assess(k2,h,'v1','PASS')
        with self.assertRaises(ValueError): self.g.release(k2,h,1,'worker','release_worker')
    def test_tenant_namespace(self):
        k2=('tenant-b','hr',1); h=self.g.stage(*k2,{'changes':[2]},'submitter'); self.g.assess(k2,h,'v1','PASS'); self.g.release(k2,h,1,'worker','release_worker'); self.g.deliver(k2)
        self.assertEqual(self.g.get(self.k)['state'],'STAGED')
    def test_roles_and_stale_version(self):
        self.assess('PASS')
        with self.assertRaises(PermissionError): self.g.release(self.k,self.h,1,'r','reviewer')
        with self.assertRaises(ValueError): self.g.release(self.k,self.h,0,'worker','release_worker')
        self.g.release(self.k,self.h,1,'worker','release_worker'); self.g.deliver(self.k)
    def test_payload_and_audit_immutable(self):
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError): self.g.db.execute("UPDATE batch SET payload='x'")
        with self.assertRaises(sqlite3.IntegrityError): self.g.db.execute('DELETE FROM audit')

class ModelTests(unittest.TestCase):
    def test_deterministic(self):
        a=list(stream(1000,41,280)); b=list(stream(1000,41,280))
        self.assertEqual([x.events for x in a],[x.events for x in b]); self.assertFalse(any(x.fault for x in a[:260]))
        self.assertTrue(any(x.fault for x in a[260:]))
    def test_training_rejects_fault(self):
        tm=TransitionModel(); b=next(b for b in stream(1000,41,280) if b.fault)
        with self.assertRaises(ValueError): tm.learn(b)
    def test_features_no_label_dependency(self):
        from dataclasses import replace
        batches=list(stream(1000,41,280)); tm=TransitionModel()
        for b in batches[:160]: tm.learn(b)
        b=next(x for x in batches if x.fault)
        a=features(b,tm); b.events=[replace(e,fault=False) for e in b.events]; b.family='unknown'; b.planned=True
        np.testing.assert_equal(a,features(b,tm))
    def test_rank_ties(self):
        r=Rank().fit([1,2,2,3]); np.testing.assert_allclose(r.score([0,2,4]),[0,.2,.8])
    def test_threshold_no_feasible_positive(self):
        self.assertGreater(tune([0,1],[3,3],0),3)

if __name__=='__main__': unittest.main()
