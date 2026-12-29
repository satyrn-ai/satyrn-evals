from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Literal, override
from unittest.mock import patch

from nono_py import AccessMode, CapabilitySet

from satyrn_evals.nono.cgroup import CgroupUnavailableError
from satyrn_evals.nono.profile import (
    _base_capabilities,  # pyright: ignore[reportPrivateUsage]
    build_profile,
    preflight,
)
from satyrn_evals.runtime.json import JsonValue
from satyrn_evals.runtime.verifier import verifier_environment
from satyrn_evals.sandbox.contract import HostProfile, NonoProviderConfig
from satyrn_evals.sandbox.profile import ProfileRequest
from satyrn_evals.sandbox.toolchain import SEARCH_DIRECTORIES
from tests.support import as_array, as_object, field
from tests.support import text as as_text


class NonoProfileTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.trial = self.root / "trial"
        self.workspace = self.trial / "workspace"
        self.verifier = self.trial / "verifier"
        self.scratch = self.trial / "scratch"
        self.pi_state = self.trial / "pi"
        self.model = self.root / "model.gguf"
        self.model.write_bytes(b"model")
        self.host = HostProfile(
            providers={"nono": NonoProviderConfig("0.16.0+satyrn.1")},
            inference_executable=self.root / "llama-server",
            inference_package_revision="b9190+commit",
            toolchain_paths={
                "pi": (self.root / "pi-runtime",),
                "python": (self.root / "python-runtime",),
                "llama.cpp": (self.root / "llama-runtime",),
                "shell": (self.root / "shell-runtime",),
                "node": (self.root / "node-runtime",),
            },
            source_path=self.root / "host.json",
        )

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def request(
        self,
        phase: Literal["agent", "verifier", "application", "inference"],
        hardware: bool = False,
        application_port: int | None = None,
        gpu_device: str | None = None,
    ) -> ProfileRequest:
        return ProfileRequest(
            phase=phase,
            trial_root=self.trial,
            workspace=self.workspace,
            verifier_root=self.verifier,
            scratch_root=self.scratch,
            pi_state=self.pi_state if phase == "agent" else None,
            inference_port=(9931 if phase in ("agent", "inference") else None),
            hardware=hardware,
            model_path=self.model if phase == "inference" else None,
            application_port=application_port,
            gpu_device=gpu_device,
        )

    def grants(self, profile: dict[str, JsonValue]) -> dict[str, dict[str, JsonValue]]:
        return {
            as_text(grant["path"]): grant
            for grant in (as_object(value) for value in as_array(profile["filesystem"]))
        }

    def test_application_grants_no_verifier_root_or_grader_path(self) -> None:
        profile = build_profile(
            self.request("application", application_port=9932), self.host
        )
        grants = self.grants(profile)
        self.assertEqual(grants[str(self.workspace)]["access"], "read_write")
        self.assertNotIn(str(self.verifier), grants)
        grader = self.verifier / "grader_tests"
        for grant_path in grants:
            self.assertFalse(
                grader.is_relative_to(Path(grant_path)),
                f"The application grant covers the grader: {grant_path}",
            )
        self.assertEqual(
            profile["network"],
            {"mode": "block_network", "loopback_ports": [9932]},
        )

    def test_verifier_requires_an_application_port(self) -> None:
        with self.assertRaisesRegex(ValueError, "application port"):
            build_profile(self.request("verifier"), self.host)

    def test_verifier_profile_allows_only_the_application_loopback_port(self) -> None:
        profile = build_profile(
            self.request("verifier", application_port=9932), self.host
        )
        self.assertEqual(
            profile["network"],
            {"mode": "block_network", "loopback_ports": [9932]},
        )

    def test_agent_grants_node_for_the_pi_runtime(self) -> None:
        agent = build_profile(self.request("agent"), self.host)
        self.assertEqual(
            self.grants(agent)[str(self.root / "node-runtime")]["access"], "read"
        )
        verifier = build_profile(
            self.request("verifier", application_port=9932), self.host
        )
        self.assertNotIn(str(self.root / "node-runtime"), self.grants(verifier))

    def test_agent_uses_proxy_without_inference_or_hidden_grants(self) -> None:
        profile = build_profile(self.request("agent"), self.host)
        self.assertEqual(profile["schema_version"], 1)
        self.assertEqual(profile["phase"], "agent")
        self.assertEqual(field(profile["network"], "mode"), "proxy_only")
        self.assertEqual(
            field(profile["network"], "allowed_hosts"), ["127.0.0.1", "localhost"]
        )
        environment = dict(as_object(profile["environment"]))
        # Nono replaces the environment it receives, so the profile carries the
        # search path itself or tools such as uv are not found.
        self.assertTrue(as_text(environment.pop("PATH")).split(":"))
        self.assertEqual(environment, {"NO_PROXY": "", "no_proxy": ""})
        serialized = json.dumps(profile)
        for forbidden in (
            str(self.model),
            str(self.verifier),
            "/dev/nvidia",
            "API_KEY",
            "llama-runtime",
        ):
            self.assertNotIn(forbidden, serialized)

    def test_agent_grants_the_shell_directories(self) -> None:
        """The agent shell needs /bin and the macOS shell selector."""
        with patch("satyrn_evals.nono.profile.Path.is_dir", return_value=True):
            profile = build_profile(self.request("agent"), self.host)
        grants = self.grants(profile)
        self.assertEqual(grants["/bin"]["access"], "read")
        self.assertEqual(grants["/private/var/select"]["access"], "read")
        for entry in ":".join(SEARCH_DIRECTORIES).split(":"):
            self.assertTrue(
                any(Path(entry).is_relative_to(Path(path)) for path in grants), entry
            )

    def test_agent_path_prepends_scratch_bin_to_shared_path(self) -> None:
        """The agent adds scratch/bin before the shared toolchain path."""
        host = replace(
            self.host,
            toolchain_paths={
                "python": (self.root / "alpha-tools" / "python",),
                "shell": (self.root / "alpha-tools" / "sh",),
                "pi": (self.root / "beta-tools" / "pi",),
            },
        )
        for paths in host.toolchain_paths.values():
            for path in paths:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("#!/bin/sh\nexit 0\n")
                path.chmod(0o755)

        agent = build_profile(self.request("agent"), host)
        agent_path = as_text(as_object(agent["environment"])["PATH"])
        verifier_path = verifier_environment(host, self.verifier, self.workspace, 8111)[
            "PATH"
        ]
        parents = [
            str(self.root / "alpha-tools"),
            str(self.root / "beta-tools"),
        ]

        agent_entries = agent_path.split(":")
        self.assertEqual(agent_entries[0], str(self.scratch / "bin"))
        self.assertEqual(":".join(agent_entries[1:]), verifier_path)
        self.assertEqual(
            agent_entries[1 : 1 + len(parents)],
            parents,
        )
        self.assertEqual(
            agent_entries[1 + len(parents) :],
            ["/run/current-system/sw/bin", "/usr/bin", "/bin"],
        )

    def test_verifier_has_no_agent_or_model_capability(self) -> None:
        profile = build_profile(
            self.request("verifier", application_port=9932), self.host
        )
        self.assertEqual(
            profile["network"],
            {"mode": "block_network", "loopback_ports": [9932]},
        )
        serialized = json.dumps(profile)
        self.assertNotIn(str(self.pi_state), serialized)
        self.assertNotIn(str(self.model), serialized)
        self.assertNotIn("allowed_hosts", serialized)
        grants = self.grants(profile)
        self.assertEqual(grants[str(self.verifier)]["access"], "read")
        # The grader imports the code under test from the workspace, and Nono
        # denies every path that no grant names.
        self.assertEqual(grants[str(self.workspace)]["access"], "read")
        self.assertEqual(grants[str(self.verifier / "logs")]["access"], "read_write")
        self.assertEqual(grants[str(self.scratch)]["access"], "read_write")

    def test_declared_toolchains_control_verifier_grants(self) -> None:
        self.host = replace(
            self.host,
            toolchain_paths={
                **self.host.toolchain_paths,
                "node": (self.root / "node-runtime",),
            },
        )
        request = replace(
            self.request("verifier", application_port=9932), toolchains=("node",)
        )
        grants = self.grants(build_profile(request, self.host))
        self.assertEqual(grants[str(self.root / "node-runtime")]["access"], "read")
        self.assertNotIn(str(self.root / "python-runtime"), grants)

    def test_undeclared_toolchain_is_rejected(self) -> None:
        request = replace(
            self.request("verifier", application_port=9932), toolchains=("ruby",)
        )
        with self.assertRaisesRegex(ValueError, "toolchain"):
            build_profile(request, self.host)

    def test_verifier_rejects_hardware_grants(self) -> None:
        with self.assertRaisesRegex(ValueError, "inference"):
            build_profile(self.request("verifier", hardware=True), self.host)

    def test_agent_hardware_grants_model_and_gpu(self) -> None:
        """The satyrn-agent phase owns the model, so it gets the GPU."""
        with (
            patch("satyrn_evals.nono.profile.platform.system", return_value="Linux"),
            patch("satyrn_evals.nono.profile._path_exists", return_value=True),
        ):
            request = replace(
                self.request("agent", hardware=True), model_path=self.model
            )
            profile = build_profile(request, self.host)
        grants = self.grants(profile)
        self.assertEqual(grants[str(self.model)]["access"], "read")
        self.assertIn("/dev/nvidia0", grants)

    def test_a_model_free_inference_phase_omits_the_weights_grant(self) -> None:
        """The fixture proof builds an inference profile with no model weights."""
        request = replace(self.request("inference"), model_path=None)

        with patch("satyrn_evals.nono.profile.platform.system", return_value="Linux"):
            profile = build_profile(request, self.host)
        grants = self.grants(profile)

        self.assertNotIn(str(self.model), grants)
        self.assertNotIn("model_path", json.dumps(profile))
        self.assertEqual(profile["phase"], "inference")

    def test_an_inference_profile_grants_the_selected_weights(self) -> None:
        """The inference grant names the selected model, not the host weights."""
        selected = self.root / "selected-model.gguf"
        selected.write_bytes(b"other model")
        request = replace(self.request("inference", True), model_path=selected)

        with (
            patch("satyrn_evals.nono.profile.platform.system", return_value="Linux"),
            patch("satyrn_evals.nono.profile._path_exists", return_value=True),
        ):
            profile = build_profile(request, self.host)
        grants = self.grants(profile)

        self.assertEqual(grants[str(selected)]["access"], "read")
        self.assertEqual(grants[str(selected)]["kind"], "file")
        self.assertNotIn(str(self.model), grants)

    def test_a_verifier_profile_needs_no_weights_path(self) -> None:
        """The verifier never runs inference, so it grants no weights."""
        request = replace(
            self.request("verifier", application_port=9932), model_path=None
        )

        profile = build_profile(request, self.host)

        self.assertNotIn(str(self.model), json.dumps(profile))

    def test_linux_inference_has_model_loopback_and_cuda_grants(self) -> None:
        with (
            patch("satyrn_evals.nono.profile.platform.system", return_value="Linux"),
            patch("satyrn_evals.nono.profile._path_exists", return_value=True),
        ):
            profile = build_profile(self.request("inference", True), self.host)
        self.assertEqual(profile["enforcement_mode"], "seccomp")
        self.assertEqual(
            profile["network"],
            {"mode": "block_network", "loopback_ports": [9931]},
        )
        grants = self.grants(profile)
        self.assertEqual(grants[str(self.model)]["access"], "read")
        self.assertEqual(grants[str(self.model)]["kind"], "file")
        self.assertIn(str(self.root / "llama-runtime"), grants)
        self.assertEqual(grants[str(self.scratch)]["access"], "read_write")
        self.assertEqual(
            grants[str(self.trial / "inference.stdout.log")]["access"], "write"
        )
        self.assertEqual(
            grants[str(self.trial / "inference.stderr.log")]["access"], "write"
        )
        self.assertNotIn("/proc", grants)
        self.assertEqual(grants["/proc/driver"]["access"], "read_write")
        self.assertEqual(grants["/proc/self"]["access"], "read_write")
        for path in ("/proc/devices", "/proc/sys/vm/mmap_min_addr"):
            self.assertEqual(
                grants[path], {"path": path, "kind": "file", "access": "read"}
            )
        self.assertEqual(
            grants["/sys/devices/system/cpu/online"],
            {
                "path": "/sys/devices/system/cpu/online",
                "kind": "file",
                "access": "read",
            },
        )
        self.assertEqual(grants["/run/opengl-driver"]["access"], "read")
        self.assertEqual(
            {path for path in grants if path.startswith("/dev/nvidia")},
            {
                "/dev/nvidia0",
                "/dev/nvidiactl",
                "/dev/nvidia-uvm",
                "/dev/nvidia-uvm-tools",
                "/dev/nvidia-caps",
            },
        )
        for path in (
            "/dev/nvidia0",
            "/dev/nvidiactl",
            "/dev/nvidia-uvm",
            "/dev/nvidia-uvm-tools",
        ):
            self.assertEqual(
                grants[path], {"path": path, "kind": "file", "access": "read_write"}
            )
        self.assertEqual(grants["/dev/nvidia-caps"]["access"], "read")

    def test_linux_hardware_grants_omit_an_absent_nvidia_caps_path(self) -> None:
        with (
            patch("satyrn_evals.nono.profile.platform.system", return_value="Linux"),
            patch(
                "satyrn_evals.nono.profile._path_exists",
                side_effect=lambda path: path != "/dev/nvidia-caps",
            ),
        ):
            profile = build_profile(self.request("inference", True), self.host)
        grants = self.grants(profile)
        self.assertNotIn("/dev/nvidia-caps", grants)
        self.assertIn("/dev/nvidiactl", grants)

    def test_linux_inference_grants_the_selected_gpu_device(self) -> None:
        with (
            patch("satyrn_evals.nono.profile.platform.system", return_value="Linux"),
            patch("satyrn_evals.nono.profile._path_exists", return_value=True),
        ):
            profile = build_profile(
                self.request("inference", True, gpu_device="/dev/nvidia5"),
                self.host,
            )
        grants = self.grants(profile)
        self.assertIn("/dev/nvidia5", grants)
        self.assertNotIn("/dev/nvidia0", grants)
        for path in (
            "/dev/nvidia5",
            "/dev/nvidiactl",
            "/dev/nvidia-uvm",
            "/dev/nvidia-uvm-tools",
        ):
            self.assertEqual(
                grants[path], {"path": path, "kind": "file", "access": "read_write"}
            )

    def test_macos_inference_uses_default_mode_and_metal_runtime(self) -> None:
        with patch("satyrn_evals.nono.profile.platform.system", return_value="Darwin"):
            profile = build_profile(self.request("inference", True), self.host)
        self.assertEqual(profile["enforcement_mode"], "auto")
        grants = self.grants(profile)
        for path in (
            "/System/Library/Frameworks/Metal.framework",
            "/System/Library/PrivateFrameworks/MetalTools.framework",
        ):
            self.assertEqual(grants[path]["access"], "read")
        serialized = json.dumps(profile)
        # The whole /proc directory is never granted. The data guards below
        # remain on the Darwin profile.
        self.assertNotIn('"/proc"', serialized)
        for forbidden in ("/sys/", "/run/opengl-driver", "/dev/nvidia"):
            self.assertNotIn(forbidden, serialized)

    def test_base_capabilities_grant_read_paths_and_block_the_network(self) -> None:
        """The probe capabilities mirror the read-only base profile grants."""
        recorded: list[tuple[str, AccessMode]] = []
        real_allow_path = CapabilitySet.allow_path

        def allow_path(
            capabilities: CapabilitySet, path: str, access: AccessMode
        ) -> None:
            recorded.append((path, access))
            # Linux has no /System/Library, so record the grant when the
            # directory cannot exist, and delegate every real path.
            if Path(path).exists():
                real_allow_path(capabilities, path, access)

        with (
            patch("satyrn_evals.nono.profile.Path.is_dir", return_value=True),
            patch.object(CapabilitySet, "allow_path", allow_path),
        ):
            capabilities = _base_capabilities()

        self.assertIn(("/usr", AccessMode.READ), recorded)
        self.assertIn(("/System/Library", AccessMode.READ), recorded)
        grants = {
            str(grant.original): grant.access
            for grant in capabilities.fs_capabilities()
        }
        self.assertEqual(grants["/usr"], AccessMode.READ)
        self.assertTrue(capabilities.is_network_blocked)


class NonoPreflightTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.host = HostProfile(
            providers={"nono": NonoProviderConfig("0.16.0+satyrn.1")},
            inference_executable=Path("/llama-server"),
            inference_package_revision="b9190+commit",
            toolchain_paths={
                "pi": (),
                "python": (),
                "llama.cpp": (),
                "shell": (),
            },
            source_path=Path("/host.json"),
        )

    def test_accepts_declared_installed_revision_without_cli(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.profile.metadata.version",
                return_value="0.16.0+satyrn.1",
            ),
            patch("satyrn_evals.nono.profile.platform.system", return_value="Linux"),
            patch("satyrn_evals.nono.profile.probe_command_cgroup") as probe,
            patch("nono_py.limited.run") as limited_run,
            patch("subprocess.run") as subprocess_run,
        ):
            result = preflight(self.host, Path("/run/artifacts"))
        self.assertEqual(result.version, "0.16.0+satyrn.1")
        self.assertEqual(result.package_revision, "0.16.0+satyrn.1")
        probe.assert_called_once_with()
        limited_run.assert_not_called()
        subprocess_run.assert_not_called()

    def test_rejects_unavailable_command_cgroup_delegation(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.profile.metadata.version",
                return_value="0.16.0+satyrn.1",
            ),
            patch("satyrn_evals.nono.profile.platform.system", return_value="Linux"),
            patch(
                "satyrn_evals.nono.profile.probe_command_cgroup",
                side_effect=CgroupUnavailableError(
                    "Safe command cleanup requires cgroup v2 delegation"
                ),
            ),
            self.assertRaisesRegex(RuntimeError, "cgroup v2 delegation"),
        ):
            preflight(self.host, Path("/run/artifacts"))

    def test_darwin_preflight_probes_the_supervisor_lifecycle(self) -> None:
        host = replace(self.host, source_path=Path("/trusted/host.json"))
        capabilities = CapabilitySet()
        with (
            patch(
                "satyrn_evals.nono.profile.metadata.version",
                return_value="0.16.0+satyrn.1",
            ),
            patch("satyrn_evals.nono.profile.platform.system", return_value="Darwin"),
            patch(
                "satyrn_evals.nono.profile._base_capabilities",
                return_value=capabilities,
            ) as base_capabilities,
            patch("satyrn_evals.nono.profile.probe_darwin_lifecycle") as probe,
            patch("satyrn_evals.nono.profile.probe_command_cgroup") as cgroup_probe,
        ):
            result = preflight(host, Path("/run/artifacts"))
        base_capabilities.assert_called_once_with()
        probe.assert_called_once_with(Path("/run/artifacts"), capabilities)
        self.assertNotEqual(probe.call_args.args[0], host.source_path.parent)
        cgroup_probe.assert_not_called()
        self.assertEqual(result.capabilities, ("darwin", "python-sdk"))

    def test_rejects_installed_revision_drift(self) -> None:
        with (
            patch("satyrn_evals.nono.profile.metadata.version", return_value="0.15.0"),
            patch("satyrn_evals.nono.profile.platform.system", return_value="Linux"),
            self.assertRaisesRegex(RuntimeError, "revision"),
        ):
            preflight(self.host, Path("/run/artifacts"))

    def test_rejects_unsupported_platform(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.profile.metadata.version",
                return_value="0.16.0+satyrn.1",
            ),
            patch("satyrn_evals.nono.profile.platform.system", return_value="FreeBSD"),
            self.assertRaisesRegex(RuntimeError, "platform"),
        ):
            preflight(self.host, Path("/run/artifacts"))


if __name__ == "__main__":
    unittest.main()
