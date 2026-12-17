import numpy as np
import pytest

from comfyui_wam2.registry import (
    DEFAULT_STORE,
    DescriptorError,
    PluginNotFoundError,
    discover,
    load_plugin,
    load_renderer,
    parse_descriptor_text,
    plugin_choices,
)


class TestDescriptorParsing:
    def test_plain_json(self):
        d = parse_descriptor_text('{"name": "X", "version": "1.0"}')
        assert d["name"] == "X"

    def test_export_default_json_object(self):
        text = 'export default {\n  "name": "My Plugin",\n  "apiVersion": "2.0.0"\n};\n'
        d = parse_descriptor_text(text)
        assert d["name"] == "My Plugin"
        assert d["apiVersion"] == "2.0.0"

    def test_js_object_with_unquoted_keys_single_quotes_trailing_comma(self):
        text = (
            "const descriptor = {\n"
            "  name: 'Cool Plugin',\n"
            "  // a comment with } a brace\n"
            "  vendor: \"acme\",\n"
            "  isInstrument: false,\n"
            "  keywords: ['delay', 'echo'],\n"
            "  note: undefined,\n"
            "};\n"
            "export default descriptor;\n"
        )
        d = parse_descriptor_text(text)
        assert d["name"] == "Cool Plugin"
        assert d["vendor"] == "acme"
        assert d["isInstrument"] is False
        assert d["keywords"] == ["delay", "echo"]
        assert d["note"] is None

    def test_braces_inside_strings_are_skipped(self):
        text = "export default { name: 'a } b // c', description: \"x { y\" };"
        d = parse_descriptor_text(text)
        assert d["name"] == "a } b // c"
        assert d["description"] == "x { y"

    def test_name_required(self):
        with pytest.raises(DescriptorError, match="name"):
            parse_descriptor_text('{"version": "1"}')

    def test_no_object_raises(self):
        with pytest.raises(DescriptorError):
            parse_descriptor_text("export default someVar;")
        with pytest.raises(DescriptorError):
            parse_descriptor_text("")


class TestDiscovery:
    def test_sample_plugin_is_discovered(self):
        plugins = {p.name: p for p in discover(DEFAULT_STORE)}
        assert "simple-gain" in plugins
        info = plugins["simple-gain"]
        assert info.descriptor["name"] == "Simple Gain"
        assert info.entry is not None and info.entry.name == "index.js"
        assert info.render is not None
        assert info.is_instrument is False
        assert info.uri == "models/wam2/simple-gain"
        assert info.summary()["offline_render"] is True

    def test_discover_missing_root_is_empty(self, tmp_path):
        assert discover(tmp_path / "nope") == []

    def test_broken_descriptor_is_skipped(self, tmp_path, capsys):
        bad = tmp_path / "bad-plugin"
        bad.mkdir()
        (bad / "descriptor.js").write_text("export default oops;")
        good = tmp_path / "good"
        good.mkdir()
        (good / "descriptor.json").write_text('{"name": "G"}')
        plugins = discover(tmp_path)
        assert [p.name for p in plugins] == ["good"]
        assert "bad-plugin" in capsys.readouterr().err

    def test_descriptor_json_preferred_over_js(self, tmp_path):
        folder = tmp_path / "p"
        folder.mkdir()
        (folder / "descriptor.json").write_text('{"name": "FromJSON"}')
        (folder / "descriptor.js").write_text('export default { name: "FromJS" };')
        assert discover(tmp_path)[0].descriptor["name"] == "FromJSON"

    def test_plugin_choices_and_errors(self, tmp_path):
        assert plugin_choices(tmp_path) == ("(no plugins found in models/wam2)",)
        (tmp_path / "p").mkdir()
        (tmp_path / "p" / "descriptor.json").write_text('{"name": "P"}')
        assert plugin_choices(tmp_path) == ("p",)
        with pytest.raises(PluginNotFoundError, match="not found"):
            load_plugin("missing", tmp_path)
        with pytest.raises(PluginNotFoundError, match="no plugin selected"):
            load_plugin("(no plugins found in models/wam2)", tmp_path)


class TestRenderer:
    def test_load_renderer_executes_sample(self):
        info = load_plugin("simple-gain", DEFAULT_STORE)
        mod = load_renderer(info)
        x = np.ones((2, 10), dtype=np.float32)
        out = mod.render(x, 44100, {"gain_db": -6.0206})
        np.testing.assert_allclose(out, 0.5, atol=1e-3)

    def test_load_renderer_none_without_render_py(self, tmp_path):
        folder = tmp_path / "bare"
        folder.mkdir()
        (folder / "descriptor.json").write_text('{"name": "Bare"}')
        info = load_plugin("bare", tmp_path)
        assert load_renderer(info) is None

    def test_render_must_be_callable(self, tmp_path):
        folder = tmp_path / "broken"
        folder.mkdir()
        (folder / "descriptor.json").write_text('{"name": "Broken"}')
        (folder / "render.py").write_text("NOT_RENDER = 1\n")
        from comfyui_wam2.registry import RegistryError

        with pytest.raises(RegistryError, match="render"):
            load_renderer(load_plugin("broken", tmp_path))
