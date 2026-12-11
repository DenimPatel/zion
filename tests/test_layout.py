"""Layout tests: district depth and the street-generating treemap.

Also carries the viewer-resize pin for IMP-067 (#16): the acceptance
prescribes a Python test in this module reading ``viewer/js/main.js`` --
``setPixelRatio`` at least twice, the second inside ``resize()`` reading
``window.devicePixelRatio``, plus a ``matchMedia`` resolution change
listener. The lane is layout/treemap, not viewer mirror, so the justification
is the acceptance's own placement; ``docs``/``third_layer`` would also work,
but moving the pin there would contradict the prescribed location for no
gain.
"""

from __future__ import annotations

import os
import re
import types
import unittest

from support import ROOT, TempRepoCase, make_repo

from analyzer.gitmeta import read_git_index
from analyzer.layout import (
    CITY_HALL_PLAZA_MARGIN,
    CITY_HALL_PLAZA_RADIUS,
    ROOT_DISTRICT,
    Rect,
    _city_hall_scale,
    _frame_around,
    build_layout,
    choose_depth,
    district_counts,
    district_key,
)
from analyzer.metrics import analyze
from analyzer.walk import FileWalker


def _overlaps(a, b) -> bool:
    """Do two axis-aligned rectangles share ground?"""
    return not (
        a.x + a.w <= b.x
        or b.x + b.w <= a.x
        or a.y + a.h <= b.y
        or b.y + b.h <= a.y
    )



class DistrictKeyTests(unittest.TestCase):
    def test_directory_is_truncated_not_the_whole_path(self):
        # At depth 2 a file inside alpha/ belongs to `alpha`, not to a district
        # named after itself and not to the root district.
        self.assertEqual(district_key("alpha/main.py", 2), "alpha")
        self.assertEqual(district_key("alpha/main.py", 1), "alpha")
        self.assertEqual(district_key("beta/data/counts.csv", 2), "beta/data")
        self.assertEqual(district_key("beta/data/counts.csv", 1), "beta")
        self.assertEqual(district_key("README.md", 2), ROOT_DISTRICT)
        self.assertEqual(district_key("delta gamma/thing.js", 1), "delta gamma")


class DepthChoiceTests(unittest.TestCase):
    def _files(self, rels):
        return [types.SimpleNamespace(rel=r) for r in rels]

    def test_picks_most_structure_inside_the_band(self):
        # depth 1 -> 11 districts, depth 2 -> 30, depth 3 -> 298 (too many).
        rels = []
        for i in range(11):
            rels.append(f"top{i}/a/b/c{ i }.py")
        for i in range(30):
            rels.append(f"top{i % 11}/mid{i}/leaf/f{i}.py")
        for i in range(300):
            rels.append(f"top{i % 11}/mid{i % 30}/leaf{i}/deep/f{i}.py")
        counts = district_counts(self._files(rels), 4)
        self.assertIn(1, counts)
        chosen = choose_depth(self._files(rels))
        self.assertLessEqual(counts[chosen], 64)
        self.assertGreaterEqual(counts[chosen], 4)

    def test_ties_prefer_the_shallowest_depth(self):
        # Three top-level folders stay three folders at every depth.  A repo like
        # this should be described at depth 1, not depth 8.
        rels = ["a/x.py", "b/y.py", "c/z.py", "README.md"]
        self.assertEqual(choose_depth(self._files(rels)), 1)

    def test_falls_back_when_nothing_is_in_the_band(self):
        rels = ["a/x.py"]
        chosen = choose_depth(self._files(rels))
        self.assertGreaterEqual(chosen, 1)


