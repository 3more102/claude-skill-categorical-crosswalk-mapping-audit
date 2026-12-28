import copy
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'.claude/skills/categorical-crosswalk-mapping-audit/scripts/audit.py'
spec=importlib.util.spec_from_file_location("crosswalk", SCRIPT)
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

def model():
    return {"source_labels":["A","B"],"target_labels":["x","y"],
            "claims":[{"source":"A","target":"x"},{"source":"B","target":"y"}],
            "cardinality":"one-to-one","require_target_coverage":True}

def oracle(data):
    src=data["source_labels"]; tgt=data["target_labels"]; claims=data["claims"]
    rows=[(c["source"],c["target"]) for c in claims]
    pairs=set(rows)
    known={(s,t) for s,t in pairs if s in src and t in tgt}
    forward={s:[t for t in sorted(tgt) if (s,t) in known] for s in sorted(src)}
    reverse={t:[s for s in sorted(src) if (s,t) in known] for t in sorted(tgt)}
    unknown_source=[{"source":s,"target":t} for s,t in sorted(pairs) if s not in src]
    unknown_target=[{"source":s,"target":t} for s,t in sorted(pairs) if t not in tgt]
    duplicate=[{"source":s,"target":t,"count":rows.count((s,t))} for s,t in sorted(pairs) if rows.count((s,t))>1]
    missing=[s for s,ts in forward.items() if not ts]
    uncovered=[t for t,ss in reverse.items() if not ss]
    ambiguous=[{"source":s,"targets":ts} for s,ts in forward.items() if len(ts)>1]
    collisions=[{"target":t,"sources":ss} for t,ss in reverse.items() if len(ss)>1 and data["cardinality"]=="one-to-one"]
    findings={"unknown_source_claims":unknown_source,"unknown_target_claims":unknown_target,
              "duplicate_claims":duplicate,"missing_sources":missing,
              "ambiguous_sources":ambiguous,"one_to_one_collisions":collisions,
              "required_uncovered_targets":uncovered if data["require_target_coverage"] else []}
    coverage={"declared_sources":len(src),"declared_targets":len(tgt),
              "total_claim_rows":len(rows),"valid_claim_rows":sum(p in known for p in rows),
              "distinct_valid_pairs":len(known),"covered_sources":len(src)-len(missing),
              "covered_targets":len(tgt)-len(uncovered),"uncovered_targets":uncovered}
    return {"status":"fail" if any(findings.values()) else "pass","coverage":coverage,
            "findings":findings,"cardinality":data["cardinality"],
            "require_target_coverage":data["require_target_coverage"]}

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"manifest.json"
    def call(self, raw):
        if not isinstance(raw, bytes):
            raw=json.dumps(raw).encode()
        self.p.write_bytes(raw)
        before=self.p.read_bytes()
        r=subprocess.run([sys.executable,str(SCRIPT),str(self.p)],capture_output=True,text=True,timeout=5)
        self.assertEqual(self.p.read_bytes(),before)
        return r.returncode,json.loads(r.stdout)
    def check(self,obj,code=None):
        status,result=self.call(obj)
        self.assertEqual(result,oracle(obj))
        self.assertEqual(status,code if code is not None else int(result["status"]=="fail"))
    def test_pass(self): self.check(model(),0)
    def test_many_to_one(self):
        d=model();d["cardinality"]="many-to-one";d["require_target_coverage"]=False;d["claims"][1]["target"]="x";self.check(d,0)
    def test_colliding(self):
        d=model();d["claims"][1]["target"]="x";self.check(d,1)
    def test_unknown_source(self):
        d=model();d["claims"].append({"source":"?","target":"x"});self.check(d,1)
    def test_unknown_target(self):
        d=model();d["claims"][0]["target"]="?";self.check(d,1)
    def test_unknown_both(self):
        d=model();d["claims"].append({"source":"?","target":"?"});self.check(d,1)
    def test_duplicate(self):
        d=model();d["claims"].append(d["claims"][0]);self.check(d,1)
    def test_duplicate_unknown(self):
        d=model();d["claims"].extend([{"source":"?","target":"?"}]*2);self.check(d,1)
    def test_missing(self):
        d=model();d["claims"].pop();self.check(d,1)
    def test_empty_claims(self):
        d=model();d["claims"]=[];self.check(d,1)
    def test_ambiguous_many_to_one(self):
        d=model();d["cardinality"]="many-to-one";d["claims"].append({"source":"A","target":"y"});self.check(d,1)
    def test_optional_target_coverage(self):
        d=model();d["target_labels"].append("z");d["require_target_coverage"]=False;self.check(d,0)
    def test_required_target_coverage(self):
        d=model();d["target_labels"].append("z");self.check(d,1)
    def test_case_distinct(self):
        d=model();d["source_labels"].append("a");d["target_labels"].append("X");d["claims"].append({"source":"a","target":"X"});self.check(d,0)
    def test_unicode_not_normalized(self):
        d=model();d["source_labels"]=["é","e\u0301"];d["claims"][0]["source"]="é";d["claims"][1]["source"]="e\u0301";self.check(d,0)
    def test_invalid_schema(self):
        variants=[]
        for key,value in [("source_labels",[]),("target_labels",["x","x"]),("source_labels",[True]),("target_labels",[" "]),("source_labels",[" A"]),("target_labels",["x\n"]),("source_labels",["\ud800"]),("source_labels",["\u0085x"]),("source_labels",["a"*257]),("claims",{}),("claims",[{"source":"A","target":None}]),("claims",[{"source":"A","target":"x","extra":""}]),("cardinality","one-to-many"),("require_target_coverage","false"),("require_target_coverage",1)]:
            d=model();d[key]=value;variants.append(d)
        variants.extend([[],None,True,{"source_labels":["A"]},dict(model(),extra=False)])
        for d in variants:
            with self.subTest(d=d):
                code,result=self.call(d);self.assertEqual((code,result["status"]),(2,"invalid"))
    def test_duplicate_json_keys(self):
        for raw in [b'{"a":true,"a":false}',b'{"claims":[{"source":"x","source":"y"}]}']:
            with self.subTest(raw=raw):
                code,result=self.call(raw);self.assertEqual((code,result["status"]),(2,"invalid"))
    def test_malformed_and_nonfinite(self):
        for raw in [b'\xff',b'{',b'NaN',b'1.0',b'Infinity',b'['*10000+b']'*10000,b'{}'+b' '*mod.MAX_BYTES]:
            with self.subTest(raw=raw[:20]):
                code,result=self.call(raw);self.assertEqual((code,result["status"]),(2,"invalid"))
    def test_seeded_oracle_cli(self):
        rng=random.Random(8833)
        for i in range(64):
            src=["A","B","C","D"][:rng.randint(1,4)]
            tgt=["x","y","z"][:rng.randint(1,3)]
            d={"source_labels":src,"target_labels":tgt,"cardinality":rng.choice(["many-to-one","one-to-one"]),
               "require_target_coverage":rng.choice([True,False]),
               "claims":[{"source":rng.choice(src+["?"]),"target":rng.choice(tgt+["?"])} for _ in range(rng.randrange(15))]}
            with self.subTest(i=i): self.check(d)
    def test_stable_read(self):
        self.p.write_bytes(b'{}');self.assertEqual(mod.read_stable(self.p),b'{}')
    def test_symlink(self):
        real=self.p.with_suffix(".real");real.write_bytes(b'{}');self.p.symlink_to(real)
        with self.assertRaises(mod.Invalid): mod.read_stable(self.p)
    def test_fifo(self):
        os.mkfifo(self.p)
        with self.assertRaises(mod.Invalid): mod.read_stable(self.p)
    def test_directory(self):
        self.p.mkdir()
        with self.assertRaises(mod.Invalid): mod.read_stable(self.p)
    def test_replace_before_open(self):
        self.p.write_bytes(b'{}');real_open=os.open
        replacement=self.p.with_suffix(".replacement");replacement.write_bytes(b'{}')
        def racing(path,flags):
            os.replace(replacement,path);return real_open(path,flags)
        with patch.object(mod.os,"open",side_effect=racing):
            with self.assertRaises(mod.Invalid):mod.read_stable(self.p)
    def test_modify_during_read(self):
        self.p.write_bytes(b'{}');real_read=os.read
        def racing(fd,length):
            result=real_read(fd,length)
            if result:
                self.p.write_bytes(b'[]')
            return result
        with patch.object(mod.os,"read",side_effect=racing):
            with self.assertRaises(mod.Invalid):mod.read_stable(self.p)
    def test_replace_after_read(self):
        self.p.write_bytes(b'{}');real_read=os.read
        replacement=self.p.with_suffix(".replacement");replacement.write_bytes(b'{}')
        def racing(fd,length):
            result=real_read(fd,length)
            if not result: os.replace(replacement,self.p)
            return result
        with patch.object(mod.os,"read",side_effect=racing):
            with self.assertRaises(mod.Invalid):mod.read_stable(self.p)
    def test_byte_count_mismatch(self):
        self.p.write_bytes(b'{}')
        with patch.object(mod.os,"read",return_value=b""):
            with self.assertRaises(mod.Invalid):mod.read_stable(self.p)
    def test_open_flags(self):
        self.p.write_bytes(b'{}');real_open=os.open
        with patch.object(mod.os,"open",wraps=real_open) as opened:
            mod.read_stable(self.p)
            self.assertEqual(opened.call_args.args[1],os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)

if __name__=="__main__": unittest.main()
