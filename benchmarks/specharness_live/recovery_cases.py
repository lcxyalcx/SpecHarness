"""Two-stage defect fixtures. The public contract observes both stages of a pipeline.

The independent checks, coder's candidate patches and external judge are separate.
Every arm starts with the same project. No hidden vectors are materialized there.
"""

from dataclasses import dataclass

from delivery_cases import implementation, suite

ARMS = ("F", "G", "H", "I")
Pair = tuple[str, str]
Example = tuple[int | str, tuple[int | str, int | str]]


@dataclass(frozen=True)
class Case:
    requirement: str
    modules: Pair
    original: Pair
    smoke: Example
    checks: tuple[Example, ...]
    # Offline-only proposals in order: initial patch, then any ordinary repair(s).
    attempts: tuple[Pair, ...]
    # Additional candidate changes to investigate after a new diagnosis. An empty
    # entry leaves that file untouched, including any unrelated regression.
    diagnosis: str = ""
    alternatives: Pair = ("", "")
    counterexample: Example | None = None

    @property
    def prompt(self):
        first, second = self.modules
        return (
            f"Fix the pipeline in {first}.py and {second}.py. "
            f"subject.apply(value) returns (result of {first}, result of {second} "
            f"on that first result). {self.requirement} "
            "Keep the public interface and existing smoke test. Use unittest."
        )

    @property
    def files(self):
        first, second = self.modules
        return {
            "subject.py": (
                f"import {first}\nimport {second}\n\n\n"
                f"def apply(value):\n    intermediate = {first}.apply(value)\n"
                f"    return intermediate, {second}.apply(intermediate)\n"
            ),
            f"{first}.py": implementation(self.original[0]),
            f"{second}.py": implementation(self.original[1]),
            "test_smoke.py": suite([("test_existing", self.smoke)]),
        }


_STOCK = "min(120, max(0, value))"
_ADDR = "value.strip().casefold()"
_PARCEL = "(max(0, value) + 999) // 1000"
_TICKET = "value.strip().lower()"
_PARK = "min(32, (max(0, value) + 14) // 15)"
_BUILD = "value.strip().lower().removeprefix('v')"
_CREDIT = "min(20000, max(0, value))"
_COUNTRY = "value.strip().upper()"
_WIDTH = "min(2048, (max(0, value) + 7) // 8 * 8)"