class TreemapTests(TempRepoCase):
    def test_every_building_sits_inside_its_district(self):
        repo = make_repo(self.scratch())
        walk = FileWalker(repo).walk()
        git = read_git_index(repo, {e.rel for e in walk.files})
        analysis = analyze(repo, walk.files, git)
        layout = build_layout(analysis)

        self.assertGreater(len(layout.districts), 0)
        self.assertGreater(layout.bounds.w, 0)
        self.assertGreater(layout.bounds.h, 0)

        for district in layout.districts:
            for building in district.buildings:
                self.assertGreaterEqual(building.x, district.rect.x - 1e-6)
                self.assertGreaterEqual(building.y, district.rect.y - 1e-6)
                self.assertLessEqual(
                    building.x + building.width, district.rect.x + district.rect.w + 1e-6
                )
                self.assertLessEqual(
                    building.y + building.depth, district.rect.y + district.rect.h + 1e-6
                )
                self.assertGreater(building.height, 0)
                self.assertIn(building.rel, {f.rel for f in analysis.files})

        for district in layout.districts:
            self.assertEqual(
                sum(1 for b in district.buildings), district.building_count
            )

    def test_streets_are_generated_between_districts(self):
        repo = make_repo(self.scratch())
        analysis, layout = self._layout(repo)
        if len(layout.districts) > 1:
            self.assertGreater(len(layout.streets), 0)
            for street in layout.streets:
                self.assertGreater(street.w, 0)
                self.assertGreater(street.h, 0)

    def test_no_building_stands_on_the_city_hall_plaza(self):
        """The landmark owns its ground: nothing is built inside the reserve."""
        repo = make_repo(self.scratch())
        analysis, layout = self._layout(repo)

        self.assertIsNotNone(layout.plaza)
        self.assertGreater(layout.hall_scale, 0)
        plaza = layout.plaza

        # The reserve is inside the plan, not hanging off it.
        self.assertGreaterEqual(plaza.x, layout.bounds.x)
        self.assertGreaterEqual(plaza.y, layout.bounds.y)
        self.assertLessEqual(plaza.x + plaza.w, layout.bounds.x + layout.bounds.w + 1e-6)
        self.assertLessEqual(plaza.y + plaza.h, layout.bounds.y + layout.bounds.h + 1e-6)

        hall = layout.city_hall()
        self.assertIsNotNone(hall)
        fx, fz, fw, fh = hall["footprint"]
        self.assertGreaterEqual(fx, plaza.x)
        self.assertGreaterEqual(fz, plaza.y)
        self.assertLessEqual(fx + fw, plaza.x + plaza.w + 1e-6)
        self.assertLessEqual(fz + fh, plaza.y + plaza.h + 1e-6)

        # The plaza a district may reach into is a plaza, not a plot.
        for district in layout.districts:
            self.assertFalse(
                _overlaps(district.rect, plaza),
                f"district {district.key} covers the City Hall plaza",
            )
            for building in district.buildings:
                self.assertFalse(
                    _overlaps(
                        Rect(building.x, building.y, building.width, building.depth),
                        plaza,
                    ),
                    f"{building.rel} is built on the City Hall plaza",
                )

    def test_a_small_plan_still_leaves_a_usable_frame(self):
        """A tiny city must not be all forecourt: the frame survives the reserve.

        The tallest building drives the hall's size, which is exactly how a small
        repository would end up with nothing but plaza. The scale is capped by the
        plan, so every plan size keeps ground for districts on all four sides.
        """
        for side in (60.0, 90.0, 159.0, 700.0, 3200.0):
            scale = _city_hall_scale(side, 400.0)
            half = CITY_HALL_PLAZA_RADIUS * scale + CITY_HALL_PLAZA_MARGIN
            self.assertLess(half, side / 2.0, f"plaza swallowed a {side} m plan")
            plaza = Rect(side / 2.0 - half, side / 2.0 - half, 2 * half, 2 * half)
            bands = _frame_around(Rect(0.0, 0.0, side, side), plaza)
            self.assertEqual(len(bands), 4, f"a {side} m plan lost a band")
            for band in bands:
                self.assertGreater(band.w, 1.0)
                self.assertGreater(band.h, 1.0)

    def _layout(self, repo):
        walk = FileWalker(repo).walk()
        git = read_git_index(repo, {e.rel for e in walk.files})
        analysis = analyze(repo, walk.files, git)
        return analysis, build_layout(analysis)


