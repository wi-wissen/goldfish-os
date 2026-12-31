#!/usr/bin/env python3
"""Checks the workflow files for what the update channels promise
(docs/SPEC.md, Updates and versions), without running them. They lie in
.github/workflows/."""

import os
import re
import unittest

import yaml

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../..")
DIRECTORY = f"{ROOT}/.github/workflows"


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


if __name__ == "__main__":
    unittest.main()
