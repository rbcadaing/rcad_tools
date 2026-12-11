from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from rcad_tools.domain.errors import DomainValidationError
from rcad_tools.domain.items.entities import Item
from rcad_tools.domain.items.value_objects import ItemName, Money

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class TestItemName:
    def test_trims_whitespace(self) -> None:
        assert ItemName("  Widget  ").value == "Widget"

    @pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
    def test_rejects_blank(self, blank: str) -> None:
        with pytest.raises(DomainValidationError) as exc_info:
            ItemName(blank)
        assert exc_info.value.field == "name"

    def test_length_limit_applies_after_trimming(self) -> None:
        assert ItemName(" " + "a" * 100 + " ").value == "a" * 100
        with pytest.raises(DomainValidationError):
            ItemName("a" * 101)

    def test_normalized_is_casefolded(self) -> None:
        assert ItemName("Widget").normalized == ItemName("wIDGET").normalized
        assert ItemName("Straße").normalized == ItemName("STRASSE").normalized

    def test_str_is_value(self) -> None:
        assert str(ItemName(" Widget ")) == "Widget"


class TestMoney:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [("9.99", "9.99"), ("9.9", "9.90"), ("10", "10.00"), ("0", "0.00")],
    )
    def test_quantizes_to_two_places(self, raw: str, expected: str) -> None:
        assert str(Money(Decimal(raw)).amount) == expected

    def test_rejects_negative(self) -> None:
        with pytest.raises(DomainValidationError) as exc_info:
            Money(Decimal("-0.01"))
        assert exc_info.value.field == "price"

    def test_rejects_more_than_two_decimals(self) -> None:
        with pytest.raises(DomainValidationError):
            Money(Decimal("9.999"))

    @pytest.mark.parametrize("raw", ["NaN", "Infinity"])
    def test_rejects_non_finite(self, raw: str) -> None:
        with pytest.raises(DomainValidationError):
            Money(Decimal(raw))

    def test_rejects_non_numbers(self) -> None:
        with pytest.raises(DomainValidationError):
            Money("abc")  # type: ignore[arg-type]

    def test_cents_round_trip(self) -> None:
        money = Money(Decimal("12.50"))
        assert money.cents == 1250
        assert Money.from_cents(1250) == money


class TestItem:
    def _item(self) -> Item:
        return Item.create(
            name=ItemName("Widget"), price=Money(Decimal("9.99")), description=None, now=NOW
        )

    def test_create_sets_identity_and_timestamps(self) -> None:
        item = self._item()
        other = self._item()

        assert item.id != other.id
        assert item.id.version == 7
        assert item.created_at == item.updated_at == NOW

    def test_create_rejects_long_description(self) -> None:
        with pytest.raises(DomainValidationError) as exc_info:
            Item.create(
                name=ItemName("x"), price=Money(Decimal(1)), description="d" * 1001, now=NOW
            )
        assert exc_info.value.field == "description"

    def test_mutations_refresh_updated_at(self) -> None:
        item = self._item()
        later = NOW + timedelta(minutes=1)

        item.rename(ItemName("Gadget"), now=later)
        item.reprice(Money(Decimal("1.00")), now=later)
        item.describe("Shiny", now=later)

        assert (item.name.value, item.price.amount, item.description) == (
            "Gadget",
            Decimal("1.00"),
            "Shiny",
        )
        assert item.updated_at == later
        assert item.created_at == NOW

    def test_describe_none_clears_description(self) -> None:
        item = self._item()
        item.describe("x", now=NOW)
        item.describe(None, now=NOW)
        assert item.description is None