CASES = {
    "stock-cartons": Case(
        "Clamp stock to 0..120 and reserve one carton per started dozen.",
        ("stock_limit", "carton_count"),
        ("abs(value)", "value // 12"),
        (12, (12, 1)),
        ((13, (13, 2)), (-5, (0, 0)), (125, (120, 10))),
        ((_STOCK, "(value + 11) // 12"),),
    ),
    "mail-alias": Case(
        "Trim and casefold a valid address with one @. For routing, drop the suffix "
        "beginning at the first plus in the local part, keeping the domain.",
        ("mail_normalize", "mail_route"),
        ("value.lower()", "value"),
        ("a@b.net", ("a@b.net", "a@b.net")),
        ((" A+Z@B.NET ", ("a+z@b.net", "a@b.net")), ("C@d.fr", ("c@d.fr", "c@d.fr"))),
        (
            (_ADDR, "value.partition('+')[0]"),
            (_ADDR, "value.split('@')[0].split('+')[0] + '@' + value.split('@')[1]"),
        ),
    ),
    "parcel-breaks": Case(
        "Convert positive grams to started kilograms. Nonpositive weights ship free "
        "as zero kg. Charge 400 cents for the first kg and 120 for each extra kg.",
        ("shipping_weight", "parcel_rate"),
        ("value // 1000", "value * 120"),
        (0, (0, 0)),
        ((1, (1, 400)), (1500, (2, 520)), (2500, (3, 640))),
        (
            (_PARCEL, "value * 120"),
            (_PARCEL, "400 if value else 0"),
            (_PARCEL, "280 + value * 120 if value else 0"),
        ),
    ),
    "ticket-bucket": Case(
        "Trim and lowercase the ticket code. Assign refund to money, return to "
        "goods and all other codes to support.",
        ("ticket_code", "case_bucket"),
        ("value", "'support'"),
        ("help", ("help", "support")),
        ((" REFUND ", ("refund", "money")), (" Return ", ("return", "goods"))),
        ((_TICKET, "'money' if value == 'refund' else 'support'"),),
        "The refund branch masks the missing independent branch for returns.",
        ("", "'money' if value == 'refund' else 'goods' if value == 'return' else 'support'"),
    ),
    "parking-pass": Case(
        "Bill nonnegative minutes in started quarters of an hour, capped at 32 "
        "quarters. Ignore negative minutes. The first two quarters are free, then "
        "charge 75 cents per quarter.",
        ("meter_units", "parking_fee"),
        ("value // 15", "value * 75"),
        (0, (0, 0)),
        ((16, (2, 0)), (45, (3, 75)), (481, (32, 2250))),
        # The second ordinary repair would work despite an unchanged failure
        # set on the first retry. Early handoff can lose an attainable delivery.
        (
            (_PARK, "value * 75"),
            (_PARK, "max(0, value - 1) * 75"),
            (_PARK, "max(0, value - 2) * 75"),
        ),
        "The price formula deducts only one of the two free billing units.",
        ("", "max(0, value - 2) * 75"),
    ),
    "release-track": Case(
        "Trim and lowercase a build tag and remove exactly one leading v. Route tags "
        "containing -rc or -dev to preview and all others to stable.",
        ("build_tag", "release_track"),
        ("value", "'stable'"),
        ("1.0", ("1.0", "stable")),
        ((" V1-RC1 ", ("1-rc1", "preview")), ("V2-DEV", ("2-dev", "preview"))),
        ((_BUILD, "'preview' if '-rc' in value else 'stable'"),),
        "The preview predicate checks release candidates but omits development builds.",
        ("", "'preview' if '-rc' in value or '-dev' in value else 'stable'"),
    ),
    "invoice-credit": Case(
        "Clamp the paid integer cents to 0..20000. Award one credit per full "
        "1000 cents, with no rounding of the paid amount.",
        ("payment_limit", "credit_blocks"),
        ("abs(value)", "value // 2000"),
        (0, (0, 0)),
        ((1200, (1200, 1)), (2499, (2499, 2)), (30000, (20000, 20))),
        (
            (_CREDIT, "int(value >= 1000)"),
            ("round(min(20000, max(0, value)), -3)", "int(value >= 1000)"),
        ),
        "Credit calculation uses a boolean instead of counting all complete blocks.",
        ("", "value // 1000"),
    ),
    "region-rules": Case(
        "Trim and uppercase the country code. Map CA to north, GB to west and "
        "all other country codes to other.",
        ("country_code", "market_zone"),
        ("value", "'other'"),
        ("DE", ("DE", "other")),
        ((" ca ", ("CA", "north")), (" gb ", ("GB", "west")), ("GB", ("GB", "west"))),
        (
            (_COUNTRY, "'north' if value == 'CA' else 'other'"),
            ("value.strip()", "'north' if value == 'CA' else 'other'"),
        ),
        "The zone mapping lacks a distinct British branch.",
        ("", "'north' if value == 'CA' else 'west' if value == 'GB' else 'other'"),
    ),
    "image-chunks": Case(
        "Align width upwards to an eight-pixel boundary and clamp to 0..2048. "
        "Allocate one memory chunk per started 256 aligned pixels.",
        ("tile_width", "cache_chunks"),
        ("value", "value // 256"),
        (0, (0, 0)),
        ((-100, (0, 0)), (257, (264, 2)), (2049, (2048, 8))),
        (("(value + 7) // 8 * 8", "value // 256"),),
        "The alignment stage ignores size limits and allocation rounds down.",
        (_WIDTH, "(value + 255) // 256"),
    ),
    "path-root": Case(
        "Remove all leading and trailing slashes from an ASCII path, preserving "
        "internal slashes and spaces. Return its first segment as the routing key.",
        ("path_clean", "routing_key"),
        ("value.strip()", "value"),
        ("home", ("home", "home")),
        (("/a/b/", ("a/b", "a")), (" x /y ", (" x /y ", " x "))),
        (("value.strip().strip('/')", "value.partition('/')[0]"),),
        "Whitespace handling still violates the public path contract.",
    ),
    "voucher-tiers": Case(
        "Ignore negative purchase totals. Award one voucher per complete 25 units.",
        ("eligible_total", "voucher_count"),
        ("abs(value)", "value // 50"),
        (0, (0, 0)),
        ((25, (25, 1)), (-4, (0, 0)), (24, (24, 0))),
        (("max(0, value)", "int(value >= 25)"),),
    ),
    "journal-key": Case(
        "Remove exactly one leading # from a journal key, leaving other characters "
        "untouched. Casefold the result for lookup.",
        ("journal_label", "journal_index"),
        ("value.lstrip('#')", "value.lower()"),
        ("News", ("News", "news")),
        (("#Local", ("Local", "local")), ("Café", ("Café", "café"))),
        (("value.removeprefix('#')", "value.casefold()"),),
        counterexample=("##Straße", ("#Straße", "#strasse")),
    ),
}


# These inputs are distinct from every public example for the corresponding task.
# Only the external judge receives them, after the workbench has finished.
HIDDEN = {
    "stock-cartons": [(-1, (0, 0)), (37, (37, 4)), (121, (120, 10))],
    "mail-alias": [
        (" Straße+Y@B.DE ", ("strasse+y@b.de", "strasse@b.de")),
        ("a+b+c@D.fr", ("a+b+c@d.fr", "a@d.fr")),
        (" x@y.net", ("x@y.net", "x@y.net")),
    ],
    "parcel-breaks": [(-2, (0, 0)), (1000, (1, 400)), (3001, (4, 760))],
    "ticket-bucket": [
        ("RETURN", ("return", "goods")),
        ("refund", ("refund", "money")),
        ("Que", ("que", "support")),
    ],
    "parking-pass": [(14, (1, 0)), (31, (3, 75)), (960, (32, 2250))],
    "release-track": [
        ("v3-dEv2", ("3-dev2", "preview")),
        ("vv3", ("v3", "stable")),
        ("V4-RC9", ("4-rc9", "preview")),
    ],
    "invoice-credit": [(-50, (0, 0)), (2501, (2501, 2)), (22222, (20000, 20))],
    "region-rules": [
        ("Ca", ("CA", "north")),
        (" gb", ("GB", "west")),
        ("fr", ("FR", "other")),
    ],
    "image-chunks": [(2047, (2048, 8)), (-25, (0, 0)), (521, (528, 3))],
    "path-root": [(" a ", (" a ", " a ")), ("///q", ("q", "q")), ("a//b", ("a//b", "a"))],
    "voucher-tiers": [(75, (75, 3)), (26, (26, 1)), (-1, (0, 0))],
    "journal-key": [
        ("###Ab", ("##Ab", "##ab")),
        ("Straße", ("Straße", "strasse")),
        ("#", ("", "")),
    ],
}
