#!/usr/bin/env python3
"""Checks the workflow files for what the update channels promise
(docs/SPEC.md, Updates and versions), without running them. They lie in
.github/workflows/."""

import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest

import yaml

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../..")
DIRECTORY = f"{ROOT}/.github/workflows"


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), f"{HERE}/{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def workflows():
    found = {}
    for name in sorted(os.listdir(DIRECTORY)):
        with open(f"{DIRECTORY}/{name}", encoding="utf-8") as f:
            # YAML reads the key "on" as true.
            found[name] = {("on" if key is True else key): value for key, value in yaml.safe_load(f).items()}
    return found


def steps(workflow):
    for job_name, job in workflow["jobs"].items():
        for step in job.get("steps", ()):
            yield job_name, job, step


class ChannelsTest(unittest.TestCase):
    def setUp(self):
        self.workflows = workflows()

    def test_the_weekly_build(self):
        schedule, = self.workflows["build-image.yml"]["on"]["schedule"]
        minute, hour, day, month, weekday = schedule["cron"].split()
        self.assertTrue(minute.isdigit() and hour.isdigit() and weekday.isdigit(), "once a week")
        self.assertEqual((day, month), ("*", "*"))
        for name, workflow in self.workflows.items():
            if name != "build-image.yml":
                self.assertNotIn("schedule", workflow["on"], name)

    def test_only_a_stable_release_by_hand_moves_stable(self):
        """No scheduled or pushed run gives an image the tags of "Stabil"."""
        movers = []
        for name, workflow in self.workflows.items():
            for _job_name, job, step in steps(workflow):
                run = step.get("run", "")
                for call in re.findall(r"^\s*[^#\n]*promote-image\.sh (.*)$", run, re.MULTILINE):
                    if re.search(r"\b(stable|latest)\b", call):
                        movers.append(name)
                        self.assertIn("RELEASE_KIND == 'stable'", step["if"])
                self.assertNotRegex(run, r"(podman|docker) push .*:(stable|latest)")
        self.assertEqual(movers, ["build-stick.yml"])

    def test_an_image_is_tested_and_signed_before_it_becomes_testing(self):
        jobs = self.workflows["build-image.yml"]["jobs"]
        self.assertIn("test", jobs["release"]["needs"])
        run = next(step["run"] for step in jobs["release"]["steps"] if "promote-image.sh" in step.get("run", ""))
        self.assertLess(run.index("sign-image.sh"), run.index("promote-image.sh"))

    def test_the_build_has_no_registry_login(self):
        job = self.workflows["build-image.yml"]["jobs"]["build_push"]
        names = [step.get("name", "") for step in job["steps"]]
        login = next(i for i, step in enumerate(job["steps"]) if "login-action" in step.get("uses", ""))
        self.assertGreater(login, names.index("Build image"))
        self.assertTrue(names[login + 1].startswith("Push to GHCR"))
        for step in job["steps"][:login]:
            if re.search(r"(skopeo|podman|docker) login", step.get("run", "")):
                self.assertIn('--authfile "$auth"', step["run"])
                self.assertIn("trap 'rm -f \"$auth\"' EXIT", step["run"])

    def test_the_signing_key_stays_in_its_environment(self):
        for name, workflow in self.workflows.items():
            self.assertNotIn("IMAGE_SIGNING", str(workflow.get("env", "")), name)
            for job_name, job in workflow["jobs"].items():
                self.assertNotIn("IMAGE_SIGNING", str(job.get("env", "")), f"{name} {job_name}")
                if "IMAGE_SIGNING" in str(job):
                    self.assertEqual(job.get("environment"), "signing", f"{name} {job_name}")


