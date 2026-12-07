import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NATIVE_DIRECTORIES = (".antigravity-plugin", ".codex-plugin", ".cursor-plugin")
SPEC = importlib.util.spec_from_file_location(
    "native_plugin_validator", ROOT / "scripts" / "validate.py"
)
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


class NativePluginTests(unittest.TestCase):
    def test_catalog_discovers_the_existing_skill_suite(self):
        path = ROOT / ".agents" / "plugins" / "marketplace.json"
        self.assertTrue(path.is_file(), "Native plugin catalog is missing")
        catalog = json.loads(path.read_text(encoding="utf-8"))
        entry, = catalog["plugins"]
        self.assertEqual(entry["source"]["source"], "local")
        plugin_root = (ROOT / entry["source"]["path"]).resolve()
        self.assertEqual(plugin_root, ROOT.resolve())
        registry = json.loads(
            (ROOT / "skills" / "sdlc" / "modules" / "registry.json").read_text(
                encoding="utf-8"
            )
        )
        expected = {"sdlc", "sdlc-evaluator"} | {
            "sdlc-" + module["name"] for module in registry["modules"]
        }
        for name in NATIVE_DIRECTORIES:
            with self.subTest(host=name):
                manifest_path = plugin_root / name / "plugin.json"
                self.assertTrue(manifest_path.is_file(), name)
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                self.assertEqual(entry["name"], manifest["name"])
                skills_root = (plugin_root / manifest.get("skills", "skills")).resolve()
                self.assertEqual(skills_root, ROOT / "skills")
                discovered = {
                    path.parent.name for path in skills_root.glob("*/SKILL.md")
                }
                self.assertEqual(discovered, expected)

    def test_validator_rejects_identity_version_and_discovery_drift(self):
        plugin = json.loads(
            (ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        cases = [
            (".codex-plugin/plugin.json", "name", "different-plugin"),
            (".cursor-plugin/plugin.json", "version", "0.0.0"),
            (".codex-plugin/plugin.json", "skills", "./skills/sdlc"),
            (".cursor-plugin/plugin.json", "skills", "../skills"),
            (".antigravity-plugin/plugin.json", "skills", "./skills/"),
            (".agents/plugins/marketplace.json", "plugins", []),
        ]
        for relative, field, value in cases:
            with self.subTest(path=relative, field=field):
                with tempfile.TemporaryDirectory(prefix="sdlc-plugin-") as directory:
                    root = Path(directory)
                    for name in (*NATIVE_DIRECTORIES, ".agents"):
                        self.assertTrue((ROOT / name).is_dir(), name)
                        shutil.copytree(ROOT / name, root / name)
                    path = root / relative
                    content = json.loads(path.read_text(encoding="utf-8"))
                    content[field] = value
                    path.write_text(json.dumps(content), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        validator.validate_native_plugins(root, plugin)

    def test_validator_rejects_catalog_sources_outside_the_repository(self):
        plugin = json.loads(
            (ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        with tempfile.TemporaryDirectory(prefix="sdlc-plugin-") as directory:
            root = Path(directory)
            for name in (*NATIVE_DIRECTORIES, ".agents"):
                self.assertTrue((ROOT / name).is_dir(), name)
                shutil.copytree(ROOT / name, root / name)
            path = root / ".agents" / "plugins" / "marketplace.json"
            catalog = json.loads(path.read_text(encoding="utf-8"))
            catalog["plugins"][0]["source"] = {"source": "local", "path": "../"}
            path.write_text(json.dumps(catalog), encoding="utf-8")
            with self.assertRaises(ValueError):
                validator.validate_native_plugins(root, plugin)


if __name__ == "__main__":
    unittest.main()
