import contextlib
import http.server
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from pathlib import Path
from unittest import mock

import cli


def write_executable(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


@contextlib.contextmanager
def patched_cli_paths(home: Path):
    global_home = home / ".temple"
    patches = [
        mock.patch.object(cli, "GLOBAL_HOME", global_home),
        mock.patch.object(cli, "CONFIG_PATH", global_home / "config.json"),
        mock.patch.object(cli, "RUN_ROOT", global_home / "runs"),
        mock.patch.object(cli, "ENGINE_DIR", global_home / "bin"),
        mock.patch.object(cli, "WRAPPER_DIR", home / ".local" / "bin"),
        mock.patch.object(cli, "BASHRC_PATH", home / ".bashrc"),
        mock.patch.object(cli, "MODELS_PATH", global_home / "installed_models.txt"),
        mock.patch.object(cli, "RUNTIME_ENV_PATH", global_home / "runtime.env"),
        mock.patch.object(cli, "PROVIDER_KEYS_PATH", global_home / "provider_keys.json"),
        mock.patch.object(cli, "PROVIDER_ENV_PATH", global_home / "provider_keys.env"),
    ]
    with contextlib.ExitStack() as stack:
        for patch in patches:
            stack.enter_context(patch)
        yield


class InstallerContractTests(unittest.TestCase):
    def test_adapter_request_endpoint_uses_ollama_host(self):
        with mock.patch.dict(os.environ, {"OLLAMA_HOST": "http://example.test:8080"}, clear=False):
            self.assertEqual(cli.adapter_request_endpoint(), "http://example.test:8080/api/generate")

    def test_skip_discovery_does_not_enumerate_targets(self):
        engine_binary = Path(tempfile.gettempdir()) / "temple_engine_skip"
        engine_binary.write_text("", encoding="utf-8")
        with (
            mock.patch.object(sys, "argv", ["cli.py", "--skip-discovery"]),
            mock.patch.object(cli, "find_upstream_binary", return_value="/fake/ollama"),
            mock.patch.object(cli, "detect_c_compiler", return_value="/usr/bin/cc"),
            mock.patch.object(cli, "build_engine_binary", return_value=engine_binary),
            mock.patch.object(cli, "load_existing_config", return_value={}),
            mock.patch.object(cli, "list_adapter_targets", side_effect=AssertionError("discovery should not run")),
            mock.patch.object(cli, "ensure_global_config") as ensure_config,
            mock.patch.object(cli, "ensure_direct_launcher", return_value=Path("/fake/launcher")),
            mock.patch.object(cli, "ensure_global_wrapper", return_value=Path("/fake/wrapper")),
            mock.patch.object(cli, "ensure_provider_runtime_helper", return_value=Path("/fake/provider-helper.py")),
            mock.patch.object(cli, "ensure_provider_launcher", return_value=Path("/fake/provider-launcher")),
            mock.patch.object(cli, "ensure_provider_wrapper", return_value=Path("/fake/provider-wrapper")),
            mock.patch.object(cli, "ensure_path_block", return_value=False),
            mock.patch.object(cli, "print_banner"),
        ):
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                cli.main()

        self.assertIn("Temple passive install mode is enabled.", stdout.getvalue())
        ensure_config.assert_called_once()
        self.assertEqual(ensure_config.call_args.args[3], None)
        self.assertEqual(ensure_config.call_args.args[4], [])
        self.assertEqual(ensure_config.call_args.args[6], "auto")

    def test_list_targets_explicitly_enumerates_and_exits(self):
        engine_binary = Path(tempfile.gettempdir()) / "temple_engine_list"
        engine_binary.write_text("", encoding="utf-8")
        with (
            mock.patch.object(sys, "argv", ["cli.py", "--list-targets"]),
            mock.patch.object(cli, "find_upstream_binary", return_value="/fake/ollama"),
            mock.patch.object(cli, "detect_c_compiler", return_value="/usr/bin/cc"),
            mock.patch.object(cli, "build_engine_binary", return_value=engine_binary),
            mock.patch.object(cli, "load_existing_config", return_value={}),
            mock.patch.object(cli, "list_adapter_targets", return_value=["alpha", "beta"]) as list_targets,
            mock.patch.object(cli, "ensure_global_config") as ensure_config,
            mock.patch.object(cli, "ensure_global_wrapper") as ensure_wrapper,
        ):
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                cli.main()

        output = stdout.getvalue()
        self.assertIn("Temple target discovery is explicit in this mode.", output)
        self.assertIn("alpha", output)
        self.assertIn("beta", output)
        list_targets.assert_called_once_with("/fake/ollama")
        ensure_config.assert_not_called()
        ensure_wrapper.assert_not_called()

    def test_manual_default_sets_target_without_discovery(self):
        engine_binary = Path(tempfile.gettempdir()) / "temple_engine_manual"
        engine_binary.write_text("", encoding="utf-8")
        with (
            mock.patch.object(sys, "argv", ["cli.py", "--default-target", "manual-target"]),
            mock.patch.object(cli, "find_upstream_binary", return_value="/fake/ollama"),
            mock.patch.object(cli, "detect_c_compiler", return_value="/usr/bin/cc"),
            mock.patch.object(cli, "build_engine_binary", return_value=engine_binary),
            mock.patch.object(cli, "load_existing_config", return_value={}),
            mock.patch.object(cli, "list_adapter_targets", side_effect=AssertionError("discovery should not run")),
            mock.patch.object(cli, "ensure_global_config") as ensure_config,
            mock.patch.object(cli, "ensure_direct_launcher", return_value=Path("/fake/launcher")),
            mock.patch.object(cli, "ensure_global_wrapper", return_value=Path("/fake/wrapper")),
            mock.patch.object(cli, "ensure_provider_runtime_helper", return_value=Path("/fake/provider-helper.py")),
            mock.patch.object(cli, "ensure_provider_launcher", return_value=Path("/fake/provider-launcher")),
            mock.patch.object(cli, "ensure_provider_wrapper", return_value=Path("/fake/provider-wrapper")),
            mock.patch.object(cli, "ensure_path_block", return_value=False),
            mock.patch.object(cli, "print_banner"),
        ):
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                cli.main()

        self.assertIn("Temple manual binding mode is enabled.", stdout.getvalue())
        ensure_config.assert_called_once()
        self.assertEqual(ensure_config.call_args.args[3], "manual-target")
        self.assertEqual(ensure_config.call_args.args[4], [])
        self.assertEqual(ensure_config.call_args.args[6], "auto")

    def test_launcher_only_install_skips_shell_path_write(self):
        engine_binary = Path(tempfile.gettempdir()) / "temple_engine_launcher_only"
        engine_binary.write_text("", encoding="utf-8")
        with (
            mock.patch.object(sys, "argv", ["cli.py", "--skip-discovery", "--launcher-only"]),
            mock.patch.object(cli, "find_upstream_binary", return_value="/fake/ollama"),
            mock.patch.object(cli, "detect_c_compiler", return_value="/usr/bin/cc"),
            mock.patch.object(cli, "build_engine_binary", return_value=engine_binary),
            mock.patch.object(cli, "load_existing_config", return_value={}),
            mock.patch.object(cli, "list_adapter_targets", side_effect=AssertionError("discovery should not run")),
            mock.patch.object(cli, "ensure_global_config") as ensure_config,
            mock.patch.object(cli, "ensure_global_wrapper", return_value=Path("/fake/wrapper")),
            mock.patch.object(cli, "ensure_direct_launcher", return_value=Path("/fake/launcher")),
            mock.patch.object(cli, "ensure_provider_runtime_helper", return_value=Path("/fake/provider-helper.py")),
            mock.patch.object(cli, "ensure_provider_launcher", return_value=Path("/fake/provider-launcher")),
            mock.patch.object(cli, "ensure_provider_wrapper", return_value=Path("/fake/provider-wrapper")),
            mock.patch.object(cli, "ensure_path_block") as ensure_path_block,
            mock.patch.object(cli, "remove_path_block", return_value=False) as remove_path_block,
            mock.patch.object(cli, "print_banner"),
        ):
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                cli.main()

        ensure_config.assert_called_once()
        self.assertEqual(ensure_config.call_args.args[5], "launcher-only")
        self.assertEqual(ensure_config.call_args.args[6], "auto")
        ensure_path_block.assert_not_called()
        remove_path_block.assert_called_once()
        self.assertIn("Temple did not change your shell startup files.", stdout.getvalue())

    def test_explicit_hosted_transport_is_stored(self):
        engine_binary = Path(tempfile.gettempdir()) / "temple_engine_hosted_transport"
        engine_binary.write_text("", encoding="utf-8")
        with (
            mock.patch.object(sys, "argv", ["cli.py", "--skip-discovery", "--hosted-transport", "native"]),
            mock.patch.object(cli, "find_upstream_binary", return_value="/fake/ollama"),
            mock.patch.object(cli, "detect_c_compiler", return_value="/usr/bin/cc"),
            mock.patch.object(cli, "build_engine_binary", return_value=engine_binary),
            mock.patch.object(cli, "load_existing_config", return_value={}),
            mock.patch.object(cli, "list_adapter_targets", side_effect=AssertionError("discovery should not run")),
            mock.patch.object(cli, "ensure_global_config") as ensure_config,
            mock.patch.object(cli, "ensure_direct_launcher", return_value=Path("/fake/launcher")),
            mock.patch.object(cli, "ensure_global_wrapper", return_value=Path("/fake/wrapper")),
            mock.patch.object(cli, "ensure_provider_runtime_helper", return_value=Path("/fake/provider-helper.py")),
            mock.patch.object(cli, "ensure_provider_launcher", return_value=Path("/fake/provider-launcher")),
            mock.patch.object(cli, "ensure_provider_wrapper", return_value=Path("/fake/provider-wrapper")),
            mock.patch.object(cli, "ensure_path_block", return_value=False),
            mock.patch.object(cli, "print_banner"),
        ):
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                cli.main()

        ensure_config.assert_called_once()
        self.assertEqual(ensure_config.call_args.args[6], "native")

    def test_core_install_works_without_local_adapter(self):
        engine_binary = Path(tempfile.gettempdir()) / "temple_engine_core_only"
        engine_binary.write_text("", encoding="utf-8")
        with (
            mock.patch.object(sys, "argv", ["cli.py", "--skip-discovery"]),
            mock.patch.object(cli, "find_upstream_binary", return_value=None),
            mock.patch.object(cli, "detect_c_compiler", return_value="/usr/bin/cc"),
            mock.patch.object(cli, "build_engine_binary", return_value=engine_binary),
            mock.patch.object(cli, "load_existing_config", return_value={}),
            mock.patch.object(cli, "ensure_global_config") as ensure_config,
            mock.patch.object(cli, "ensure_direct_launcher") as ensure_direct_launcher,
            mock.patch.object(cli, "ensure_global_wrapper") as ensure_global_wrapper,
            mock.patch.object(cli, "ensure_provider_runtime_helper", return_value=Path("/fake/provider-helper.py")),
            mock.patch.object(cli, "ensure_provider_launcher", return_value=Path("/fake/provider-launcher")),
            mock.patch.object(cli, "ensure_provider_wrapper", return_value=Path("/fake/provider-wrapper")),
            mock.patch.object(cli, "ensure_path_block") as ensure_path_block,
            mock.patch.object(cli, "remove_path_block") as remove_path_block,
            mock.patch.object(cli, "print_banner"),
        ):
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                cli.main()

        ensure_config.assert_called_once()
        self.assertIsNone(ensure_config.call_args.args[0])
        ensure_direct_launcher.assert_not_called()
        ensure_global_wrapper.assert_not_called()
        ensure_path_block.assert_not_called()
        remove_path_block.assert_not_called()
        self.assertIn("Temple passive install mode is enabled.", stdout.getvalue())

    def test_passive_install_preserves_recorded_targets(self):
        engine_binary = Path(tempfile.gettempdir()) / "temple_engine_preserve_targets"
        engine_binary.write_text("", encoding="utf-8")
        with (
            mock.patch.object(sys, "argv", ["cli.py", "--skip-discovery"]),
            mock.patch.object(cli, "find_upstream_binary", return_value="/fake/ollama"),
            mock.patch.object(cli, "detect_c_compiler", return_value="/usr/bin/cc"),
            mock.patch.object(cli, "build_engine_binary", return_value=engine_binary),
            mock.patch.object(
                cli,
                "load_existing_config",
                return_value={"default_model": "alpha", "installed_models": ["alpha", "beta"]},
            ),
            mock.patch.object(cli, "ensure_global_config") as ensure_config,
            mock.patch.object(cli, "ensure_direct_launcher", return_value=Path("/fake/launcher")),
            mock.patch.object(cli, "ensure_global_wrapper", return_value=Path("/fake/wrapper")),
            mock.patch.object(cli, "ensure_provider_runtime_helper", return_value=Path("/fake/provider-helper.py")),
            mock.patch.object(cli, "ensure_provider_launcher", return_value=Path("/fake/provider-launcher")),
            mock.patch.object(cli, "ensure_provider_wrapper", return_value=Path("/fake/provider-wrapper")),
            mock.patch.object(cli, "ensure_path_block", return_value=False),
            mock.patch.object(cli, "print_banner"),
        ):
            cli.main()

        ensure_config.assert_called_once()
        self.assertEqual(ensure_config.call_args.args[4], ["alpha", "beta"])

    def test_attach_ollama_requires_local_adapter(self):
        engine_binary = Path(tempfile.gettempdir()) / "temple_engine_attach_missing"
        engine_binary.write_text("", encoding="utf-8")
        with (
            mock.patch.object(sys, "argv", ["cli.py", "--attach-ollama"]),
            mock.patch.object(cli, "detect_c_compiler", return_value="/usr/bin/cc"),
            mock.patch.object(cli, "build_engine_binary", return_value=engine_binary),
            mock.patch.object(cli, "load_existing_config", return_value={}),
            mock.patch.object(cli, "resolve_adapter_binary", return_value=None),
        ):
            with self.assertRaises(SystemExit) as raised:
                cli.main()

        self.assertIn("could not find a real `ollama` binary", str(raised.exception))

    def test_attach_adapter_requires_local_adapter(self):
        engine_binary = Path(tempfile.gettempdir()) / "temple_engine_attach_adapter_missing"
        engine_binary.write_text("", encoding="utf-8")
        with (
            mock.patch.object(sys, "argv", ["cli.py", "--attach-adapter", "custom-adapter"]),
            mock.patch.object(cli, "detect_c_compiler", return_value="/usr/bin/cc"),
            mock.patch.object(cli, "build_engine_binary", return_value=engine_binary),
            mock.patch.object(cli, "load_existing_config", return_value={}),
            mock.patch.object(cli, "resolve_adapter_binary", return_value=None),
        ):
            with self.assertRaises(SystemExit) as raised:
                cli.main()

        self.assertIn("could not find a real `custom-adapter` adapter", str(raised.exception))

    def test_attach_adapter_switches_local_runtime(self):
        engine_binary = Path(tempfile.gettempdir()) / "temple_engine_attach_switch"
        engine_binary.write_text("", encoding="utf-8")
        with (
            mock.patch.object(sys, "argv", ["cli.py", "--attach-adapter", "alt-llm"]),
            mock.patch.object(cli, "detect_c_compiler", return_value="/usr/bin/cc"),
            mock.patch.object(cli, "build_engine_binary", return_value=engine_binary),
            mock.patch.object(
                cli,
                "load_existing_config",
                return_value={"default_model": "alpha", "installed_models": ["alpha"], "upstream_binary": "/old/ollama", "runtime_name": "ollama"},
            ),
            mock.patch.object(cli, "resolve_adapter_binary", return_value="/usr/local/bin/alt-llm"),
            mock.patch.object(cli, "ensure_global_config") as ensure_config,
            mock.patch.object(cli, "cleanup_previous_local_adapter") as cleanup_previous,
            mock.patch.object(cli, "ensure_direct_launcher", return_value=Path("/fake/launcher")),
            mock.patch.object(cli, "ensure_global_wrapper", return_value=Path("/fake/wrapper")),
            mock.patch.object(cli, "ensure_provider_runtime_helper", return_value=Path("/fake/provider-helper.py")),
            mock.patch.object(cli, "ensure_provider_launcher", return_value=Path("/fake/provider-launcher")),
            mock.patch.object(cli, "ensure_provider_wrapper", return_value=Path("/fake/provider-wrapper")),
            mock.patch.object(cli, "ensure_path_block", return_value=False),
            mock.patch.object(cli, "print_banner"),
        ):
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                cli.main()

        ensure_config.assert_called_once()
        self.assertEqual(ensure_config.call_args.args[0], "/usr/local/bin/alt-llm")
        cleanup_previous.assert_called_once()
        self.assertIn("local adapter `alt-llm`", stdout.getvalue())

    def test_set_provider_key_uses_env_and_writes_user_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)
            with (
                patched_cli_paths(home),
                mock.patch.object(sys, "argv", ["cli.py", "--set-provider-key", "openai"]),
                mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-openai-test-123456"}, clear=False),
            ):
                stdout = io.StringIO()
                with contextlib.redirect_stdout(stdout):
                    cli.main()

            provider_store = json.loads((home / ".temple" / "provider_keys.json").read_text(encoding="utf-8"))
            self.assertEqual(provider_store["openai"], "sk-openai-test-123456")
            self.assertIn("OpenAI key stored", stdout.getvalue())

    def test_provider_status_reports_masked_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)
            provider_path = home / ".temple" / "provider_keys.json"
            provider_path.parent.mkdir(parents=True, exist_ok=True)
            provider_path.write_text(
                json.dumps({"anthropic": "sk-ant-api03-abcdefghijklmnopqrstuvwxyz1234"}) + "\n",
                encoding="utf-8",
            )
            with patched_cli_paths(home), mock.patch.object(sys, "argv", ["cli.py", "--provider-status"]):
                stdout = io.StringIO()
                with contextlib.redirect_stdout(stdout):
                    cli.main()

            output = stdout.getvalue()
            self.assertIn("Anthropic: configured", output)
            self.assertIn("sk-ant", output)
            self.assertIn("...1234", output)
            self.assertIn("OpenAI: not configured", output)

    def test_status_reports_install_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)
            with patched_cli_paths(home):
                upstream = write_executable(
                    Path(tmp) / "bin" / "ollama",
                    "#!/usr/bin/env sh\nexit 0\n",
                )
                engine = write_executable(
                    home / ".temple" / "bin" / "temple_engine",
                    "#!/usr/bin/env sh\nexit 0\n",
                )
                cli.ensure_global_config(str(upstream), engine, "/usr/bin/cc", "alpha", ["alpha"], "persistent", "auto")
                launcher = cli.ensure_direct_launcher(str(upstream))
                cli.ensure_global_wrapper(str(upstream), launcher)
                cli.save_provider_keys({"openai": "sk-openai-test-123456"})

                with mock.patch.object(sys, "argv", ["cli.py", "--status"]):
                    stdout = io.StringIO()
                    with contextlib.redirect_stdout(stdout):
                        cli.main()

            output = stdout.getvalue()
            self.assertIn("Temple status", output)
            self.assertIn("Installed:        yes", output)
            self.assertIn("Default target:   alpha", output)
            self.assertIn("Hosted APIs:      OpenAI", output)

    def test_doctor_reports_healthy_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)
            with patched_cli_paths(home):
                upstream = write_executable(
                    Path(tmp) / "bin" / "ollama",
                    "#!/usr/bin/env sh\nexit 0\n",
                )
                engine = write_executable(
                    home / ".temple" / "bin" / "temple_engine",
                    "#!/usr/bin/env sh\nexit 0\n",
                )
                cli.ensure_global_config(str(upstream), engine, "/usr/bin/cc", "alpha", ["alpha"], "persistent", "auto")
                launcher = cli.ensure_direct_launcher(str(upstream))
                cli.ensure_global_wrapper(str(upstream), launcher)
                home.joinpath(".bashrc").write_text(
                    f"{cli.PATH_BLOCK_BEGIN}\nkeep\n{cli.PATH_BLOCK_END}\n",
                    encoding="utf-8",
                )

                with (
                    mock.patch.object(sys, "argv", ["cli.py", "--doctor"]),
                    mock.patch.object(cli, "detect_c_compiler", return_value="/usr/bin/cc"),
                    mock.patch.object(cli, "find_upstream_binary", return_value=str(upstream)),
                ):
                    stdout = io.StringIO()
                    with contextlib.redirect_stdout(stdout), self.assertRaises(SystemExit) as raised:
                        cli.main()

            self.assertEqual(raised.exception.code, 0)
            output = stdout.getvalue()
            self.assertIn("Temple doctor", output)
            self.assertIn("Core install:      ok", output)
            self.assertIn("Local adapter:     ollama", output)
            self.assertIn("Temple doctor found no hard failures.", output)

    def test_uninstall_removes_user_state_and_path_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)
            with patched_cli_paths(home):
                upstream = write_executable(
                    Path(tmp) / "bin" / "ollama",
                    "#!/usr/bin/env sh\nexit 0\n",
                )
                engine = write_executable(
                    home / ".temple" / "bin" / "temple_engine",
                    "#!/usr/bin/env sh\nexit 0\n",
                )
                cli.ensure_global_config(str(upstream), engine, "/usr/bin/cc", "alpha", ["alpha"], "persistent", "auto")
                launcher = cli.ensure_direct_launcher(str(upstream))
                wrapper = cli.ensure_global_wrapper(str(upstream), launcher)
                home.joinpath(".bashrc").write_text(
                    "before\n"
                    f"{cli.PATH_BLOCK_BEGIN}\n"
                    "block\n"
                    f"{cli.PATH_BLOCK_END}\n"
                    "after\n",
                    encoding="utf-8",
                )

                with mock.patch.object(sys, "argv", ["cli.py", "--uninstall", "--yes"]):
                    stdout = io.StringIO()
                    with contextlib.redirect_stdout(stdout):
                        cli.main()

            self.assertFalse((home / ".temple").exists())
            self.assertFalse(wrapper.exists())
            bashrc_text = home.joinpath(".bashrc").read_text(encoding="utf-8")
            self.assertNotIn(cli.PATH_BLOCK_BEGIN, bashrc_text)
            self.assertIn("before", bashrc_text)
            self.assertIn("after", bashrc_text)
            output = stdout.getvalue()
            self.assertIn("Temple PATH block removed from", output)
            self.assertNotIn("  - " + str(home / ".bashrc"), output)

    def test_bare_temple_shows_management_view_when_already_installed(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)
            with patched_cli_paths(home):
                upstream = write_executable(
                    Path(tmp) / "bin" / "ollama",
                    "#!/usr/bin/env sh\nexit 0\n",
                )
                engine = write_executable(
                    home / ".temple" / "bin" / "temple_engine",
                    "#!/usr/bin/env sh\nexit 0\n",
                )
                cli.ensure_global_config(str(upstream), engine, "/usr/bin/cc", "alpha", ["alpha"], "persistent", "auto")
                launcher = cli.ensure_direct_launcher(str(upstream))
                cli.ensure_global_wrapper(str(upstream), launcher)

                with (
                    mock.patch.object(sys, "argv", ["cli.py"]),
                    mock.patch.object(cli, "find_upstream_binary", side_effect=AssertionError("should not reinstall")),
                ):
                    stdout = io.StringIO()
                    with contextlib.redirect_stdout(stdout):
                        cli.main()

            output = stdout.getvalue()
            self.assertIn("Temple is already installed.", output)
            self.assertIn("temple --status", output)
            self.assertIn("temple --discover-targets", output)