class ViewerPixelRatioTests(unittest.TestCase):
    """IMP-067 (#16): the renderer must re-read ``devicePixelRatio`` on resize.

    The browser-zoom / second-display failure is that ``setPixelRatio`` ran
    once at startup while ``resize()`` never re-read the ratio, so the
    drawing buffer stayed stale for the session. These pins read the shipped
    source (the acceptance's prescribed form): at least two
    ``renderer.setPixelRatio(`` call sites, the second inside ``resize()``
    and reading ``window.devicePixelRatio`` with the minimap's clamp, a
    ``getPixelRatio()`` comparison guarding the call, and a
    ``matchMedia('(resolution: …dppx)')`` change listener re-running
    ``resize()``. The behavioural half (a synthetic ratio change moving
    ``getPixelRatio()`` and ``canvas.width``) is proven with a Playwright
    probe over HTTP, not in Python -- Python has no browser to ask; see the
    issue comment for the before/after table. Comments mentioning
    ``setPixelRatio`` are not call sites: the regex requires the call.
    """

    def _main(self):
        with open(os.path.join(ROOT, "viewer", "js", "main.js"), encoding="utf-8") as fh:
            return fh.read()

    def _resize_body(self, source):
        start = source.index("function resize()")
        end = source.index("\n}\n", start)
        return source[start:end]

    def test_set_pixel_ratio_appears_at_least_twice(self):
        source = self._main()
        calls = re.findall(r"renderer\.setPixelRatio\s*\(", source)
        self.assertGreaterEqual(
            len(calls), 2,
            "expected >=2 renderer.setPixelRatio( call sites (startup + resize())",
        )

    def test_second_set_pixel_ratio_is_inside_resize_and_reads_device_pixel_ratio(self):
        source = self._main()
        body = self._resize_body(source)
        self.assertIn("renderer.setPixelRatio(", body, "no setPixelRatio inside resize()")
        self.assertIn("window.devicePixelRatio", body, "resize() does not read window.devicePixelRatio")
        # The minimap clamp, copied semantically: min(dpr || 1, 2).
        self.assertRegex(
            body,
            r"Math\.min\(\s*window\.devicePixelRatio\s*\|\|\s*1\s*,\s*2\s*\)",
            "resize() does not clamp with the minimap's Math.min(dpr || 1, 2)",
        )
        # Only when changed: compared against the renderer's current ratio.
        self.assertIn("getPixelRatio()", body, "resize() does not compare against getPixelRatio()")

    def test_startup_clamp_matches_the_minimap_precedent(self):
        source = self._main()
        with open(os.path.join(ROOT, "viewer", "js", "minimap.js"), encoding="utf-8") as fh:
            minimap = fh.read()
        self.assertRegex(
            minimap,
            r"Math\.min\(\s*window\.devicePixelRatio\s*\|\|\s*1\s*,\s*2\s*\)",
            "minimap clamp not found -- the precedent moved; re-derive before pinning",
        )
        # The renderer's startup site uses the same clamp (not min(dpr, 2)
        # without the || 1 guard the minimap carries).
        self.assertRegex(
            source,
            r"renderer\.setPixelRatio\(\s*Math\.min\(\s*window\.devicePixelRatio\s*\|\|\s*1\s*,\s*2\s*\)\s*\)",
            "startup setPixelRatio does not use the minimap clamp",
        )

    def test_matchmedia_resolution_change_listener_reruns_resize(self):
        source = self._main()
        self.assertRegex(
            source,
            r"matchMedia\(`\(resolution:",
            "no matchMedia('(resolution: …dppx)') query",
        )
        # The change handler re-runs resize() (directly, or via the named
        # onResolution handler that calls resize() -- the re-arming form an
        # exact query needs to survive a second zoom step).
        self.assertRegex(
            source,
            r"addEventListener\('change',\s*(resize|onResolution)\)",
            "no 'change' listener re-running resize()",
        )
        self.assertIn("function onResolution()", source, "no named resolution handler")
        handler = source[source.index("function onResolution()"):]
        handler = handler[:handler.index("\n}\n")]
        self.assertIn("resize()", handler, "onResolution does not re-run resize()")
        self.assertIn("watchResolution()", handler, "onResolution does not re-arm the query")


if __name__ == "__main__":
    unittest.main()
