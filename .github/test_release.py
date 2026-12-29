import json
import unittest
from unittest.mock import patch

import release


class ReleaseTests(unittest.TestCase):
    def test_only_merged_pr_in_range_and_its_closing_issue(self):
        commits = [{"sha": "head", "author": {"login": "dev"}}]
        compare = [{"status": "ahead", "total_commits": 1, "commits": commits}]
        pr = {"merged_at": "today", "merge_commit_sha": "head", "number": 7, "user": {"login": "contributor"}}
        pulls = [[pr, dict(pr, merged_at=None, number=8), dict(pr, merge_commit_sha="old", number=9)]]
        issue = release.URL + "/issues/1"
        refs = {"closingIssuesReferences": {"nodes": [{"url": issue}]}}
        response = [{"data": {"repository": {"pullRequest": refs}}}]
        with patch.object(release, "pages", side_effect=[compare, pulls]), patch.object(
            release, "gh", return_value=json.dumps(response)
        ) as gh:
            result = release.collect("old", "head")
        self.assertEqual(result, (1, ["contributor", "dev"], [7], [issue]))
        gh.assert_called_once()

    def test_changelog_and_links(self):
        with patch.object(release.Path, "read_text", return_value="# Changes\n## 1.0.0\nNew\n## 0.9.0\nOld"):
            body = release.notes("1.0.0", "base", "head", 1, {}, (1, ["contributor"], [7], ["https://github.com/a/b/issues/3"]))
            self.assertIn("New", body)
            self.assertNotIn("Old", body)
            self.assertIn("/pull/7", body)
            self.assertIn("/issues/3", body)
            with self.assertRaises(ValueError):
                release.changelog("2.0.0")

    def test_mismatched_draft_never_publishes(self):
        calls = []

        def gh(*args):
            calls.append(args[:2])
            if args[:2] == ("release", "view"):
                return json.dumps({"isDraft": True, "targetCommitish": "a" * 40,
                                   "assets": [{"name": "wheel", "digest": "sha256:unexpected"}]})

        with (
            patch("sys.argv", ["release", "--publish", "--head", "a" * 40, "--run", "1"]),
            patch.object(release, "api", side_effect=[
                {"tag_name": "v0", "target_commitish": "b" * 40}, {"sha": "b" * 40}, [],
            ]),
            patch.object(release, "verify_files", return_value={"wheel": "expected"}),
            patch.object(release, "collect"),
            patch.object(release, "notes"),
            patch.object(release.Path, "write_text"),
            patch.object(release, "gh", side_effect=gh),
            self.assertRaisesRegex(ValueError, "Draft differs"),
        ):
            release.main()
        self.assertNotIn(("release", "edit"), calls)


if __name__ == "__main__":
    unittest.main()
