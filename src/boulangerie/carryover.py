"""Keep dataset-level values a new pipeline build leaves out.

The croissants first published here came from the review dashboard, whose working copy of each KB is the union of
several pipeline runs: it never overwrites a KB, and reconciling a newer run only adds the fields the current copy
lacks. A fresh pipeline database holds one run, so a straight import drops every value that run didn't produce
(``creator`` and ``datePublished`` for 15 of 16 KBs in the 2026-12-08 build).

When a new croissant replaces a published one, we:

- take the files and tables (``distribution``, ``recordSet``) from the new build, always
- keep a value a maintainer confirmed through the correction form, even when the new build has its own
- fill a Croissant 1.1 dataset-level field the new build is missing from the published croissant, and mark its
  provenance ``carried_over`` so the site asks the maintainer to check it, except a release's date when the new
  build describes a different version

Fields outside the spec's lists (``conditionsOfAccess``, ``isAccessibleForFree``, ``alternateName``, ...) are not
carried over: a build that drops them is closer to the spec.
"""

import json

# Croissant 1.1, "Dataset-level information":
# https://docs.mlcommons.org/croissant/docs/croissant-spec-1.1.html#dataset-level-information
REQUIRED = ("@context", "@type", "conformsTo", "name", "description", "license", "url", "creator", "datePublished")
RECOMMENDED = ("keywords", "publisher", "version", "dateCreated", "dateModified", "sameAs", "sdLicense", "inLanguage")
OPTIONAL = ("citeAs", "isLiveDataset")
SPEC_FIELDS = REQUIRED + RECOMMENDED + OPTIONAL

# These describe one release, so they aren't carried over when the new build describes a different version.
RELEASE_FIELDS = ("version", "datePublished", "dateModified")

# Placeholders the pipeline writes when it found nothing; they don't count as a value.
EMPTY = (None, "", [], {}, "Not Found", "Not found", "not found")


def top_field(path: str) -> str:
    """``creator[0].name`` -> ``creator``; ``"@context".cr`` -> ``@context``."""
    if path.startswith('"'):
        return path[1:].split('"', 1)[0]
    for i, ch in enumerate(path):
        if ch in ".[":
            return path[:i]
    return path


def _is_empty(value) -> bool:
    return any(value == e and type(value) is type(e) for e in EMPTY)


def carry_over(new: dict, published: dict, provenance: dict[str, dict]) -> tuple[dict, list[str], list[str]]:
    """Merge a new build into the published croissant.

    Returns the merged croissant, the fields kept because a maintainer confirmed them, and the fields carried
    over because the new build left them out. ``new`` is not modified.
    """
    merged = dict(new)
    confirmed = sorted({top_field(p) for p, e in provenance.items() if e.get("source") == "maintainer"})
    confirmed = [f for f in confirmed if f in published and f not in ("distribution", "recordSet")]
    for field in confirmed:
        merged[field] = published[field]
    new_release = not _is_empty(new.get("version")) and new.get("version") != published.get("version")
    carried = [f for f in SPEC_FIELDS
               if f not in confirmed and _is_empty(new.get(f)) and not _is_empty(published.get(f))
               and not (new_release and f in RELEASE_FIELDS)]
    for field in carried:
        merged[field] = published[field]
    return merged, confirmed, carried


def mark_carried(provenance: dict[str, dict], carried: list[str], published: dict) -> dict[str, dict]:
    """Flag the provenance of carried-over fields, adding an entry for any field that had none."""
    marked = dict(provenance)
    for field in carried:
        paths = [p for p in provenance if top_field(p) == field]
        for path in paths:
            marked[path] = provenance[path] | {"carried_over": True}
        if not paths:
            value = published[field]
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            marked[field] = {"path": field, "value": text, "url": "", "confidence": None,
                             "source": "earlier build", "carried_over": True}
    return marked
