import unittest
from intel import overview
class IntelTests(unittest.TestCase):
    def test_overview(self):
        e={"source":"a","subject":"b","object":"c","relation":"DNS"}
        self.assertEqual(overview([e,e]),{"sources":1,"entities":2,"types":{"DNS":2}})
    def test_empty(self):
        self.assertEqual(overview([])["entities"],0)
