"""Validation tests: the server-side validators, no database needed."""
import pytest

from app.validation import validate_checkout, validate_product, validate_registration

VALID_USER = {"name": "Ada Lovelace", "email": "ada@example.com", "password": "Secret123"}


def test_valid_registration_has_no_errors():
    assert validate_registration(VALID_USER) == {}


@pytest.mark.parametrize("field, value", [
    ("name", ""),
    ("name", "A"),
    ("email", "not-an-email"),
    ("email", ""),
    ("password", "short1"),          # under the minimum length
    ("password", "lettersonly"),     # no digit
    ("password", "1234567890"),      # no letter
])
def test_invalid_registration_reports_the_field(field, value):
    errors = validate_registration({**VALID_USER, field: value})
    assert field in errors


def test_valid_product_has_no_errors():
    assert validate_product({"name": "Lamp", "category_id": 1, "price": "19.99", "stock": 3}) == {}


@pytest.mark.parametrize("field, value", [
    ("price", 0),
    ("price", -5),
    ("price", "abc"),
    ("stock", -1),
    ("stock", 2.5),
    ("category_id", "1"),   # must be an integer, not a string
    ("category_id", True),  # booleans are not integers here
    ("is_active", "yes"),
])
def test_invalid_product_reports_the_field(field, value):
    data = {"name": "Lamp", "category_id": 1, "price": 10, "stock": 1, field: value}
    assert field in validate_product(data)


def test_partial_product_update_checks_only_supplied_fields():
    assert validate_product({"stock": 7}, partial=True) == {}
    assert "price" in validate_product({"price": 0}, partial=True)


def test_full_product_requires_every_mandatory_field():
    assert set(validate_product({})) == {"name", "category_id", "price", "stock"}


@pytest.mark.parametrize("address, ok", [
    ("12 Main Street, Tashkent", True),
    ("", False),
    ("too short", False),
    ("x" * 256, False),
])
def test_checkout_address(address, ok):
    assert (validate_checkout({"shipping_address": address}) == {}) is ok
