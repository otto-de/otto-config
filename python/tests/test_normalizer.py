from otto_config import generate_variants


def test_all_lowercase_without_separators_has_no_variants():
    assert generate_variants("database.url") == []


def test_kebab_case_input():
    variants = generate_variants("feature.search-enabled")
    assert "feature.searchEnabled" in variants
    assert "feature.search_enabled" in variants
    assert "FEATURE.SEARCH_ENABLED" in variants


def test_camel_case_input():
    variants = generate_variants("feature.searchEnabled")
    assert "feature.search-enabled" in variants


def test_dotted_segments_are_converted_independently():
    variants = generate_variants("my-app.data_source.maxPoolSize")
    assert "myApp.dataSource.maxPoolSize" in variants
    assert "my-app.data-source.max-pool-size" in variants
    assert "MY_APP.DATA_SOURCE.MAXPOOLSIZE" in variants


def test_screaming_snake_case_becomes_kebab_case():
    assert "my-var.other-var" in generate_variants("MY_VAR.OTHER_VAR")
