from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "finreportparser"

# Names that would make the parser pass a particular broker fixture by identity
# rather than by a general layout/statistical rule.
FORBIDDEN = (
    "HAITONG",
    "海通证券",
    "华泰研究",
    "华泰证券",
    "HUATAI",
    "中信证券",
    "中金公司",
    "国泰君安",
    "招商证券",
    "渤海证券",
    "广发证券",
    "东方证券",
    "东吴证券",
    "华安证券",
    "华宝证券",
    "pacific-basin",
    "ieee access",
    "science direct",
    "elsevier",
    "学海纵横",
    "学海拾珠",
    "Mash-o-matic",
    "DCmind",
    "Virginia Cooperative Extension",
)


def test_parser_has_no_fixture_specific_brand_rules() -> None:
    offenders: list[str] = []
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for token in FORBIDDEN:
            if token.lower() in text.lower():
                offenders.append(f"{path.relative_to(SRC)}: {token}")
    assert not offenders, "fixture-specific tokens in parser:\n" + "\n".join(offenders)
