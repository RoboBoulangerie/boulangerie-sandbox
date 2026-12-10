import json

from boulangerie import carryover
from boulangerie.catalog import read_croissant, read_provenance
from boulangerie.cli import main

PUBLISHED = {
    "@type": "sc:Dataset", "name": "Tiny KB", "license": "https://creativecommons.org/licenses/by/4.0/",
    "creator": {"@type": "Organization", "name": "Tiny Lab"}, "datePublished": "2026-01-01",
    "keywords": ["genes"], "conditionsOfAccess": "Be nice.",
    "distribution": [{"@id": "old-file"}], "recordSet": [{"@id": "old-table"}],
}
NEW = {"@type": "sc:Dataset", "name": "Tiny KB", "license": "Not Found", "keywords": ["genes", "diseases"],
       "distribution": [{"@id": "new-file"}], "recordSet": []}


def test_top_field():
    assert carryover.top_field("creator[0].name") == "creator"
    assert carryover.top_field("creator.name") == "creator"
    assert carryover.top_field("datePublished") == "datePublished"
    assert carryover.top_field('"@context".cr') == "@context"


def test_missing_spec_fields_are_carried_over_and_files_come_from_the_new_build():
    merged, confirmed, carried = carryover.carry_over(NEW, PUBLISHED, {})
    assert confirmed == []
    assert carried == ["license", "creator", "datePublished"]  # "Not Found" counts as missing
    assert merged["creator"] == PUBLISHED["creator"]
    assert merged["keywords"] == ["genes", "diseases"]  # the new build's value wins
    assert merged["distribution"] == [{"@id": "new-file"}]
    assert merged["recordSet"] == []
    assert "conditionsOfAccess" not in merged  # outside the spec's lists: dropping it is fine
    assert "creator" not in NEW  # the input isn't modified


def test_maintainer_confirmed_values_win_over_the_new_build():
    provenance = {"keywords[0]": {"path": "keywords[0]", "value": "genes", "source": "maintainer"}}
    merged, confirmed, _ = carryover.carry_over(NEW, PUBLISHED, provenance)
    assert confirmed == ["keywords"]
    assert merged["keywords"] == ["genes"]


def test_carried_fields_are_marked_in_provenance():
    provenance = {"creator.name": {"path": "creator.name", "value": "Tiny Lab", "source": "pipeline"}}
    marked = carryover.mark_carried(provenance, ["creator", "datePublished"], PUBLISHED)
    assert marked["creator.name"]["carried_over"] is True
    assert marked["creator.name"]["source"] == "pipeline"
    assert marked["datePublished"] == {"path": "datePublished", "value": "2026-01-01", "url": "",
                                       "confidence": None, "source": "earlier build", "carried_over": True}
    assert "carried_over" not in provenance["creator.name"]


def _import(tmp_path, kbs_dir, monkeypatch, *extra):
    monkeypatch.setattr("boulangerie.cli.KBS_DIR", kbs_dir)
    source = tmp_path / "build"
    source.mkdir()
    (source / "Tiny KB.json").write_text(json.dumps(NEW))
    config = tmp_path / "knowledge_bases.toml"
    config.write_text('[[knowledge_bases]]\nname = "Tiny KB"\nurl = "https://example.org/"\n')
    main(["import-croissants", str(source), "--kb-config", str(config), *extra])


def test_cli_import_carries_over(tmp_path, kbs_dir, tiny_kb, monkeypatch):
    tiny_kb.croissant_path.write_text(json.dumps(PUBLISHED))
    _import(tmp_path, kbs_dir, monkeypatch)
    croissant = read_croissant(tiny_kb)
    assert croissant["datePublished"] == "2026-01-01"
    assert croissant["distribution"] == [{"@id": "new-file"}]
    assert read_provenance(tiny_kb)["datePublished"]["carried_over"] is True


def test_cli_import_can_replace_outright(tmp_path, kbs_dir, tiny_kb, monkeypatch):
    tiny_kb.croissant_path.write_text(json.dumps(PUBLISHED))
    _import(tmp_path, kbs_dir, monkeypatch, "--no-carry-over")
    assert read_croissant(tiny_kb) == NEW


def test_release_dates_are_not_carried_over_to_a_different_version():
    published = PUBLISHED | {"version": "1.0", "dateModified": "2026-02-01"}
    _, _, carried = carryover.carry_over(NEW | {"version": "2.0"}, published, {})
    assert "datePublished" not in carried and "dateModified" not in carried
    assert "creator" in carried
    _, _, carried = carryover.carry_over(NEW | {"version": "1.0"}, published, {})
    assert "datePublished" in carried and "dateModified" in carried
