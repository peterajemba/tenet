"""Tests for the release check. They never go to the network."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import release_check as rc  # noqa: E402

A, B = "10.5281/zenodo.111", "10.5281/zenodo.222"


def files(version="0.5", cited=B, badge=None, listed=(("0.5", B), ("0.4", A)), spec=None, package=None):
    spec, badge = spec or ".".join(version.split(".")[:2]), badge or cited
    dois = ", ".join(f"version {v} with the DOI [{d}](https://doi.org/{d})" for v, d in listed)
    return {
        "pyproject.toml": f'[project]\nversion = "{package or version}"\n',
        "CITATION.cff": f'cff-version: 1.2.0\nversion: "{version}"\ndoi: "{cited}"\n',
        "README.md": f"[![DOI](https://zenodo.org/badge/DOI/{badge}.svg)](https://doi.org/{badge})\n"
                     f"early public release, version {version}.\nTenet Spec, version {spec}, by\nThe {dois}.\n",
        "tenet/__init__.py": f'__version__ = "{version}"\n',
        "notation/SPEC.md": f"# Tenet, version {spec}\n\n> Tenet Spec, version {spec}, by\n",
        "notation/reqcheck.py": f'NOTATION_VERSION = "{spec}"\n',
    }


class ReleaseCheck(unittest.TestCase):

    def test_this_repository_agrees(self):
        problems, _ = rc.check(rc.read_files())
        self.assertEqual(problems, [])

    def test_all_in_step(self):
        self.assertEqual(rc.check(files(), "v0.5", ("v0.4", "v0.5")), ([], []))

    def test_doi_of_the_version_before_is_a_note(self):
        problems, notes = rc.check(files(cited=A, listed=(("0.4", A),)), "v0.5", ("v0.4", "v0.5"))
        self.assertEqual(problems, [])
        self.assertIn("put its own DOI in", notes[0])

    def test_doi_of_an_older_version_fails(self):
        problems, _ = rc.check(files(version="0.6", cited=A))
        self.assertIn("is the DOI of version 0.4, not of 0.6", problems[0])

    def test_a_release_whose_doi_was_never_added_fails_the_next_one(self):
        problems, _ = rc.check(files(version="0.6", cited=A, listed=(("0.4", A),)), "v0.6",
                               ("v0.4", "v0.5", "v0.6"))
        self.assertEqual(problems, ["README.md: version 0.5 was released, and its DOI isn't listed"])

    def test_versions_that_differ(self):
        self.assertIn("pyproject.toml: the package version is 0.4", rc.check(files(package="0.4"))[0][0])
        self.assertTrue(any("the spec's title is 0.4, not 0.5" in p for p in rc.check(files(spec="0.4"))[0]))
        self.assertIn("the tag is v0.6", rc.check(files(), "v0.6")[0][0])

    def test_a_tools_only_release_keeps_the_spec_version(self):
        self.assertEqual(rc.check(files(version="0.5.1", listed=(("0.5.1", B), ("0.5", A))))[0], [])

    def test_badge_and_citation_that_differ(self):
        self.assertIn("the DOI badge isn't", rc.check(files(badge=A))[0][0])
        self.assertIn("doesn't have", rc.check(files(listed=(("0.4", A),)))[0][0])

    def test_readme_links_work_on_the_package_page(self):
        """PyPI shows README.md by itself, so a link to a file beside it leads nowhere there."""
        links = re.findall(r"\]\(([^)\s]+)\)", rc.read_files()["README.md"])
        self.assertEqual([x for x in links if not x.startswith("https://")], [])
        here = "https://github.com/peterajemba/tenet/blob/main/"
        paths = [x[len(here):].split("#")[0] for x in links if x.startswith(here)]
        self.assertTrue(paths)
        self.assertEqual([p for p in paths if not os.path.isfile(os.path.join(rc.ROOT, p))], [])

    def test_a_line_that_moved_is_not_a_pass(self):
        changed = files()
        changed["pyproject.toml"] = "[project]\n"
        self.assertIn("can't find the package version", rc.check(changed)[0][0])

    def test_zenodo_record_of_another_version(self):
        records = {A: {"doi": A, "metadata": {"version": "v0.4"}}, B: {"doi": B, "metadata": {"version": "v0.3"}}}
        self.assertEqual(rc.check_zenodo({"0.4": A}, records.get), [])
        self.assertIn("is version 0.3, and the README lists it as version 0.5",
                      rc.check_zenodo({"0.5": B}, records.get)[0])


if __name__ == "__main__":
    unittest.main()
