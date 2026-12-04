import json

import pytest

from otto_config.domain import Properties, Toggles


class TestProperties:
    def test_scalars_are_coerced_to_text(self):
        props = Properties.from_json('{"s": "v", "port": 8080, "ratio": 1.50, "on": true, "off": false}')
        assert props.string_values() == {
            "s": "v",
            "port": "8080",
            "ratio": "1.50",
            "on": "true",
            "off": "false",
        }

    def test_null_values_are_skipped(self):
        assert Properties.from_json('{"a": null, "b": "x"}').string_values() == {"b": "x"}

    @pytest.mark.parametrize("document", ['{"a": {"b": 1}}', '{"a": [1]}', "[1]", '"x"'])
    def test_non_scalar_values_are_rejected(self, document):
        with pytest.raises(ValueError):
            Properties.from_json(document)

    def test_round_trip(self):
        props = Properties({"a": "1"})
        assert Properties.from_json(props.to_json()) == props

    def test_kind_values_and_emptiness(self):
        props = Properties({"a": "1"})
        assert props.kind == "properties"
        assert props.values() == {"a": "1"}
        assert not props.is_empty()
        assert Properties.empty().is_empty()

    def test_values_are_copies(self):
        props = Properties({"a": "1"})
        props.string_values()["a"] = "x"
        assert props.string_values() == {"a": "1"}


class TestToggles:
    def test_parses_appconfig_feature_flag_shape(self):
        toggles = Toggles.from_json('{"a": {"enabled": true}, "b": {"enabled": false}, "c": {"other": 1}}')
        assert toggles.bool_values() == {"a": True, "b": False}

    def test_non_object_toggle_is_rejected(self):
        with pytest.raises(ValueError):
            Toggles.from_json('{"a": true}')

    def test_round_trip(self):
        toggles = Toggles({"a": True, "b": False})
        assert json.loads(toggles.to_json()) == {"a": {"enabled": True}, "b": {"enabled": False}}
        assert Toggles.from_json(toggles.to_json()) == toggles

    def test_kind(self):
        assert Toggles.empty().kind == "toggles"
        assert Toggles.empty().is_empty()