class PartsTest(unittest.TestCase):
    """The long VM test in parts side by side."""

    def setUp(self):
        self.sections = module("sections")
        self.jobs = workflows()["test-vm.yml"]["jobs"]

    def test_every_group_of_checks_runs_in_one_part(self):
        parts = re.findall(r'"([a-z]+)"', self.jobs["test_vm"]["strategy"]["matrix"]["part"].split("||")[1])
        self.assertGreater(len(parts), 1)
        self.assertEqual(sorted(parts), sorted(re.findall(r'"([a-z]+)"', self.jobs["test_vm"]["if"])))
        listed = [group for part in parts for group in subprocess.run(
            [f"{HERE}/run-part.sh", "--groups", part], check=True, capture_output=True, text=True).stdout.strip().split(",")]
        self.assertEqual(sorted(listed), sorted(group for group in self.sections.groups() if group))
        self.assertNotEqual(subprocess.run([f"{HERE}/run-part.sh", "--groups", "other"], capture_output=True).returncode, 0)

    def test_no_group_needs_another_one(self):
        self.assertEqual(self.sections.shared(), [])
        # What the check would find.
        lines = {"": ["base=1", "log() {"], "one": ["value=2", "helper() {"],
                 "two": ['log "helper value"', "if helper $base; then", 'echo "$value"']}
        self.assertEqual(self.sections.shared(lines), [("two", "value", ["one"]), ("two", "helper()", ["one"])])

    def test_a_failure_ends_only_its_part(self):
        for name in ("test-vm.yml", "test-server.yml"):
            for job_name, job in workflows()[name]["jobs"].items():
                if "strategy" in job:
                    self.assertIs(job["strategy"]["fail-fast"], False, f"{name} {job_name}")

    def test_every_job_takes_an_image_that_was_not_published(self):
        for job_name, job in self.jobs.items():
            text = str(job["steps"])
            self.assertIn("inputs.archive", text, job_name)
            self.assertIn("choose-image.sh", text, job_name)

    def test_choose_image(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {"PATH": os.environ["PATH"], "GITHUB_ENV": f"{directory}/env"}
            for image, expected in (("Ghcr.io/A/b:1", "IMAGE=ghcr.io/a/b:1"), ("", ":latest")):
                subprocess.run([f"{HERE}/choose-image.sh", image], env=env, check=True, capture_output=True)
                with open(f"{directory}/env", encoding="utf-8") as f:
                    self.assertTrue(f.read().strip().endswith(expected))


class BranchTest(unittest.TestCase):
    def test_a_branch_publishes_nothing(self):
        """The full test of a development branch."""
        jobs = workflows()["build-image.yml"]["jobs"]
        for step in jobs["build_push"]["steps"]:
            if "login-action" in step.get("uses", "") or "podman push" in step.get("run", ""):
                self.assertEqual(step["if"], "github.ref == 'refs/heads/main'")
        for name in ("signing", "release"):
            self.assertIn("github.ref == 'refs/heads/main'", jobs[name]["if"])
        self.assertIn("needs.build_push.outputs.archive", jobs["test"]["if"])


class FastTestsTest(unittest.TestCase):
    """Which fast tests a push needs."""

    def setUp(self):
        self.which = module("which-tests")

    def test_examples(self):
        for files, tests in (
                (["README.md", "docs/SPEC.md", "site/index.html", "server/tests/test_cache.py"], []),
                (["server/goldfish_cache.py", "server/cache/nginx.conf"], ["cache"]),
                (["netdrives/goldfish-netdrives", "README.md"], ["accounts", "netdrives"]),
                (["classroom/goldfish_classroom_wol.py"], ["teacher", "classroom", "show"]),
                ([".github/sign-image.sh"], ["release"]),
                (["server/goldfish-server"], ["accounts", "teacher", "look", "cache", "secrets"]),
                (["system/usr/lib/goldfish/goldfish_common.py"], self.which.ALL),  # everything uses it
                (["README.md", "something/new"], self.which.ALL)):
            self.assertEqual(self.which.tests_for(files), tests, files)

    def test_names_and_scripts(self):
        for name, script in self.which.TESTS.items():
            self.assertTrue(os.access(f"{HERE}/{script}", os.X_OK) if script else name == "release", name)
        for pattern, tests in self.which.RULES:
            self.assertLessEqual(set(tests), set(self.which.TESTS), pattern)

    def test_every_rule_fits_a_file(self):
        """A renamed file must not fall out of its rule unnoticed."""
        files = subprocess.run(["git", "-C", ROOT, "ls-files", "-co", "--exclude-standard"], check=True,
                               capture_output=True, text=True).stdout.split("\n")
        for pattern, _tests in self.which.RULES:
            self.assertTrue(any(re.fullmatch(pattern, path) for path in files), pattern)


if __name__ == "__main__":
    unittest.main()
