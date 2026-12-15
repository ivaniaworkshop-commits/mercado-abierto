import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from guest_order_r004b import initialize, connect, guest_session, reserve

A, B, K = 'a'*32, 'b'*32, 'c'*32

def item(i=A, q=1000):
    return {'id': i, 'quantity_milli': q}

class Lab(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/'synthetic.sqlite'
        initialize(self.path)
        self.db = connect(self.path)
        self.db.executemany('INSERT INTO stock VALUES (?,?,?,?,?)', [(A,2000,1296,'piece',1),(B,500,101,'kg',1)])
        self.proof = guest_session(self.db)
    def tearDown(self):
        self.db.close(); self.tmp.cleanup()
    def stock(self, i=A):
        return self.db.execute('SELECT available FROM stock WHERE id=?',(i,)).fetchone()[0]
    def orders(self):
        return self.db.execute('SELECT count(*) FROM orders').fetchone()[0]
    def reject(self, code, items, subtotal=1296, proof=None, key=K):
        with self.assertRaisesRegex(ValueError, '^'+code+'$'):
            reserve(self.db, self.proof if proof is None else proof, key, items, subtotal)
    def test_reservation(self):
        r=reserve(self.db,self.proof,K,[item(),item(B,500)],1347)
        self.assertEqual((r['status'],self.stock(),self.stock(B),self.orders()),('LAB_RESERVED',1000,0,1))
    def test_replay(self):
        r=reserve(self.db,self.proof,K,[item()],1296)
        self.db.execute('UPDATE stock SET published=0 WHERE id=?',(A,))
        replay=reserve(self.db,self.proof,K,[item()],1296)
        self.assertEqual(r['id'],replay['id']); self.assertTrue(replay['replayed']); self.assertEqual(self.stock(),1000)
    def test_conflict(self):
        reserve(self.db,self.proof,K,[item()],1296)
        self.reject('IDEMPOTENCY_CONFLICT',[item(q=2000)],2592)
        self.assertEqual(self.orders(),1)
    def test_guest_isolation(self):
        r=reserve(self.db,self.proof,K,[item()],1296)
        other=guest_session(self.db)
        s=reserve(self.db,other,K,[item()],1296)
        self.assertNotEqual(r['id'],s['id']); self.assertEqual(self.orders(),2)
    def test_unknown_guest(self):
        self.reject('GUEST',[item()],proof='0'*64); self.assertEqual(self.orders(),0)
    def test_price_change_rollback(self):
        self.reject('PRICE_CHANGED',[item()],1295); self.assertEqual(self.stock(),2000)
    def test_atomic_multi_line(self):
        self.reject('STOCK',[item(),item(B,1000)],1397); self.assertEqual(self.stock(),2000); self.assertEqual(self.orders(),0)
    def test_duplicate(self): self.reject('PRODUCT',[item(),item()])
    def test_boolean_quantity(self): self.reject('QUANTITY',[item(q=True)])
    def test_fraction_piece(self): self.reject('UNIT',[item(q=500)])
    def test_withdrawn(self):
        self.db.execute('UPDATE stock SET published=0 WHERE id=?',(A,)); self.reject('UNAVAILABLE',[item()])
    def test_concurrent_stock(self):
        self.db.execute('UPDATE stock SET available=1000 WHERE id=?',(A,))
        other=guest_session(self.db)
        def task(proof):
            db=connect(self.path)
            try:
                reserve(db,proof,K,[item()],1296); return 'PASS'
            except ValueError as e: return str(e)
            finally: db.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(task,[self.proof,other]))
        self.assertCountEqual(result,['PASS','STOCK']); self.assertEqual(self.stock(),0); self.assertEqual(self.orders(),1)
    def test_proof_not_stored_plaintext(self):
        stored=self.db.execute('SELECT proof_hash FROM guest').fetchone()[0]
        self.assertNotEqual(stored,self.proof)
    def test_extra_fields(self): self.reject('CART',[{**item(),'price':1}])

if __name__ == '__main__': unittest.main()
