import json
from pathlib import Path
import tempfile
import unittest
from kino_lab_android import PACKAGE, fingerprint, assetlinks, validated_manifest, write_metadata

class AndroidAssociation(unittest.TestCase):
    def test_exact_fingerprint_and_package(self):
        cert = "ab" * 32
        self.assertEqual(fingerprint(cert), ":".join(["AB"]*32))
        self.assertEqual(assetlinks(cert)[0]["target"]["package_name"], PACKAGE)
        for bad in ("aa", "a"*63, "a"*65, "00:00", "z"*64):
            with self.assertRaises(ValueError):
                fingerprint(bad)

    def test_distinct_manifest_and_no_overwrite(self):
        source = Path(__file__).with_name("twa-manifest.json")
        data = validated_manifest(source)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = write_metadata(source,root,"ab"*32)
            self.assertEqual(json.loads(dest.read_text()),assetlinks("ab"*32))
            with self.assertRaises(FileExistsError):
                write_metadata(source,root,"cd"*32)
            self.assertEqual(json.loads(dest.read_text()),assetlinks("ab"*32))
            data["packageId"] = "org.duckdns.owltrader.kinochat"
            bad = root/"wrong.json"
            bad.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                validated_manifest(bad)

if __name__ == "__main__":
    unittest.main()
