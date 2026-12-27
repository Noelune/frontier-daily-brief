#!/usr/bin/env python3
"""Validate the static daily brief site without third-party dependencies."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from typing import DefaultDict, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import unquote, urlsplit


ARCHIVE_DATES = tuple(f"2026-04-{day:02d}" for day in range(20, 25))
ARCHIVE_FILES = tuple(f"{date}.html" for date in ARCHIVE_DATES)
REDIRECT_TARGET = "2026-04-24.html"
FONT_URL_RE = re.compile(r"url\(\s*(['\"]?)([^'\")\s]+)\1\s*\)", re.IGNORECASE)
MARKDOWN_LINK_RE = re.compile(r"\[[^\]]*\]\(https?", re.IGNORECASE)
PLACEHOLDER_RE = re.compile(r"(?:XXXXXX|PLACEHOLDER|TODO)", re.IGNORECASE)
REFRESH_RE = re.compile(r"^\s*0\s*;\s*url\s*=\s*(.+?)\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class Link:
    href: str
    line: int
    is_anchor: bool
    rel: str


class SiteParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: DefaultDict[str, List[int]] = defaultdict(list)
        self.links: List[Link] = []
        self.meta: List[Dict[str, str]] = []
        self.tags: Counter[str] = Counter()

    def handle_starttag(self, tag: str, attrs: Sequence[Tuple[str, Optional[str]]]) -> None:
        self._handle_tag(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: Sequence[Tuple[str, Optional[str]]]) -> None:
        self._handle_tag(tag, attrs)

    def _handle_tag(self, tag: str, attrs: Sequence[Tuple[str, Optional[str]]]) -> None:
        self.tags[tag.lower()] += 1
        attributes = {key.lower(): value or "" for key, value in attrs}
        line = self.getpos()[0]

        element_id = attributes.get("id", "")
        if element_id:
            self.ids[element_id].append(line)

        href = attributes.get("href")
        if href:
            self.links.append(Link(href, line, tag.lower() == "a", attributes.get("rel", "")))

        if tag.lower() == "meta":
            self.meta.append(attributes)


def read_site(root: Path) -> Tuple[Dict[str, str], Dict[str, SiteParser]]:
    texts: Dict[str, str] = {}
    parsers: Dict[str, SiteParser] = {}
    for path in sorted(root.glob("*.html")):
        name = path.name
        text = path.read_text(encoding="utf-8")
        parser = SiteParser()
        parser.feed(text)
        parser.close()
        texts[name] = text
        parsers[name] = parser
    return texts, parsers


def resolve_local_path(root: Path, source_name: str, raw_path: str) -> Optional[Path]:
    path_text = unquote(raw_path)
    if not path_text:
        return root / source_name
    if path_text.startswith("/"):
        return root / path_text.lstrip("/")
    return (root / source_name).parent / path_text


def is_external_href(href: str) -> bool:
    parsed = urlsplit(href)
    return bool(parsed.scheme or href.startswith("//"))


def local_link_errors(root: Path, parsers: Dict[str, SiteParser]) -> List[str]:
    errors: List[str] = []
    for source_name, parser in parsers.items():
        for link in parser.links:
            if is_external_href(link.href):
                continue
            parsed = urlsplit(link.href)
            if not parsed.path and not parsed.fragment:
                continue

            target_path = resolve_local_path(root, source_name, parsed.path)
            try:
                target_name = target_path.relative_to(root).as_posix()
            except ValueError:
                errors.append(f"{source_name}:{link.line}: link escapes site root: {link.href}")
                continue
            if not target_path.is_file():
                errors.append(f"{source_name}:{link.line}: missing target {target_name}")
                continue

            if parsed.fragment:
                target_parser = parsers.get(target_path.name)
                if target_parser is None:
                    continue
                fragment = unquote(parsed.fragment)
                if fragment not in target_parser.ids:
                    errors.append(
                        f"{source_name}:{link.line}: missing anchor {target_name}#{fragment}"
                    )
        
    return errors


def duplicate_id_errors(parsers: Dict[str, SiteParser]) -> List[str]:
    errors: List[str] = []
    for name, parser in parsers.items():
        duplicates = {
            element_id: lines
            for element_id, lines in parser.ids.items()
            if len(lines) > 1
        }
        for element_id, lines in sorted(duplicates.items()):
            errors.append(f"{name}: id={element_id!r} occurs {len(lines)} times at lines {lines}")
    return errors


def archive_errors(root: Path, parsers: Dict[str, SiteParser]) -> List[str]:
    errors: List[str] = []
    missing_files = [name for name in ARCHIVE_FILES if not (root / name).is_file()]
    for name in missing_files:
        errors.append(f"missing archive file: {name}")

    for name in ARCHIVE_FILES:
        parser = parsers.get(name)
        if parser is None:
            continue
        linked_files = {
            Path(unquote(urlsplit(link.href).path)).name
            for link in parser.links
            if not is_external_href(link.href)
        }
        missing = [archive for archive in ARCHIVE_FILES if archive not in linked_files]
        if missing:
            errors.append(f"{name}: archive navigation missing {', '.join(missing)}")
    return errors


def residue_errors(texts: Dict[str, str]) -> List[str]:
    errors: List[str] = []
    for name, text in texts.items():
        bold_count = text.count("**")
        markdown_count = len(MARKDOWN_LINK_RE.findall(text))
        placeholder_count = len(PLACEHOLDER_RE.findall(text))
        if bold_count:
            errors.append(f"{name}: {bold_count} literal ** marker(s)")
        if markdown_count:
            errors.append(f"{name}: {markdown_count} Markdown link fragment(s)")
        if placeholder_count:
            errors.append(f"{name}: {placeholder_count} placeholder marker(s)")
    return errors


def metadata_errors(parsers: Dict[str, SiteParser]) -> List[str]:
    errors: List[str] = []
    for name in ARCHIVE_FILES:
        parser = parsers.get(name)
        if parser is None:
            continue
        descriptions = [
            meta.get("content", "").strip()
            for meta in parser.meta
            if meta.get("name", "").lower() == "description"
        ]
        if not any(descriptions):
            errors.append(f"{name}: missing non-empty meta description")
    return errors


def font_errors(root: Path, texts: Dict[str, str]) -> List[str]:
    errors: List[str] = []
    for name, text in texts.items():
        for match in FONT_URL_RE.finditer(text):
            raw_url = match.group(2)
            if ".woff" not in raw_url.lower() or is_external_href(raw_url):
                continue
            parsed = urlsplit(raw_url)
            target = resolve_local_path(root, name, parsed.path)
            if target is None or not target.is_file():
                display_target = parsed.path or raw_url
                errors.append(f"{name}: missing font file {display_target}")
    return errors


def redirect_errors(root: Path, parsers: Dict[str, SiteParser]) -> List[str]:
    errors: List[str] = []
    for name in ("index.html", "latest.html"):
        path = root / name
        parser = parsers.get(name)
        if parser is None:
            errors.append(f"missing redirect page: {name}")
            continue

        refresh_targets = []
        for meta in parser.meta:
            if meta.get("http-equiv", "").lower() != "refresh":
                continue
            match = REFRESH_RE.match(meta.get("content", ""))
            if match:
                refresh_targets.append(match.group(1).strip(" '\""))
        if REDIRECT_TARGET not in {
            Path(unquote(urlsplit(target).path)).name for target in refresh_targets
        }:
            errors.append(f"{name}: missing meta refresh 0 redirect to {REDIRECT_TARGET}")

        canonical_targets = []
        clickable_targets = []
        for link in parser.links:
            parsed = urlsplit(link.href)
            target_name = Path(unquote(parsed.path)).name
            if "canonical" in link.rel.lower().split():
                canonical_targets.append(target_name)
            if link.is_anchor and not is_external_href(link.href):
                clickable_targets.append(target_name)
        if REDIRECT_TARGET not in canonical_targets:
            errors.append(f"{name}: missing canonical link to {REDIRECT_TARGET}")
        if REDIRECT_TARGET not in clickable_targets:
            errors.append(f"{name}: missing clickable link to {REDIRECT_TARGET}")

        if parser.tags["article"] or parser.tags["section"]:
            errors.append(f"{name}: contains article/section content instead of a stub")
        if path.stat().st_size > 12000:
            errors.append(f"{name}: redirect stub is {path.stat().st_size} B (> 12000 B)")
    return errors


def error_page_errors(root: Path, parsers: Dict[str, SiteParser]) -> List[str]:
    errors: List[str] = []
    name = "404.html"
    path = root / name
    parser = parsers.get(name)
    if parser is None or not path.is_file():
        return [f"missing error page: {name}"]

    linked_files = {
        Path(unquote(urlsplit(link.href).path)).name
        for link in parser.links
        if link.is_anchor and not is_external_href(link.href)
    }
    required_targets = ("index.html", *ARCHIVE_FILES)
    missing = [target for target in required_targets if target not in linked_files]
    if missing:
        errors.append(f"{name}: missing links to {', '.join(missing)}")
    return errors


def print_result(name: str, errors: Iterable[str]) -> bool:
    details = list(errors)
    if not details:
        print(f"[PASS] {name}")
        return True
    print(f"[FAIL] {name} ({len(details)} issue(s))")
    for detail in details:
        print(f"  - {detail}")
    return False


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    texts, parsers = read_site(root)
    if not texts:
        print(f"[FAIL] site files: no HTML files found under {root}")
        return 1

    checks = (
        ("duplicate IDs", duplicate_id_errors(parsers)),
        ("internal links and anchors", local_link_errors(root, parsers)),
        ("five archive dates", archive_errors(root, parsers)),
        ("Markdown and placeholder residue", residue_errors(texts)),
        ("meta description", metadata_errors(parsers)),
        ("font reference files", font_errors(root, texts)),
        ("index/latest redirect stubs", redirect_errors(root, parsers)),
        ("404 error page", error_page_errors(root, parsers)),
    )

    passed = sum(print_result(name, errors) for name, errors in checks)
    failed = len(checks) - passed
    print(f"\n{passed}/{len(checks)} checks passed; {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
