import strings_en
import strings_id


def test_catalogs_have_the_same_keys():
    assert strings_id.TEXT.keys() == strings_en.TEXT.keys()
    assert (strings_id.CATEGORY_LABELS.keys()
            == strings_en.CATEGORY_LABELS.keys())
    assert strings_id.HIT_NAMES.keys() == strings_en.HIT_NAMES.keys()
    assert len(strings_id.DAY_NAMES) == len(strings_en.DAY_NAMES)


def test_version_labels_cover_both_identity_spellings():
    for catalog in (strings_id, strings_en):
        assert "M15-AI + Berita" in catalog.VERSION_LABELS
        assert "M15-AI + News" in catalog.VERSION_LABELS
        assert "Lawan Paus (H1)" in catalog.VERSION_LABELS
        assert "Whale Fade (H1)" in catalog.VERSION_LABELS
    assert (strings_id.VERSION_LABELS["M15-AI + News"]
            == "M15-AI + Berita")
    assert (strings_en.VERSION_LABELS["M15-AI + Berita"]
            == "M15-AI + News")
    assert (strings_id.EVENT_TZ, strings_id.EVENT_TZ_LABEL) == (
        "Asia/Jakarta", "WIB")
    assert (strings_en.EVENT_TZ, strings_en.EVENT_TZ_LABEL) == (
        "UTC", "UTC")