class WrapperContractTests(unittest.TestCase):
    def test_wrapper_passes_non_run_commands_upstream(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)
            logs = Path(tmp) / "logs"
            logs.mkdir(parents=True, exist_ok=True)

            upstream = write_executable(
                Path(tmp) / "bin" / "ollama",
                textwrap.dedent(
                    """\
                    #!/usr/bin/env python3
                    import os
                    import sys
                    from pathlib import Path

                    Path(os.environ["UPSTREAM_LOG"]).write_text(" ".join(sys.argv[1:]), encoding="utf-8")
                    print("UPSTREAM_OK")
                    """
                ),
            )
            fake_engine = write_executable(
                Path(tmp) / "bin" / "temple_engine",
                "#!/usr/bin/env sh\necho ENGINE_SHOULD_NOT_RUN >&2\nexit 99\n",
            )
            with patched_cli_paths(home):
                cli.ensure_global_config(
                    str(upstream),
                    fake_engine,
                    "/usr/bin/cc",
                    None,
                    [],
                    "persistent",
                    "auto",
                )
                launcher = cli.ensure_direct_launcher(str(upstream))
                wrapper = cli.ensure_global_wrapper(str(upstream), launcher)

            env = os.environ.copy()
            env["HOME"] = str(home)
            env["UPSTREAM_LOG"] = str(logs / "upstream.log")
            completed = subprocess.run(
                [str(wrapper), "list"],
                env=env,
                text=True,
                capture_output=True,
                check=True,
            )

            self.assertIn("UPSTREAM_OK", completed.stdout)
            self.assertEqual((logs / "upstream.log").read_text(encoding="utf-8").strip(), "list")
            self.assertTrue(launcher.exists())

    def test_wrapper_run_uses_c_engine_and_debug_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)
            logs = Path(tmp) / "logs"
            logs.mkdir(parents=True, exist_ok=True)

            upstream = write_executable(
                Path(tmp) / "bin" / "ollama",
                textwrap.dedent(
                    """\
                    #!/usr/bin/env python3
                    print("UPSTREAM_SHOULD_NOT_HANDLE_RUN", end="")
                    """
                ),
            )

            payload_log = logs / "payload.json"

            class Handler(http.server.BaseHTTPRequestHandler):
                def do_POST(self):  # noqa: N802
                    body = self.rfile.read(int(self.headers["Content-Length"]))
                    payload_log.write_bytes(body)
                    response = json.dumps({"response": "WRAPPED_OK"}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(response)))
                    self.end_headers()
                    self.wfile.write(response)

                def log_message(self, format, *args):  # noqa: A003
                    return

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            try:
                with patched_cli_paths(home):
                    engine_binary = cli.build_engine_binary("/usr/bin/cc")
                    cli.ensure_global_config(
                        str(upstream),
                        engine_binary,
                        "/usr/bin/cc",
                        "alpha",
                        ["alpha"],
                        "persistent",
                        "auto",
                    )
                    launcher = cli.ensure_direct_launcher(str(upstream))
                    wrapper = cli.ensure_global_wrapper(str(upstream), launcher)

                env = os.environ.copy()
                env["HOME"] = str(home)
                env["OLLAMA_HOST"] = f"http://127.0.0.1:{server.server_address[1]}"
                env["TEMPLE_DEBUG"] = "1"
                env["TEMPLE_TRACE_LEVEL"] = "full"

                completed = subprocess.run(
                    [str(wrapper), "run", "alpha", "contract hello"],
                    env=env,
                    text=True,
                    capture_output=True,
                    check=True,
                )
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

            self.assertEqual(completed.stdout, "WRAPPED_OK")
            self.assertIn("Temple trace:", completed.stderr)
            self.assertTrue(launcher.exists())

            payload = json.loads(payload_log.read_text(encoding="utf-8"))
            self.assertEqual(payload["model"], "alpha")
            self.assertEqual(payload["prompt"], "contract hello")
            self.assertEqual(payload["options"]["temperature"], 0)

            traces = sorted((home / ".temple" / "traces").glob("*.json"))
            self.assertTrue(traces)
            trace = json.loads(traces[-1].read_text(encoding="utf-8"))
            self.assertEqual(trace["routing_marker"], "temple-c-runtime")
            self.assertEqual(trace["mode"], "runtime")
            self.assertEqual(trace["trace_level"], "full")
            self.assertTrue(Path(trace["monolith_path"]).exists())

    def test_wrapper_run_with_stdin_keeps_explicit_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)
            logs = Path(tmp) / "logs"
            logs.mkdir(parents=True, exist_ok=True)

            upstream = write_executable(
                Path(tmp) / "bin" / "ollama",
                textwrap.dedent(
                    """\
                    #!/usr/bin/env python3
                    print("UPSTREAM_SHOULD_NOT_HANDLE_RUN", end="")
                    """
                ),
            )

            payload_log = logs / "payload.json"

            class Handler(http.server.BaseHTTPRequestHandler):
                def do_POST(self):  # noqa: N802
                    body = self.rfile.read(int(self.headers["Content-Length"]))
                    payload_log.write_bytes(body)
                    response = json.dumps({"response": "STDIN_OK"}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(response)))
                    self.end_headers()
                    self.wfile.write(response)

                def log_message(self, format, *args):  # noqa: A003
                    return

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            try:
                with patched_cli_paths(home):
                    engine_binary = cli.build_engine_binary("/usr/bin/cc")
                    cli.ensure_global_config(
                        str(upstream),
                        engine_binary,
                        "/usr/bin/cc",
                        "default-target",
                        [],
                        "persistent",
                        "auto",
                    )
                    launcher = cli.ensure_direct_launcher(str(upstream))
                    wrapper = cli.ensure_global_wrapper(str(upstream), launcher)

                env = os.environ.copy()
                env["HOME"] = str(home)
                env["OLLAMA_HOST"] = f"http://127.0.0.1:{server.server_address[1]}"

                completed = subprocess.run(
                    [str(wrapper), "run", "alpha"],
                    env=env,
                    input="stdin prompt wins",
                    text=True,
                    capture_output=True,
                    check=True,
                )
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

            self.assertEqual(completed.stdout, "STDIN_OK")

            payload = json.loads(payload_log.read_text(encoding="utf-8"))
            self.assertEqual(payload["model"], "alpha")
            self.assertEqual(payload["prompt"], "stdin prompt wins")

    def test_wrapper_requires_explicit_or_default_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)

            upstream = write_executable(
                Path(tmp) / "bin" / "ollama",
                "#!/usr/bin/env sh\necho SHOULD_NOT_RUN\n",
            )
            fake_engine = write_executable(
                Path(tmp) / "bin" / "temple_engine",
                "#!/usr/bin/env sh\necho SHOULD_NOT_RUN\n",
            )
            with patched_cli_paths(home):
                cli.ensure_global_config(
                    str(upstream),
                    fake_engine,
                    "/usr/bin/cc",
                    None,
                    [],
                    "persistent",
                    "auto",
                )
                launcher = cli.ensure_direct_launcher(str(upstream))
                wrapper = cli.ensure_global_wrapper(str(upstream), launcher)

            env = os.environ.copy()
            env["HOME"] = str(home)
            completed = subprocess.run(
                [str(wrapper), "run"],
                env=env,
                input="hello without target",
                text=True,
                capture_output=True,
            )

            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("Temple has no active model", completed.stderr)

    def test_hosted_provider_launcher_uses_installed_runtime_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)
            logs = Path(tmp) / "logs"
            logs.mkdir(parents=True, exist_ok=True)

            payload_log = logs / "payload.json"

            class Handler(http.server.BaseHTTPRequestHandler):
                def do_POST(self):  # noqa: N802
                    body = self.rfile.read(int(self.headers["Content-Length"]))
                    payload_log.write_bytes(body)
                    response = json.dumps(
                        {
                            "choices": [
                                {
                                    "message": {
                                        "content": "HOSTED_OK",
                                    }
                                }
                            ]
                        }
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(response)))
                    self.end_headers()
                    self.wfile.write(response)

                def log_message(self, format, *args):  # noqa: A003
                    return

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            try:
                with patched_cli_paths(home):
                    upstream = write_executable(
                        Path(tmp) / "bin" / "ollama",
                        "#!/usr/bin/env sh\nexit 0\n",
                    )
                    engine_binary = cli.build_engine_binary("/usr/bin/cc")
                    cli.ensure_global_config(
                        str(upstream),
                        engine_binary,
                        "/usr/bin/cc",
                        "alpha",
                        ["alpha"],
                        "persistent",
                        "auto",
                    )
                    cli.save_provider_keys({"openai": "sk-openai-test-123456"})
                    helper_path = cli.ensure_provider_runtime_helper()
                    launcher = cli.ensure_provider_launcher("openai", helper_path)
                    wrapper = cli.ensure_provider_wrapper("openai", launcher)

                env = os.environ.copy()
                env["HOME"] = str(home)
                env["TEMPLE_OPENAI_BASE_URL"] = f"http://127.0.0.1:{server.server_address[1]}/v1/chat/completions"

                completed = subprocess.run(
                    [str(wrapper), "run", "gpt-4.1-mini", "contract hello"],
                    env=env,
                    text=True,
                    capture_output=True,
                    check=True,
                )
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

            self.assertEqual(completed.stdout, "HOSTED_OK")
            payload = json.loads(payload_log.read_text(encoding="utf-8"))
            self.assertEqual(payload["model"], "gpt-4.1-mini")
            self.assertEqual(payload["messages"][0]["content"], "contract hello")

    def test_hosted_provider_launcher_native_mode_fails_clearly(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir(parents=True, exist_ok=True)

            with patched_cli_paths(home):
                upstream = write_executable(
                    Path(tmp) / "bin" / "ollama",
                    "#!/usr/bin/env sh\nexit 0\n",
                )
                engine_binary = cli.build_engine_binary("/usr/bin/cc")
                cli.ensure_global_config(
                    str(upstream),
                    engine_binary,
                    "/usr/bin/cc",
                    "alpha",
                    ["alpha"],
                    "persistent",
                    "native",
                )
                cli.save_provider_keys({"openai": "sk-openai-test-123456"})
                helper_path = cli.ensure_provider_runtime_helper()
                launcher = cli.ensure_provider_launcher("openai", helper_path)
                wrapper = cli.ensure_provider_wrapper("openai", launcher)

            env = os.environ.copy()
            env["HOME"] = str(home)
            completed = subprocess.run(
                [str(wrapper), "run", "gpt-4.1-mini", "contract hello"],
                env=env,
                text=True,
                capture_output=True,
            )

            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("native hosted transport is not available yet", completed.stderr)


if __name__ == "__main__":
    unittest.main()
