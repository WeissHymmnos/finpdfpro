import json
from pathlib import Path
from unittest.mock import patch

import pytest

from finreportparser.batch.cache import (
    PageCacheStore,
    canonical_mode_flags,
    compute_pdf_content_hash,
    page_cache_key,
)
from finreportparser.types import BlockType, PageBlock, PageClass, PageResult


@pytest.fixture
def fake_pdf(tmp_path: Path) -> Path:
    p = tmp_path / "fake.pdf"
    p.write_bytes(b"%PDF-1.4 test content")
    return p


@pytest.fixture
def store(tmp_path: Path) -> PageCacheStore:
    return PageCacheStore(tmp_path / ".cache")


class TestComputePdfContentHash:
    def test_deterministic(self, fake_pdf: Path):
        h1 = compute_pdf_content_hash(fake_pdf)
        h2 = compute_pdf_content_hash(fake_pdf)
        assert h1 == h2

    def test_different_content_different_hash(self, tmp_path: Path):
        a = tmp_path / "a.pdf"
        b = tmp_path / "b.pdf"
        a.write_bytes(b"content A")
        b.write_bytes(b"content B")
        assert compute_pdf_content_hash(a) != compute_pdf_content_hash(b)

    def test_missing_file(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            compute_pdf_content_hash(tmp_path / "nonexistent.pdf")


class TestCanonicalModeFlags:
    def test_same_inputs_same_output(self):
        f1 = canonical_mode_flags("balanced", "paddle", "none", 768)
        f2 = canonical_mode_flags("balanced", "paddle", "none", 768)
        assert f1 == f2

    def test_mode_change(self):
        f1 = canonical_mode_flags("balanced", "paddle", "none", 768)
        f2 = canonical_mode_flags("fast", "paddle", "none", 768)
        assert f1 != f2

    def test_image_max_edge_change(self):
        f1 = canonical_mode_flags("balanced", "paddle", "none", 768)
        f2 = canonical_mode_flags("balanced", "paddle", "none", 512)
        assert f1 != f2

    def test_extra_kwargs_sorted(self):
        f1 = canonical_mode_flags("fast", "paddle", "none", 512, z="1", a="2")
        f2 = canonical_mode_flags("fast", "paddle", "none", 512, a="2", z="1")
        assert f1 == f2

    def test_delimiters_cannot_collide_with_separate_options(self):
        f1 = canonical_mode_flags("fast", "paddle", "none", 512, a="x|b=y")
        f2 = canonical_mode_flags("fast", "paddle", "none", 512, a="x", b="y")
        assert f1 != f2

    def test_option_types_are_distinct(self):
        f1 = canonical_mode_flags("fast", "paddle", "none", 512, allow_ocr=False)
        f2 = canonical_mode_flags("fast", "paddle", "none", 512, allow_ocr="False")
        assert f1 != f2


class TestPageCacheKey:
    def test_same_inputs_same_key(self, fake_pdf: Path):
        h = compute_pdf_content_hash(fake_pdf)
        f = canonical_mode_flags("balanced", "paddle", "none", 768)
        k1 = page_cache_key(h, 1, f)
        k2 = page_cache_key(h, 1, f)
        assert k1 == k2

    def test_different_page_different_key(self, fake_pdf: Path):
        h = compute_pdf_content_hash(fake_pdf)
        f = canonical_mode_flags("balanced", "paddle", "none", 768)
        assert page_cache_key(h, 1, f) != page_cache_key(h, 2, f)

    def test_different_mode_different_key(self, fake_pdf: Path):
        h = compute_pdf_content_hash(fake_pdf)
        f1 = canonical_mode_flags("balanced", "paddle", "none", 768)
        f2 = canonical_mode_flags("fast", "paddle", "none", 512)
        assert page_cache_key(h, 1, f1) != page_cache_key(h, 1, f2)


class TestPageCacheStore:
    def test_write_and_read_roundtrip(self, store: PageCacheStore):
        pr = PageResult(
            page_num=3,
            needs_ocr=True,
            width=612.0,
            height=792.0,
            classification=PageClass.TEXT_RICH,
            blocks=[PageBlock(type=BlockType.TEXT, text="hello")],
        )
        key = "abc123"
        store.write_page(pr, key=key)
        assert store.is_cached(key)
        result = store.read_page(key)
        assert result is not None
        assert result.page_num == 3
        assert result.needs_ocr is True
        assert result.width == 612.0
        assert result.classification == PageClass.TEXT_RICH
        assert len(result.blocks) == 1
        assert result.blocks[0].text == "hello"

    def test_is_cached_miss(self, store: PageCacheStore):
        assert not store.is_cached("nonexistent_key")

    def test_read_page_missing(self, store: PageCacheStore):
        assert store.read_page("nonexistent_key") is None

    def test_read_page_by_page_num(self, store: PageCacheStore):
        pr = PageResult(page_num=5, needs_ocr=False)
        key = "key_for_page_5"
        store.write_page(pr, key=key)
        assert store.is_cached(5)
        result = store.read_page(5)
        assert result is not None
        assert result.page_num == 5

    def test_list_cached_pages(self, store: PageCacheStore):
        for pn in [3, 1, 2]:
            store.write_page(PageResult(page_num=pn), key=f"k{pn}")
        assert store.list_cached_pages() == [1, 2, 3]

    def test_load_all_page_results(self, store: PageCacheStore):
        store.write_page(PageResult(page_num=2), key="k2")
        store.write_page(PageResult(page_num=1), key="k1")
        store.write_page(PageResult(page_num=3), key="k3")
        results = store.load_all_page_results()
        assert len(results) == 3
        assert [r.page_num for r in results] == [1, 2, 3]

    def test_write_creates_file_on_disk(self, store: PageCacheStore):
        pr = PageResult(page_num=1)
        key = "disk_test"
        path = store.write_page(pr, key=key)
        assert path.is_file()
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["page_num"] == 1

    def test_clear(self, store: PageCacheStore):
        store.write_page(PageResult(page_num=1), key="k1")
        store.write_page(PageResult(page_num=2), key="k2")
        store.clear()
        assert store.list_cached_pages() == []

    def test_corrupt_file_skipped(self, store: PageCacheStore):
        key = "good"
        store.write_page(PageResult(page_num=1), key=key)
        bad_path = store.cache_dir / "bad.json"
        bad_path.write_text("not json", encoding="utf-8")
        results = store.load_all_page_results()
        assert len(results) == 1
        assert results[0].page_num == 1

    @pytest.mark.parametrize("content", [b"not json", b"[]", b"null", b'{"page_num":1,"blocks":null}', b"\xff"])
    def test_invalid_entries_are_cache_misses(self, store: PageCacheStore, content: bytes):
        (store.cache_dir / "bad.json").write_bytes(content)
        assert not store.is_cached("bad")
        assert not store.is_cached(1)
        assert store.read_page("bad") is None
        assert store.read_page(1) is None
        assert store.list_cached_pages() == []
        assert store.load_all_page_results() == []

    def test_load_only_requested_keys(self, store: PageCacheStore):
        store.write_page(PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TEXT, text="old")]), "old")
        store.write_page(PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TEXT, text="new")]), "new")
        store.write_page(PageResult(page_num=2), "other-page")
        results = store.load_all_page_results(keys=["missing", "new"])
        assert len(results) == 1
        assert results[0].blocks[0].text == "new"
        assert store.load_all_page_results(keys=[]) == []

    def test_failed_write_preserves_previous_entry(self, store: PageCacheStore):
        store.write_page(PageResult(page_num=1), "same-key")
        with patch("finreportparser.batch.cache.os.fsync", side_effect=OSError("disk failure")):
            with pytest.raises(OSError, match="disk failure"):
                store.write_page(PageResult(page_num=2), "same-key")
        result = store.read_page("same-key")
        assert result is not None
        assert result.page_num == 1
        assert [p.name for p in store.cache_dir.iterdir()] == ["same-key.json"]

    @pytest.mark.parametrize("key", ["", "../escape", "/tmp/escape", "..\\escape"])
    def test_keys_cannot_escape_cache_directory(self, store: PageCacheStore, key: str):
        with pytest.raises(ValueError, match="Cache key"):
            store.write_page(PageResult(page_num=1), key)
