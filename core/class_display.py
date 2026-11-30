"""Display-only local class detail; never assign a class score."""
import re
import unicodedata

_GROUP = re.compile(r"(?<![A-Za-z0-9])([ABC])\s*(?:級\s*)?([1-9]\d{0,2})(?:\s*(?:[-‐‑–—ー]\s*|\(\s*)([1-9]\d{0,2}|[一二三四五六七八九十百]+)\s*\)?|\s*([一二三四五六七八九十百]+)(?:組)?)?", re.I)


def local_class_display(run):
    """Recover an explicit group from this run's own evidence, not its peers."""
    base = str(run.get("class_label") or "").strip()
    candidates = []
    for key in ("class_text", "race_name", "previous_race", "class_label"):
        source = unicodedata.normalize("NFKC", str(run.get(key) or ""))
        for m in _GROUP.finditer(source):
            group = m[3] or m[4]
            label = m[1].upper() + m[2]
            # Preserve compact labels literally; do not infer C29 = C2-9.
            candidates.append((bool(group), label + ("-" + group if group else "")))
    if not candidates:
        return base
    # Prefer the explicit detailed form over the stored broad class.
    detailed = list(dict.fromkeys(label for has_group, label in candidates if has_group))
    if len(detailed) == 1:
        return detailed[0]
    if len(detailed) > 1:
        return base  # ambiguous combined classes: do not choose a group
    compact = list(dict.fromkeys(label for _, label in candidates))
    if len(compact) == 1:
        return compact[0]
    extended = [label for label in compact if len(label) > 2 and label.startswith(base)]
    return extended[0] if base and len(extended) == 1 else base
