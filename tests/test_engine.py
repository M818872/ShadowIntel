import unittest
from engine import *
class EngineTests(unittest.TestCase):
    def setUp(self):
        self.db=connect(":memory:")
    def tearDown(self):
        self.db.close()
    def test_domain(self):
        self.assertEqual(domain_name(" Example.org. "),"example.org")
        for bad in ("localhost","https://example.org","127.0.0.1","a..org"):
            with self.assertRaises(ValueError): domain_name(bad)
    def test_demo(self):
        cid=demo(self.db)
        self.assertEqual(len(rows(self.db,"evidence",cid)),2)
        self.assertIn("synthetic://dns",report(self.db,cid))
        for e in rows(self.db,"evidence",cid): self.assertEqual(digest(e["content"]),e["sha256"])
    def test_case_isolation(self):
        a=demo(self.db)
        b=create_case(self.db,"Other","Question")
        with self.assertRaises(ValueError): add_finding(self.db,b,"claim","High",[rows(self.db,"evidence",a)[0]["id"]])
    def test_hash(self):
        self.assertNotEqual(digest("original"),digest("modified"))
if __name__=="__main__": unittest.main()
