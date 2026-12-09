"""
Stage 8, M2-5 (Gate's ruling 4 (d)(i), ruling 5): the transport check's helper finds each nuclide's data where the
library's own cross_sections.xml says it is - an absolute path as written, a relative one against the xml's
<directory> or its own folder, as OpenMC resolves them - and not by a file-name pattern beside the xml. The extended
library (hdf5_krusty) names its first five by absolute path into /opt/nucdata/hdf5, and the old glob found nothing.

    python tests/test_transport_helper.py
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import check_openmc_transport as transport  # noqa: E402

DISTRIBUTION = "Ubuntu-24.04"
INSTALLED = "/opt/nucdata/hdf5"
ENGINES = ROOT / ".venv-engines" / "Scripts" / "python.exe"


def xml(folder, entries, directory=None):
    path = Path(folder) / "cross_sections.xml"
    lines = ["<?xml version='1.0' encoding='UTF-8'?>", "<cross_sections>"]
    if directory is not None:
        lines.append(f"  <directory>{directory}</directory>")
    lines += [f'  <library materials="{m}" path="{p}" type="neutron"/>' for m, p in entries]
    lines.append("</cross_sections>")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def wsl_has_the_library():
    return os.name == "nt" and transport.from_windows(f"{INSTALLED}/cross_sections.xml", DISTRIBUTION).exists()


class TheFileIsTheOneTheXmlNames(unittest.TestCase):

    def test_a_relative_path_is_beside_the_xml(self):
        folder = tempfile.mkdtemp(prefix="test_transport_helper_")
        library = xml(folder, [("H1", "ENDFB-8.0-NNDC_H1.h5")])
        self.assertEqual(transport.library_file(library, "H1", DISTRIBUTION), Path(folder) / "ENDFB-8.0-NNDC_H1.h5")

    def test_an_absolute_path_is_read_where_it_is_in_the_distribution(self):
        folder = tempfile.mkdtemp(prefix="test_transport_helper_")
        library = xml(folder, [("O16", f"{INSTALLED}/ENDFB-8.0-NNDC_O16.h5")])
        self.assertEqual(transport.library_file(library, "O16", DISTRIBUTION),
                         transport.from_windows(f"{INSTALLED}/ENDFB-8.0-NNDC_O16.h5", DISTRIBUTION))

    def test_a_directory_element_is_where_relative_paths_start(self):
        folder = tempfile.mkdtemp(prefix="test_transport_helper_")
        library = xml(folder, [("U235", "ENDFB-8.0-NNDC_U235.h5")], directory=INSTALLED)
        self.assertEqual(transport.library_file(library, "U235", DISTRIBUTION),
                         transport.from_windows(f"{INSTALLED}/ENDFB-8.0-NNDC_U235.h5", DISTRIBUTION))

    def test_a_nuclide_the_xml_does_not_name_is_refused_by_name(self):
        folder = tempfile.mkdtemp(prefix="test_transport_helper_")
        library = xml(folder, [("H1", "ENDFB-8.0-NNDC_H1.h5")])
        with self.assertRaises(LookupError) as caught:
            transport.library_file(library, "O16", DISTRIBUTION)
        self.assertIn("O16", str(caught.exception))

    @unittest.skipUnless(wsl_has_the_library(), f"no {INSTALLED} in WSL {DISTRIBUTION} here")
    def test_files_not_beside_the_xml_are_found_where_it_says(self):
        # A temporary xml in a folder of its own, naming the installed files by absolute path - the extended library's
        # form. The old helper looked for *H1.h5 beside it and found nothing.
        folder = tempfile.mkdtemp(prefix="test_transport_helper_")
        library = xml(folder, [(n, f"{INSTALLED}/ENDFB-8.0-NNDC_{n}.h5") for n in ("H1", "O16")])
        for nuclide in ("H1", "O16"):
            self.assertTrue(transport.library_file(library, nuclide, DISTRIBUTION).is_file(), nuclide)


SIGMA = """
import sys
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[1] + "/tests")
import check_openmc_transport as t
print(repr(t.macroscopic_total(sys.argv[2], 1.0e6, "Ubuntu-24.04")))
"""


@unittest.skipUnless(wsl_has_the_library() and ENGINES.exists(), "needs WSL's library and .venv-engines")
class TheSameSigmaFromEitherForm(unittest.TestCase):

    def test_the_xml_beside_and_the_xml_elsewhere_give_one_sigma(self):
        beside = transport.from_windows(f"{INSTALLED}/cross_sections.xml", DISTRIBUTION)
        folder = tempfile.mkdtemp(prefix="test_transport_helper_")
        elsewhere = xml(folder, [(n, f"{INSTALLED}/ENDFB-8.0-NNDC_{n}.h5") for n in ("H1", "O16")])
        values = []
        for library in (beside, elsewhere):
            done = subprocess.run([str(ENGINES), "-I", "-B", "-c", SIGMA, str(ROOT), str(library)], capture_output=True,
                                  text=True, timeout=600)
            self.assertEqual(done.returncode, 0, done.stderr[-800:])
            values.append(float(done.stdout.strip().splitlines()[-1]))
        self.assertEqual(values[0], values[1])


if __name__ == "__main__":
    print("THE TRANSPORT CHECK READS EACH NUCLIDE WHERE THE LIBRARY'S XML SAYS IT IS")
    unittest.main(verbosity=1)
