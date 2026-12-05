import os
import re
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase


def _parse_dockerfile_instructions(dockerfile_path: Path) -> list[tuple[str, str]]:
    """Return (INSTRUCTION, argument) tuples with backslash continuations joined."""
    instructions: list[tuple[str, str]] = []
    pending = ""

    for raw_line in dockerfile_path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not pending and (not stripped or stripped.startswith("#")):
            continue

        if stripped.endswith("\\"):
            pending += stripped[:-1].rstrip() + " "
            continue

        logical_line = (pending + stripped).strip()
        pending = ""
        parts = logical_line.split(None, 1)
        if parts:
            instructions.append((parts[0].upper(), parts[1] if len(parts) > 1 else ""))

    if pending.strip():
        parts = pending.strip().split(None, 1)
        instructions.append((parts[0].upper(), parts[1] if len(parts) > 1 else ""))

    return instructions


class DockerfileStaticBuildTestCase(SimpleTestCase):
    def _clean_env(self) -> dict[str, str]:
        env = os.environ.copy()
        env.pop("SECRET_KEY", None)
        env.pop("DJANGO_SECRET_KEY", None)
        env["DJANGO_DEBUG"] = "False"
        return env

    def test_settings_fail_fast_without_secret_key_when_debug_false(self):
        result = subprocess.run(
            [sys.executable, "-c", "import mainweb.settings"],
            cwd=settings.BASE_DIR,
            env=self._clean_env(),
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ValueError", result.stderr)
        self.assertIn("SECRET_KEY", result.stderr)

    def test_settings_load_with_scoped_secret_key_when_debug_false(self):
        env = self._clean_env()
        env["SECRET_KEY"] = "build-only-dummy-key"
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import mainweb.settings as s; assert s.DEBUG is False; assert s.COMPRESS_OFFLINE is True",
            ],
            cwd=settings.BASE_DIR,
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)

    def test_dockerfile_scopes_secret_key_to_static_build_run_step(self):
        dockerfile = Path(settings.BASE_DIR) / "Dockerfile"
        instructions = _parse_dockerfile_instructions(dockerfile)

        # Ensure SECRET_KEY is never persisted into the image environment via ENV or ARG.
        for keyword, body in instructions:
            if keyword in {"ENV", "ARG"}:
                self.assertNotRegex(
                    body,
                    r"(?:^|\s)(?:DJANGO_)?SECRET_KEY(?:=|\s|$)",
                    msg=f"Dockerfile must not persist SECRET_KEY via {keyword}: {body}",
                )

        run_bodies = [body for keyword, body in instructions if keyword == "RUN"]
        static_runs = [body for body in run_bodies if "collectstatic" in body or "compress" in body]
        self.assertTrue(static_runs, "Expected Dockerfile RUN instruction for collectstatic/compress")

        combined_segments = [
            segment.strip()
            for body in static_runs
            for segment in re.split(r"&&|;", body)
            if segment.strip()
        ]
        for subcommand in ("collectstatic", "compress"):
            matching = [seg for seg in combined_segments if subcommand in seg]
            self.assertTrue(matching, f"Expected Dockerfile RUN command for {subcommand}")
            for seg in matching:
                self.assertRegex(
                    seg,
                    r"(?:^|\s)(?:DJANGO_)?SECRET_KEY=\S+.*\b" + subcommand + r"\b",
                    msg=f"{subcommand} must receive an inline build-only SECRET_KEY: {seg}",
                )
