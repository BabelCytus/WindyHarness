"""周额度对照必须先核实完整性、版本和研究质量。仅用本地虚构材料。"""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from windyharness import comparison as weeks
from windyharness.store import digest, encode, load


class Pairs(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        with patch("pathlib.Path.cwd", return_value=self.root):
            self.path = weeks.example("sample")
        self.folder = self.path.parent

    def case(self, *, tag="test", offset=0, a=50,b=30,error=.5,kind="simulated",
             tweak=None, checks=None):
        def pin(name, data):
            raw = encode(data)
            (self.folder/name).write_bytes(raw)
            return dict(file=name,sha256=digest(raw))
        pair = dict(pair=tag)
        for label, amount in (("A",a),("D",b)):
            data = load(self.folder/(label+".json"))
            data["since"] += offset
            data["until"] += offset
            model, = data["observations"]
            model["kind"] = kind
            meter = model["account"]["weekly"]
            for event in ("first","last"):
                meter[event][0] += offset
                meter[event][2] += offset
            meter["delta_pp"] = meter["last"][1] = amount
            if label=="D" and tweak:
                tweak(data,model,meter)
            pair[label] = dict(pin(tag+label+".json",data),endpoint_error_pp=error)
        review = dict(pair,**dict.fromkeys(weeks.GATES,True))
        review.update(checks or {})
        pair["review"] = pin(tag+"-review.json",review)
        return pair

    def compare(self,*pairs):
        plan = self.folder/"test.json"
        plan.write_bytes(encode(dict(pairs=pairs)))
        return weeks.assess(plan)

    def rejected(self,*pairs):
        result = self.compare(*pairs)
        self.assertEqual(result["state"],"pending")
        self.assertIsNone(result["drop_fraction"])
        self.assertIsNone(result["real_drop_fraction"])

    def test_known_fixture_and_boundary(self):
        demo = weeks.assess(self.path)
        self.assertEqual(demo["state"],"simulation_only")
        self.assertIsNone(demo["real_drop_fraction"])
        self.assertEqual(demo["pp_per_accepted_unit"],dict(A=10,D=6))
        self.assertEqual(demo["reading_bounds"],[1-31/49,1-29/51])
        for b, relation in [(30,"at_least"),(35,"overlaps"),(40,"below"),(60,"below")]:
            out = self.compare(self.case(b=b))
            self.assertEqual(out["relation_to_30_percent"],relation)
        self.assertEqual(self.compare(self.case(b=35,error=0))["relation_to_30_percent"],"at_least")
        self.assertEqual(self.compare(self.case(a=30,b=21,error=0))["relation_to_30_percent"],"at_least")
        self.assertIsNone(self.compare(self.case())["pp_per_accepted_unit"])

    def test_no_selective_omission_or_average_of_ratios(self):
        p = self.case()
        gap = 2*weeks.WEEK
        good = self.case(tag="pair2",offset=gap,a=10,b=10)
        out = self.compare(p,good)
        self.assertAlmostEqual(out["drop_fraction"],1-40/60)
        self.rejected(p,self.case(tag="pair3",offset=gap,checks={"quality_passed_both":False}))
        self.rejected(p,self.case(tag="pair4",offset=gap-1))
        self.rejected(p,self.case(tag="pair5",offset=gap,kind="observed"))
        self.rejected(p,p)

    def test_all_gates_precede_result(self):
        self.rejected()
        for field in weeks.GATES:
            self.rejected(self.case(checks={field:False}))
        for fields in (dict(error=None),dict(a=1),dict(b=100),dict(kind="estimated"),dict(error=-.1)):
            self.rejected(self.case(**fields))
        for tweak in (lambda d,m,w:d.update(since=2),lambda d,m,w:w.update(delta_pp=None),
                      lambda d,m,w:w["last"].__setitem__(2,0),lambda d,m,w:m.update(kind="observed"),
                      lambda d,m,w:m.update(sessions=2),lambda d,m,w:w.update(samples=1),
                      lambda d,m,w:w.update(delta_pp=40),lambda d,m,w:w["first"].__setitem__(1,50)):
            self.rejected(self.case(tweak=tweak))

    def test_pin_all_material(self):
        for key in ("A","D","review"):
            pair=self.case()
            (self.folder/pair[key]["file"]).write_text("changed")
            self.rejected(pair)
        pair=self.case()
        pair["D"]["endpoint_error_pp"]=0
        self.rejected(pair)
