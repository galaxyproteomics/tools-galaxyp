import unittest

from resolve_psm_type import resolve


class ResolvePsmTypeTest(unittest.TestCase):
    def test_infers_xml_formats(self):
        for extension, reader in (("mzid", "mzid"), ("pepxml", "pepxml"), ("tandem", "xtandem"), ("idxml", "idxml")):
            with self.subTest(extension=extension):
                self.assertEqual(resolve([extension, extension], "auto"), reader)

    def test_explicit_tabular_reader(self):
        self.assertEqual(resolve(["tabular", "tabular"], "sage"), "sage")
        self.assertEqual(resolve(["tabular"], "percolator"), "percolator")

    def test_rejects_ambiguous_or_mismatched_inputs(self):
        for extensions, reader in ((["tabular"], "auto"), (["mzid", "idxml"], "auto"), (["mzid", "tabular"], "mzid"), (["mzid"], "sage")):
            with self.subTest(extensions=extensions, reader=reader), self.assertRaises(ValueError):
                resolve(extensions, reader)


if __name__ == "__main__":
    unittest.main()
