from solution import binary_search


def test_binary_search_finds_existing_value() -> None:
    assert binary_search([1, 4, 7, 10], 7) == 2


def test_binary_search_reports_missing_value() -> None:
    assert binary_search([1, 4, 7, 10], 8) == -1
