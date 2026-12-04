import pytest

from otto_config import (
    Cache,
    get_value_as_bool,
    get_value_as_int,
    get_value_as_string,
    get_value_as_string_or,
    get_value_by_type,
    get_values,
    split_list,
    with_overrides,
)


class TestCache:
    def test_relaxed_binding(self):
        cache = Cache({"feature.search-enabled": "true"})
        assert cache.get_value("feature.search-enabled") == "true"
        assert cache.get_value("feature.searchEnabled") == "true"
        assert cache.get_value("feature.search_enabled") == "true"
        assert cache.get_value("FEATURE.SEARCH_ENABLED") == "true"
        assert cache.get_value("other") is None

    def test_exact_match_wins_over_variants(self):
        cache = Cache({"a-b": "kebab", "aB": "camel"})
        assert cache.get_value("a-b") == "kebab"

    def test_get_value_or(self):
        cache = Cache({"a": "1"})
        assert cache.get_value_or("a", "x") == "1"
        assert cache.get_value_or("b", "x") == "x"

    def test_set_properties_replaces_everything(self):
        cache = Cache({"a": "1"})
        cache.set_properties({"b": "2"})
        assert cache.properties() == {"b": "2"}
        assert not cache.contains_key("a")
        assert cache.contains_key("b")

    def test_properties_is_a_copy(self):
        cache = Cache({"a": "1"})
        cache.properties()["a"] = "changed"
        assert cache.get_value("a") == "1"

    def test_is_empty(self):
        assert Cache[str]().is_empty()
        assert not Cache({"a": "1"}).is_empty()


class TestHelpers:
    def test_split_list_trims_and_drops_empty_segments(self):
        assert split_list(" a, b ,, c ,") == ["a", "b", "c"]
        assert split_list("") == []

    def test_get_values(self):
        cache = Cache({"list": "a, b"})
        assert get_values(cache, "list") == ["a", "b"]
        assert get_values(cache, "missing") == []

    def test_get_value_as_string_converts_values(self):
        cache = Cache({"flag": True, "n": 5})
        assert get_value_as_string(cache, "flag") == "true"
        assert get_value_as_string(cache, "n") == "5"
        assert get_value_as_string(cache, "missing") is None
        assert get_value_as_string_or(cache, "missing", "d") == "d"

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [("true", True), ("TRUE", True), ("True", True), ("false", False), ("1", False), ("yes", False)],
    )
    def test_get_value_as_bool_mirrors_java_parse_boolean(self, raw, expected):
        assert get_value_as_bool(Cache({"k": raw}), "k", not expected) is expected

    def test_get_value_as_bool_default_only_for_missing_keys(self):
        assert get_value_as_bool(Cache[str](), "k", True) is True
        assert get_value_as_bool(Cache({"k": "garbage"}), "k", True) is False

    @pytest.mark.parametrize(
        ("raw", "expected"), [("42", 42), ("-3", -3), ("+7", 7), ("4x", 9), (" 4", 9), ("4_0", 9)]
    )
    def test_get_value_as_int_falls_back_for_unparseable_values(self, raw, expected):
        assert get_value_as_int(Cache({"k": raw}), "k", 9) == expected

    def test_get_value_as_int_default_for_missing_key(self):
        assert get_value_as_int(Cache[str](), "k", 9) == 9


class TestGetValueByType:
    cache = Cache({"s": "text", "i": "12", "f": "1.5", "b": "true", "bad": "abc", "ws": " 1"})

    def test_converts_supported_types(self):
        assert get_value_by_type(self.cache, "s", str) == "text"
        assert get_value_by_type(self.cache, "i", int) == 12
        assert get_value_by_type(self.cache, "f", float) == 1.5
        assert get_value_by_type(self.cache, "b", bool) is True

    def test_unparseable_or_missing_is_none(self):
        assert get_value_by_type(self.cache, "bad", int) is None
        assert get_value_by_type(self.cache, "bad", float) is None
        assert get_value_by_type(self.cache, "bad", bool) is None
        assert get_value_by_type(self.cache, "ws", int) is None
        assert get_value_by_type(self.cache, "missing", str) is None

    def test_bool_accepts_go_style_literals(self):
        cache = Cache({"a": "1", "b": "F", "c": "yes"})
        assert get_value_by_type(cache, "a", bool) is True
        assert get_value_by_type(cache, "b", bool) is False
        assert get_value_by_type(cache, "c", bool) is None


class TestConfigurationOverride:
    def test_overrides_win_and_delegate_fills_in(self):
        config = with_overrides(Cache({"a": "1", "b": "2"}), {"b": "override", "c": "3"})
        assert config.get_value("a") == "1"
        assert config.get_value("b") == "override"
        assert config.get_value("c") == "3"
        assert config.get_value("d") is None
        assert config.get_value_or("d", "x") == "x"
        assert config.contains_key("c")
        assert config.properties() == {"a": "1", "b": "override", "c": "3"}

    def test_is_empty(self):
        assert with_overrides(Cache[str](), {}).is_empty()
        assert not with_overrides(Cache[str](), {"a": "1"}).is_empty()
