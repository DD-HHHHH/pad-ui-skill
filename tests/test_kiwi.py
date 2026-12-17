import importlib.util,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location("kiwi",Path(__file__).resolve().parents[1]/"tools"/"decode_kiwi.py")
k=importlib.util.module_from_spec(spec);spec.loader.exec_module(k)
class KiwiTests(unittest.TestCase):
    def test_uint64_ninth_byte_is_full(self):
        r=k.Reader(bytes([255]*9+[1]))
        self.assertEqual(r.u64(),2**64-1)
        self.assertEqual(r.u(),1)
    def test_uint64_small(self):
        r=k.Reader(bytes([128,1,5]));self.assertEqual(r.u64(),128);self.assertEqual(r.u(),5)
    def test_raw_deflate(self):
        import zlib
        self.assertEqual(k.inflate_payload(zlib.compress(b"test",wbits=-15)),b"test")

    def test_zstd_fallback(self):
        from unittest.mock import patch
        import subprocess
        with patch.object(k.subprocess,"run",side_effect=[FileNotFoundError(),subprocess.CompletedProcess([],0,b"decoded")]) as calls:
            self.assertEqual(k.inflate_payload(bytes.fromhex("28b52ffd")),b"decoded")
            self.assertEqual(calls.call_args.args[0][0],"node")
        with patch.object(k.subprocess,"run",side_effect=[FileNotFoundError(),subprocess.CompletedProcess([],42)]):
            with self.assertRaises(RuntimeError):
                k.inflate_payload(bytes.fromhex("28b52ffd"))

    def test_signed(self):
        self.assertEqual(k.Reader(bytes([1])).s64(),-1)
    def test_unknown_enum_is_preserved(self):
        r=k.Reader(bytes([49]))
        fs,_,_=k.decoder(r,[("Enum",0,[("ZERO",0,0,0)])])
        self.assertEqual(fs[0](),{"$unknownEnum":49})
if __name__=="__main__":unittest.main()
