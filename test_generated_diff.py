import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("generated_diff.py")


class GeneratedDiffTest(unittest.TestCase):
    def compare(self,left,right,*flags):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for side, items in [("a",left),("b",right)]:
                directory=root/side
                directory.mkdir()
                for filename,text in items.items():
                    p=directory/filename
                    p.parent.mkdir(parents=True,exist_ok=True)
                    p.write_bytes(text)
            return subprocess.run([sys.executable,str(SCRIPT),str(root/"a"),str(root/"b"),
                                   "--suffix",".ts",*flags],capture_output=True,text=True)

    def test_only_crlf_strict_or_opt_in(self):
        a, b = {"api/index.ts": b"one\r\ntwo\r\n"}, {"api/index.ts": b"one\ntwo\n"}
        for flags, code in [((),1),(("--ignore-eol-only",),0)]:
            result=self.compare(a,b,*flags)
            self.assertEqual(result.returncode,code)
            self.assertEqual(json.loads(result.stdout)["eol_only"],["api/index.ts"])

    def test_change_is_not_ignored(self):
        r=self.compare({"index.ts":b"one\r\n"},{"index.ts":b"two\n"},"--ignore-eol-only")
        self.assertEqual(r.returncode,1)
        self.assertEqual(json.loads(r.stdout)["changed"],["index.ts"])

    def test_lost_keys_are_not_eol_drift(self):
        r=self.compare({"a.ts":b"same\n"},{"b.ts":b"same\n"},"--ignore-eol-only")
        self.assertEqual(r.returncode,1)
        self.assertEqual(json.loads(r.stdout)["only_left"],["a.ts"])
        self.assertEqual(json.loads(r.stdout)["only_right"],["b.ts"])

    def test_bom_final_newline_and_lone_cr_are_preserved(self):
        for v in [b"same",b"same\r",b"\xef\xbb\xbfsame\n"]:
            self.assertEqual(self.compare({"a.ts":v},{"a.ts":b"same\n"},"--ignore-eol-only").returncode,1)

    def test_integer_field_only_still_fails_strict_comparison(self):
        before = b"cb 0 samples=3\n  ev type=8 uid=1 pos=0\n  ev type=2 uid=1 pos=1\n"
        after = before.replace(b"uid=1", b"uid=-20")
        flags = ("--integer-field", "uid", "--record-prefix", "  ev ", "--ignore-eol-only")
        r = self.compare({"event.ts": before}, {"event.ts": after}, *flags)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertEqual(json.loads(r.stdout)["field_only"], ["event.ts"])
        self.assertEqual(json.loads(r.stdout)["changed"], [])
        r = self.compare({"event.ts": before}, {"event.ts": after})
        self.assertNotIn("field_only", json.loads(r.stdout))
        self.assertEqual(json.loads(r.stdout)["changed"], ["event.ts"])

    def test_integer_field_rejects_other_or_ambiguous_edits(self):
        flags = ("--integer-field", "uid", "--record-prefix", "  ev ")
        for a, b in [
            (b"  ev uid=0 pos=0\n", b"  ev uid=1 pos=1\n"),
            (b"  ev uid=0\n", b"  ev uid=1\r\n"),
            (b"  ev uid=0\n", b"  ev uid=1\n  ev uid=2\n"),
            (b"  cb uid=0\n", b"  cb uid=1\n"),
            (b"  ev parent_uid=0\n", b"  ev parent_uid=1\n"),
            (b"  ev uid=0 uid=2\n", b"  ev uid=1 uid=2\n"),
            (b"  ev uid=0 uid=unknown\n", b"  ev uid=1 uid=unknown\n"),
            (b"  ev uid=0\n", b"  ev uid=unknown\n"),
            (b"  ev uid=0\n", b"  ev uid= 1\n"),
        ]:
            with self.subTest(after=b):
                r = self.compare({"event.ts": a}, {"event.ts": b}, *flags)
                report = json.loads(r.stdout)
                self.assertEqual((r.returncode, report["field_only"], report["changed"]),
                                 (1, [], ["event.ts"]))

    def test_integer_field_requires_a_record_prefix(self):
        r = self.compare({"event.ts": b"same"}, {"event.ts": b"same"}, "--integer-field", "uid")
        self.assertEqual(r.returncode, 2)

    def test_bad_input_and_wrong_suffix(self):
        for v in [b"\xff",b"foo\0"]:
            self.assertEqual(self.compare({"a.ts":v},{"a.ts":v}).returncode,2)
        self.assertEqual(self.compare({"a.bin":b"x"},{"a.bin":b"x"}).returncode,2)


if __name__ == "__main__":
    unittest.main()
