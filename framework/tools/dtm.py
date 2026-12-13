#!/usr/bin/env python3
"""Daily Note lifecycle and structural checks for the Digital TeamMate."""

from __future__ import annotations

import argparse
import calendar
import hashlib
import fcntl
import os
import tempfile
from contextlib import contextmanager
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parent.parent
DAILY = ROOT / "daily"
RECURRENCE = ROOT / "dtm" / "recurring-tasks.json"
LOG = ROOT / "log.md"

SECTIONS = [
    "Previous Day",
    "Focus",
    "Blockers",
    "Personal To-Do",
    "Professional To-Do",
    "Schedule & Recurring",
    "Notes & Activity",
    "Decisions",
    "References",
    "Open Questions",
]
AREA_SECTION = {
    "personal": "Personal To-Do",
    "professional": "Professional To-Do",
    "schedule": "Schedule & Recurring",
}
TASK_LINE_RE = re.compile(
    r"^(?P<indent>[ \t]*)- \[(?P<state>[ xX])\] (?P<body>.+)$"
)
QUESTION_RE = re.compile(r"^- (?!\[[ xX]\] )(?!<!--)(.+)$", re.M)
WIKI_LINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
BLOCKERS_REQUIRED_FROM = date(2026, 7, 7)
REFERENCE_LOG_REQUIRED_FROM = date(2026, 7, 22)
LOG_REQUIRED_PREFIXES = ("projects/", "work/", "documents/", "writing/")
FOCUS_SPLIT_MARKERS = (
    " then ",
    " and then ",
    ", then ",
    " followed by ",
)


class DTMError(RuntimeError):
    """A safe, user-actionable DTM configuration or lifecycle failure."""


def local_now() -> datetime:
    settings = ROOT / 'dtm' / 'settings.json'
    if not settings.exists():
        return datetime.now().astimezone()
    try:
        config = json.loads(settings.read_text(encoding='utf-8'))
        timezone = config['timezone']
        if not isinstance(timezone, str):
            raise ValueError('timezone must be a string')
        return datetime.now(ZoneInfo(timezone))
    except (OSError, ValueError, KeyError, TypeError, ZoneInfoNotFoundError) as exc:
        raise DTMError(f'Invalid DTM timezone settings: {exc}') from exc


def vault_root() -> Path:
    return DAILY.parent


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid ISO date: {value}") from exc


def active_note_path(day: date) -> Path:
    return DAILY / f"{day.isoformat()}.md"


def note_path(day: date) -> Path:
    return active_note_path(day)


def note_exists(day: date) -> bool:
    return note_path(day).exists()


def note_link(day: date) -> str:
    return note_path(day).relative_to(vault_root()).with_suffix("").as_posix()


def active_note_files() -> list[Path]:
    return sorted(path for path in DAILY.glob("*.md") if path.name != "README.md")


def all_note_files() -> list[Path]:
    return active_note_files()


def read_note(day: date) -> str | None:
    path = note_path(day)
    return path.read_text(encoding="utf-8") if path.exists() else None


def section(text: str, heading: str) -> str:
    match = re.search(
        rf"^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)",
        text,
        flags=re.M | re.S,
    )
    return match.group(1).strip() if match else ""


def incomplete_tasks(text: str, heading: str, *, exclude_recurring: bool = False) -> list[str]:
    carried: list[str] = []
    # Each stack entry stores source indentation and the depth it has in the
    # carried task tree. Completed tasks are omitted, while unfinished children
    # stay nested under the nearest unfinished ancestor.
    stack: list[tuple[int, int | None]] = []

    for line in section(text, heading).splitlines():
        match = TASK_LINE_RE.match(line)
        if not match:
            continue

        source_indent = len(match.group("indent").expandtabs(4))
        while stack and stack[-1][0] >= source_indent:
            stack.pop()

        carried_parent_depth = next(
            (depth for _, depth in reversed(stack) if depth is not None),
            None,
        )
        carried_depth: int | None = None
        generated = exclude_recurring and re.search(r'<!--\s*recurring:[^>]+-->', match.group('body'))
        if match.group("state") == " " and not generated:
            carried_depth = (
                0 if carried_parent_depth is None else carried_parent_depth + 1
            )
            carried.append(f"{'  ' * carried_depth}- [ ] {match.group('body')}")

        stack.append((source_indent, carried_depth))

    return carried


def carryable_schedule_tasks(text: str) -> list[str]:
    return [
        line
        for line in incomplete_tasks(text, "Schedule & Recurring", exclude_recurring=True)
    ]


def open_questions(text: str) -> list[str]:
    return [f"- {item.strip()}" for item in QUESTION_RE.findall(section(text, "Open Questions"))]


def reference_links(text: str) -> list[str]:
    links: list[str] = []
    for target in WIKI_LINK_RE.findall(section(text, "References")):
        normalised = normalise_link_target(target)
        if normalised.startswith(LOG_REQUIRED_PREFIXES):
            links.append(normalised)
    return links


def normalise_link_target(target: str) -> str:
    return target.strip().removesuffix('.md')


def normalised_link_targets(text: str) -> set[str]:
    return {normalise_link_target(target) for target in WIKI_LINK_RE.findall(text)}


def focus_items(text: str) -> list[str]:
    return re.findall(r"^\d+\.\s+(.+)$", section(text, "Focus"), re.M)


def looks_like_bundled_focus_item(item: str) -> bool:
    normalised = f" {item.strip().casefold()} "
    return any(marker in normalised for marker in FOCUS_SPLIT_MARKERS)


def set_previous_day_line(text: str, replacement: str) -> str:
    previous_section = re.search(
        r"(^## Previous Day\s*$\n)(.*?)(?=^## |\Z)",
        text,
        flags=re.M | re.S,
    )
    if previous_section is None:
        return text
    body = previous_section.group(2)
    updated_body = re.sub(
        r"^(Previous note: .+|No Daily Note exists for the previous calendar day\.)$",
        "",
        body,
        flags=re.M,
    ).lstrip("\n")
    updated_body = f"{replacement}\n\n{updated_body}" if updated_body.strip() else f"{replacement}\n"
    return text[: previous_section.start(2)] + updated_body + text[previous_section.end(2) :]


def sync_note_links(day: date) -> bool:
    path = note_path(day)
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8")
    previous_day = day - timedelta(days=1)
    next_day = day + timedelta(days=1)
    previous_value = f'"[[{note_link(previous_day)}|{previous_day.isoformat()}]]"' if note_exists(previous_day) else ""
    next_value = f'"[[{note_link(next_day)}|{next_day.isoformat()}]]"' if note_exists(next_day) else ""
    previous_line = (
        f"Previous note: [[{note_link(previous_day)}|{previous_day.isoformat()}]]"
        if note_exists(previous_day)
        else "No Daily Note exists for the previous calendar day."
    )
    changed = replace_frontmatter_value(text, "previous", previous_value)
    changed = replace_frontmatter_value(changed, "next", next_value)
    changed = set_previous_day_line(changed, previous_line)
    if changed != text:
        path.write_text(changed, encoding="utf-8")
        return True
    return False


def load_recurrence() -> dict[str, object]:
    return json.loads(RECURRENCE.read_text(encoding="utf-8"))


def applies(rule: dict[str, object], day: date) -> bool:
    if not rule.get("enabled", False):
        return False
    schedule = rule.get("schedule", {})
    if not isinstance(schedule, dict):
        return False
    frequency = schedule.get("frequency")
    if frequency == "daily":
        return True
    if frequency == "weekly":
        weekdays = schedule.get("weekdays", [])
        return isinstance(weekdays, list) and day.strftime("%A") in weekdays
    if frequency == "monthly":
        configured = schedule.get("day")
        if configured == "last":
            return day.day == calendar.monthrange(day.year, day.month)[1]
        return isinstance(configured, int) and day.day == configured
    return False


def recurrence_instances(day: date) -> dict[str, list[str]]:
    require_valid_recurrence()
    result = {heading: [] for heading in AREA_SECTION.values()}
    for rule in load_recurrence().get("tasks", []):
        if not isinstance(rule, dict) or not applies(rule, day):
            continue
        area = rule.get("area")
        if area not in AREA_SECTION:
            continue
        result[AREA_SECTION[str(area)]].append(
            f'- [ ] {rule["task"]} <!-- recurring:{rule["id"]} -->'
        )
    return result


def unique(lines: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for line in lines:
        key = re.sub(r"\s*<!-- recurring:[^>]+ -->\s*$", "", line).casefold()
        if key not in seen:
            seen.add(key)
            result.append(line)
    return result


def block(lines: list[str], empty_hint: str | None = None) -> str:
    if lines:
        return "\n".join(lines)
    return f"<!-- {empty_hint} -->" if empty_hint else ""


def render_note(day: date, previous_text: str | None) -> str:
    previous_day = day - timedelta(days=1)
    recurrence = recurrence_instances(day)
    personal: list[str] = []
    professional: list[str] = []
    schedule: list[str] = []
    questions: list[str] = []

    if previous_text:
        personal = incomplete_tasks(previous_text, "Personal To-Do", exclude_recurring=True)
        professional = incomplete_tasks(previous_text, "Professional To-Do", exclude_recurring=True)
        schedule = carryable_schedule_tasks(previous_text)
        questions = open_questions(previous_text)

    personal = unique(personal + recurrence["Personal To-Do"])
    professional = unique(professional + recurrence["Professional To-Do"])
    schedule = unique(schedule + recurrence["Schedule & Recurring"])
    previous_link = (
        f"[[{note_link(previous_day)}|{previous_day.isoformat()}]]"
        if previous_text
        else "No Daily Note exists for the previous calendar day."
    )
    focus = ""
    previous_summary = (
        f"Previous note: {previous_link}\n\n"
        "<!-- DTM: replace this comment with a concise synthesis of the previous day. -->"
        if previous_text
        else previous_link
    )
    now = local_now().strftime("%H:%M")

    return f"""---
title: Daily Note — {day.isoformat()}
type: daily-note
date: {day.isoformat()}
status: open
previous: {f'"{previous_link}"' if previous_text else ''}
next:
tags:
  - daily-note
  - dtm
---

# {day.strftime('%A, %d %B %Y').replace(' 0', ' ')}

## Previous Day

{previous_summary}

## Focus

{focus}

## Blockers

<!-- DTM: list only genuine blockers here. If an item is blocked because progress depends on a third party or another condition outside the user's control, keep it out of Focus unless there is a real actionable step available today. Do not mention the blocked path inside Focus as a caveat or "not this" reminder; Focus should name only positive actions. -->

## Personal To-Do

{block(personal, 'No carried personal tasks.')}

## Professional To-Do

{block(professional, 'No carried professional tasks.')}

## Schedule & Recurring

{block(schedule, 'No scheduled or recurring tasks apply today.')}

## Notes & Activity

- {now} — DTM — Opened the day and carried forward active work.

## Decisions

<!-- Record only concise bullet-point decisions with longer-term implications here; keep detail in Notes & Activity and linked documents. -->

## References

<!-- List only documents created or updated by the DTM today. -->

## Open Questions

{block(questions, 'No active open questions.')}
"""


def replace_frontmatter_value(text: str, field: str, value: str) -> str:
    pattern = re.compile(rf"^{re.escape(field)}:.*$", re.M)
    replacement = f"{field}: {value}"
    if pattern.search(text):
        return pattern.sub(replacement, text, count=1)
    end = text.find("\n---\n", 4)
    if end < 0:
        return text
    return text[:end] + f"\n{replacement}" + text[end:]


def close_day(day: date, next_day: date | None = None) -> bool:
    path = note_path(day)
    if not path.exists():
        print(f"No Daily Note to close: {path.relative_to(vault_root())}")
        return False
    text = path.read_text(encoding="utf-8")
    changed = replace_frontmatter_value(text, "status", "closed")
    if next_day:
        changed = replace_frontmatter_value(
            changed, "next", f'"[[{note_link(next_day)}|{next_day.isoformat()}]]"'
        )
    if changed != text:
        path.write_text(changed, encoding="utf-8")
        print(f"Closed {path.relative_to(vault_root())}")
    else:
        print(f"Already closed {path.relative_to(vault_root())}")
    return True


def open_day(day: date) -> bool:
    path = active_note_path(day)
    if path.exists():
        print(f"Already open/present: {path.relative_to(vault_root())}")
        return False
    previous_text = read_note(day - timedelta(days=1))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_note(day, previous_text), encoding="utf-8")
    print(f"Created {path.relative_to(vault_root())}")
    return True


def append_activity(day: date, actor: str, message: str, timestamp: str | None = None) -> bool:
    path = note_path(day)
    if not path.exists():
        raise DTMError(f"No Daily Note exists for {day.isoformat()}")
    if not actor.strip():
        raise DTMError("Activity actor must be non-empty")
    if not message.strip():
        raise DTMError("Activity message must be non-empty")
    time_value = timestamp or local_now().strftime("%H:%M")
    if not re.fullmatch(r"\d{2}:\d{2}", time_value):
        raise DTMError("Activity time must use HH:MM format")

    text = path.read_text(encoding="utf-8")
    notes_match = re.search(r"^## Notes & Activity\s*$", text, re.M)
    if notes_match is None:
        raise DTMError(f"{path.relative_to(vault_root())} is missing the Notes & Activity section")
    decisions_match = re.search(r"^## Decisions\s*$", text, re.M)
    if decisions_match is None:
        raise DTMError(f"{path.relative_to(vault_root())} is missing the Decisions section")

    entry = f"- {time_value} — {actor.strip()} — {message.strip()}"
    notes_heading = "## Notes & Activity"
    notes_start = notes_match.start()
    notes_end = notes_match.end()
    marker_start = decisions_match.start()
    marker_end = decisions_match.end()
    after = text[marker_end:]
    notes_prefix = text[:notes_start]
    notes_body = text[notes_end:marker_start]
    notes_lines = notes_body.rstrip("\n").splitlines()
    if entry in notes_lines:
        print(f"Activity already present in {path.relative_to(vault_root())}")
        return False
    if notes_lines and notes_lines[-1].strip():
        notes_lines.append(entry)
    else:
        notes_lines = [line for line in notes_lines if line.strip()]
        notes_lines.append(entry)

    updated_before = f"{notes_prefix}{notes_heading}\n{chr(10).join(notes_lines)}\n\n"
    path.write_text(f"{updated_before}## Decisions{after}", encoding="utf-8")
    print(f"Updated {path.relative_to(vault_root())}")
    return True


def rollover(day: date) -> int:
    # Validate before closing yesterday so bad configuration cannot leave the
    # lifecycle half-applied with no new Daily Note.
    require_valid_recurrence()
    previous_day = day - timedelta(days=1)
    close_day(previous_day, day)
    open_day(day)
    text = read_note(day)
    if text and '<!-- DTM: replace this comment with a concise synthesis of the previous day. -->' in section(text, 'Previous Day'):
        print('Morning preparation pending. On DTM startup, run python3 tools/dtm.py context --previous, then record the summary and Focus; see dtm/README.md.')
    return 0


def validate_recurrence() -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        config = load_recurrence()
    except (OSError, json.JSONDecodeError) as exc:
        return [f"dtm/recurring-tasks.json: {exc}"], warnings
    if not isinstance(config, dict):
        errors.append("dtm/recurring-tasks.json: top level must be an object")
        return errors, warnings
    if config.get("version") != 1 or not isinstance(config.get("tasks"), list):
        errors.append("dtm/recurring-tasks.json: expected version 1 and a tasks list")
        return errors, warnings
    ids: set[str] = set()
    weekdays = set(calendar.day_name)
    for position, rule in enumerate(config["tasks"], start=1):
        label = f"recurrence rule {position}"
        if not isinstance(rule, dict):
            errors.append(f"{label}: must be an object")
            continue
        for field in ("id", "task", "area", "enabled", "schedule"):
            if field not in rule:
                errors.append(f"{label}: missing {field}")
        rule_id = rule.get("id")
        if not isinstance(rule_id, str) or not re.fullmatch(r"[a-z0-9-]+", rule_id):
            errors.append(f"{label}: id must use lowercase kebab-case")
        elif rule_id in ids:
            errors.append(f"{label}: duplicate id {rule_id}")
        else:
            ids.add(rule_id)
        task = rule.get("task")
        if not isinstance(task, str) or not task.strip():
            errors.append(f"{label}: task must be a non-empty string")
        if rule.get("area") not in AREA_SECTION:
            errors.append(f"{label}: invalid area {rule.get('area')!r}")
        if not isinstance(rule.get("enabled"), bool):
            errors.append(f"{label}: enabled must be true or false")
        schedule = rule.get("schedule")
        if not isinstance(schedule, dict):
            errors.append(f"{label}: schedule must be an object")
            continue
        frequency = schedule.get("frequency")
        if frequency not in {"daily", "weekly", "monthly"}:
            errors.append(f"{label}: unsupported frequency {frequency!r}")
        if frequency == "weekly":
            values = schedule.get("weekdays")
            if not isinstance(values, list) or not values or any(v not in weekdays for v in values):
                errors.append(f"{label}: weekly schedule needs valid weekday names")
        if frequency == "monthly":
            value = schedule.get("day")
            if value != "last" and (not isinstance(value, int) or not 1 <= value <= 31):
                errors.append(f"{label}: monthly day must be 1..31 or 'last'")
            elif isinstance(value, int) and value > 28:
                warnings.append(f"{label}: will not occur in months without day {value}")
    return errors, warnings


def require_valid_recurrence() -> None:
    errors, _ = validate_recurrence()
    if errors:
        details = "\n".join(f"- {error}" for error in errors)
        raise DTMError(f"Invalid recurrence configuration:\n{details}")


def log_entries_by_date(log_text: str, day: date) -> list[str]:
    header = re.compile(r"^## \[(\d{4}-\d{2}-\d{2})\] ([a-z-]+) \| .+$", re.M)
    matches = list(header.finditer(log_text))
    entries: list[str] = []
    for index, match in enumerate(matches):
        if match.group(2) != "dtm":
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(log_text)
        entry = log_text[match.start() : end]
        backfill = re.search(r"^<!-- dtm-backfill: (\d{4}-\d{2}-\d{2}) -->$", entry, re.M)
        if match.group(1) == day.isoformat() or (backfill and backfill.group(1) == day.isoformat()):
            entries.append(entry)
    return entries


def lint(day: date | None = None) -> int:
    errors, warnings = validate_recurrence()
    log_text = LOG.read_text(encoding="utf-8") if LOG.exists() else ""
    note_files = [note_path(day)] if day is not None and note_path(day).exists() else ([] if day is not None else all_note_files())
    for path in note_files:
        if not DATE_RE.fullmatch(path.stem):
            warnings.append(f"{path.relative_to(ROOT)}: filename is not an ISO date")
            continue
        note_day = date.fromisoformat(path.stem)
        text = path.read_text(encoding="utf-8")
        required_sections = [
            heading
            for heading in SECTIONS
            if heading != "Blockers" or note_day >= BLOCKERS_REQUIRED_FROM
        ]
        for heading in required_sections:
            count = len(re.findall(rf"^## {re.escape(heading)}\s*$", text, re.M))
            if count != 1:
                errors.append(
                    f"{path.relative_to(ROOT)}: section {heading!r} occurs {count} times"
                )
        positions = [text.find(f"## {heading}") for heading in required_sections]
        if all(position >= 0 for position in positions) and positions != sorted(positions):
            errors.append(f"{path.relative_to(ROOT)}: required sections are out of order")
        for field in ("type: daily-note", f"date: {path.stem}", "status:"):
            if field not in text[: text.find("\n---\n", 4) + 5]:
                errors.append(f"{path.relative_to(ROOT)}: missing frontmatter value {field}")
        for item in focus_items(text):
            if looks_like_bundled_focus_item(item):
                errors.append(
                    f"{path.relative_to(ROOT)}: bundled Focus item should be split into distinct tasks: {item!r}"
                )
        if note_day >= REFERENCE_LOG_REQUIRED_FROM:
            day_entries = log_entries_by_date(log_text, note_day)
            for target in sorted(set(reference_links(text))):
                if not any(target in normalised_link_targets(entry) for entry in day_entries):
                    errors.append(
                        f"{path.relative_to(ROOT)}: Reference [[{target}]] lacks a same-day dtm entry in log.md"
                    )

    for item in sorted(set(errors)):
        print(f"ERROR   {item}")
    for item in sorted(set(warnings)):
        print(f"WARNING {item}")
    print(
        f"Checked {len(note_files)} Daily Note(s): "
        f"{len(set(errors))} error(s), {len(set(warnings))} warning(s)."
    )
    return 1 if errors else 0


def status() -> int:
    require_valid_recurrence()
    notes = active_note_files()
    if not notes:
        print("No Daily Notes.")
        return 0
    latest = notes[-1]
    text = latest.read_text(encoding="utf-8")
    task_count = sum(
        len(incomplete_tasks(text, heading))
        for heading in ("Personal To-Do", "Professional To-Do", "Schedule & Recurring")
    )
    question_count = len(open_questions(text))
    status_match = re.search(r"^status:\s*(\S+)", text, re.M)
    current_status = status_match.group(1) if status_match else "unknown"
    enabled = sum(1 for rule in load_recurrence().get("tasks", []) if rule.get("enabled"))
    print(f"Latest note: {latest.stem} ({current_status})")
    print(f"Outstanding tasks: {task_count}")
    print(f"Open questions: {question_count}")
    print(f"Enabled recurrence rules: {enabled}")
    return 0


@contextmanager
def write_guard():
    lock_path = ROOT / 'dtm' / '.daily-write.lock'
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def snapshot(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def task_tree(body: str) -> list[dict[str, object]]:
    """Parse task ancestry once, using indentation relative to preceding tasks."""
    nodes: list[dict[str, object]] = []
    stack: list[int] = []
    for index, line in enumerate(body.splitlines()):
        match = TASK_LINE_RE.match(line)
        if not match:
            continue
        indent = len(match.group('indent').expandtabs(4))
        while stack and nodes[stack[-1]]['indent'] >= indent:
            stack.pop()
        parent = stack[-1] if stack else None
        path = list(nodes[parent]['path']) if parent is not None else []
        path.append(match.group('body'))
        nodes.append({'line': index, 'indent': indent, 'parent': parent,
                      'path': path, 'wording': match.group('body'),
                      'completed': match.group('state').lower() == 'x'})
        stack.append(len(nodes) - 1)
    return nodes


def tasks(text: str) -> list[dict[str, object]]:
    result = []
    for heading in AREA_SECTION.values():
        for node in task_tree(section(text, heading)):
            result.append({'section': heading, 'path': node['path'],
                           'wording': node['wording'], 'completed': node['completed'],
                           'top_level': node['parent'] is None})
    return result


def morning_summary_present(previous_body: str) -> bool:
    summary = re.sub(r'<!--.*?-->', '', previous_body, flags=re.S)
    summary = re.sub(r'^Previous note:.*$', '', summary, flags=re.M).strip()
    return bool(summary)


def morning_focus_state(text: str) -> str:
    body = section(text, 'Focus')
    visible = re.sub(r'<!--.*?-->', '', body, flags=re.S).strip()
    if visible:
        return 'set'
    if '<!-- DTM: focus intentionally empty -->' in body:
        return 'intentionally-empty'
    return 'unset'


def previous_recap(text: str, budget: int = 1400) -> dict[str, object]:
    """Return whole entries only, with per-section counts of omissions."""
    candidates: dict[str, list[str]] = {}
    for heading in ('Notes & Activity', 'Decisions'):
        entries: list[str] = []
        in_entry = False
        after_blank = False
        body = re.sub(r'<!--.*?-->', '', section(text, heading), flags=re.S)
        for line in body.splitlines():
            if re.match(r'^[-*] ', line):
                entries.append(line)
                in_entry = True
                after_blank = False
            elif not line.strip():
                after_blank = True
            elif in_entry and (not after_blank or line.startswith((' ', '\t'))):
                entries[-1] += ('\n\n' if after_blank else '\n') + line
                after_blank = False
            else:
                entries.append(line)
                in_entry = True
                after_blank = False
        candidates[heading] = entries
    for heading in AREA_SECTION.values():
        candidates[heading] = [
            ('[x] ' if item['completed'] else '[ ] ') + ' > '.join(item['path'])
            for item in tasks(text) if item['section'] == heading
        ]
    included: dict[str, list[str]] = {}
    omitted: dict[str, int] = {}
    remaining = budget
    for heading, entries in candidates.items():
        selected: list[str] = []
        # Prefer recent activity, preserving its reading order in the result.
        for entry in reversed(entries):
            if len(entry) <= remaining:
                selected.append(entry)
                remaining -= len(entry)
        included[heading] = list(reversed(selected))
        omitted[heading] = len(entries) - len(selected)
    return {'sections': included, 'omitted_entries': omitted,
            'note': 'Omitted entries are not evidence that no work happened; request a specific section if needed.'}


def context(day: date, sections: list[str], query: str | None, previous: bool, limit: int, offset: int) -> int:
    path = note_path(day)
    text = read_note(day)
    if text is None:
        print(json.dumps({'date': day.isoformat(), 'exists': False, 'path': str(path.relative_to(ROOT))}))
        return 0
    selected = sections or ['Focus', 'Blockers', 'Open Questions']
    if any(name not in SECTIONS for name in selected):
        raise DTMError('Unknown section requested')
    matches = tasks(text)
    if query:
        matches = [item for item in matches if query.casefold() in str(item['wording']).casefold()]
    else:
        matches = [item for item in matches if item['top_level'] and not item['completed']]
    if limit < 1 or limit > 100 or offset < 0:
        raise DTMError('Limit must be 1–100 and offset must be non-negative')
    total = len(matches)
    previous_body = section(text, 'Previous Day')
    summary_marker = '<!-- DTM: replace this comment with a concise synthesis of the previous day. -->'
    if not note_exists(day - timedelta(days=1)):
        morning = 'no-previous-note'
    elif summary_marker in previous_body or not morning_summary_present(previous_body):
        morning = 'pending'
    else:
        morning = 'complete'
    focus_state = morning_focus_state(text)
    result = {'date': day.isoformat(), 'exists': True, 'path': str(path.relative_to(ROOT)),
              'snapshot': snapshot(text), 'sections': {name: section(text, name) for name in selected},
              'morning_readiness': {'summary': morning, 'focus': focus_state},
              'tasks': matches[offset:offset + limit], 'task_count': total, 'offset': offset,
              'project_links': sorted(set(link for link in WIKI_LINK_RE.findall(text) if link.startswith('projects/')))}
    if previous:
        prior = read_note(day - timedelta(days=1))
        result['previous_day'] = previous_recap(prior) if prior else None
    pending_changes = []
    if morning == 'pending':
        pending_changes.append({'type': 'morning-summary', 'text': '<replace with evidence-based summary>'})
    if focus_state == 'unset':
        pending_changes.append({'type': 'focus', 'tasks': ['<replace with exact top-level task or use an empty list>']})
    if pending_changes:
        result['routine_morning_command'] = 'python3 tools/dtm.py morning --help'
        result['morning_patch_example'] = {'snapshot': snapshot(text), 'changes': pending_changes}
        result['morning_apply_command'] = 'python3 tools/dtm.py apply --patch /dev/stdin'
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def replace_section(text: str, heading: str, body: str) -> str:
    pattern = re.compile(rf'(^## {re.escape(heading)}[ \t]*\n)(.*?)(?=^## |\Z)', re.M | re.S)
    if len(list(pattern.finditer(text))) != 1:
        raise DTMError(f'Section {heading!r} is missing or duplicated')
    return pattern.sub(lambda match: match.group(1) + '\n' + body.strip() + '\n\n', text, count=1)


def atomic_write(path: Path, text: str) -> None:
    fd, filename = tempfile.mkstemp(dir=path.parent, prefix='.dtm-', suffix='.tmp')
    try:
        os.fchmod(fd, path.stat().st_mode & 0o777)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(filename, path)
    finally:
        if os.path.exists(filename):
            os.unlink(filename)


def handoff_marker(handoff_id: object) -> str:
    if not isinstance(handoff_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', handoff_id):
        raise DTMError('Invalid handoff ID')
    return '<!-- handoff:' + handoff_id + ' -->'


def handoff_captured(handoff_id: object) -> bool:
    marker = handoff_marker(handoff_id)
    return any(marker in note.read_text(encoding='utf-8') for note in all_note_files()
               if DATE_RE.fullmatch(note.stem))


def apply_changes(day: date, payload: dict[str, object]) -> int:
    path = note_path(day)
    with write_guard():
        text = read_note(day)
        if text is None:
            raise DTMError('Daily Note does not exist')
        handoff_id = payload.get('handoff_id')
        if handoff_id is not None:
            marker = handoff_marker(handoff_id)
            if handoff_captured(handoff_id):
                print(json.dumps({'handoff': 'already-captured'}))
                return 0
        if not isinstance(payload.get('snapshot'), str) or not re.fullmatch(r'[0-9a-f]{64}', payload['snapshot']):
            if isinstance(payload.get('apply'), dict):
                raise DTMError('Invalid patch: remove the outer "apply" wrapper; use {"snapshot":"...","changes":[...]}')
            raise DTMError('Patch must be a JSON object with top-level snapshot and changes fields')
        if payload.get('snapshot') != snapshot(text):
            raise DTMError('Stale snapshot; read context again and re-match the intended changes')
        operations = payload.get('changes')
        if not isinstance(operations, list) or not operations:
            raise DTMError('changes must be a non-empty list')
        log_targets = []
        captured = False
        for operation in operations:
            if not isinstance(operation, dict):
                raise DTMError('Each change must be an object')
            kind = operation.get('type')
            if kind == 'complete-task':
                heading, task_path = operation.get('section'), operation.get('path')
                if heading not in AREA_SECTION.values() or not isinstance(task_path, list) or not task_path:
                    raise DTMError('Task completion requires section and path')
                body = section(text, heading)
                lines = body.splitlines()
                nodes = task_tree(body)
                matches = [i for i, node in enumerate(nodes) if node['path'] == task_path]
                if len(matches) != 1:
                    raise DTMError('Task path is missing or ambiguous')
                index = matches[0]
                while index is not None:
                    node = nodes[index]
                    if index != matches[0]:
                        children = [child for child in nodes if child['parent'] == index]
                        if not children or not all(child['completed'] for child in children):
                            break
                    line_index = node['line']
                    lines[line_index] = re.sub(r'^(\s*- \[)[ xX](\])', r'\g<1>x\2', lines[line_index], count=1)
                    node['completed'] = True
                    index = node['parent']
                text = replace_section(text, heading, '\n'.join(lines))
            elif kind == 'create-task':
                heading, value = operation.get('section'), operation.get('text')
                if heading not in AREA_SECTION.values() or not isinstance(value, str) or not value.strip() or '\n' in value:
                    raise DTMError('Task creation requires a task section and single-line text')
                parent_path = operation.get('parent', [])
                if not isinstance(parent_path, list) or not all(isinstance(x, str) and x for x in parent_path):
                    raise DTMError('Task parent must be a list of exact task wordings')
                if any(t['section'] == heading and t['path'] == parent_path + [value.strip()] for t in tasks(text)):
                    raise DTMError('The task already exists at that path')
                body = section(text, heading)
                if not parent_path:
                    text = replace_section(text, heading, body + '\n- [ ] ' + value.strip())
                else:
                    lines = body.splitlines()
                    nodes = task_tree(body)
                    matches = [node for node in nodes if node['path'] == parent_path]
                    if len(matches) != 1:
                        raise DTMError('Parent task is missing or ambiguous')
                    parent = matches[0]
                    indent, index = parent['indent'], parent['line']
                    if parent['completed']:
                        raise DTMError('Cannot create a child under a completed task')
                    end = index + 1
                    while end < len(lines):
                        match = TASK_LINE_RE.match(lines[end])
                        if match and len(match.group('indent').expandtabs(4)) <= indent:
                            break
                        end += 1
                    lines.insert(end, ' ' * (indent + 2) + '- [ ] ' + value.strip())
                    text = replace_section(text, heading, '\n'.join(lines))
            elif kind in ('activity', 'decision', 'question', 'blocker'):
                value = operation.get('text')
                if not isinstance(value, str) or not value.strip() or '\n' in value:
                    raise DTMError('Change text must be a non-empty single line')
                heading = {'activity': 'Notes & Activity', 'decision': 'Decisions', 'question': 'Open Questions', 'blocker': 'Blockers'}[kind]
                old_value = operation.get('old_text')
                if old_value is not None:
                    if kind not in ('question', 'blocker') or not isinstance(old_value, str) or not old_value.strip() or '\n' in old_value:
                        raise DTMError('old_text is valid only for question or blocker upserts')
                    existing_lines = section(text, heading).splitlines()
                    old_line = '- ' + old_value.strip()
                    if existing_lines.count(old_line) != 1:
                        raise DTMError('Upsert target is missing or ambiguous')
                    existing_lines.remove(old_line)
                    text = replace_section(text, heading, '\n'.join(existing_lines))
                entry = f'- {local_now().strftime("%H:%M")} — DTM — {value.strip()}' if kind == 'activity' else '- ' + value.strip()
                if kind == 'activity' and handoff_id and not captured:
                    entry += ' ' + marker
                    captured = True
                body = section(text, heading)
                if entry not in body.splitlines():
                    text = replace_section(text, heading, body + '\n' + entry)
            elif kind == 'reference':
                target, description = operation.get('target'), operation.get('text')
                if not isinstance(target, str) or not re.fullmatch(r'(?:projects|work|documents|writing)/[A-Za-z0-9_./-]+', target) or '..' in target.split('/'):
                    raise DTMError('Invalid reference target')
                if not isinstance(description, str) or not description.strip() or '\n' in description:
                    raise DTMError('Reference requires single-line description')
                target = normalise_link_target(target)
                if not (ROOT / target).exists() and not (ROOT / (target + '.md')).is_file():
                    raise DTMError('Reference target does not exist')
                refs = WIKI_LINK_RE.findall(section(text, 'References'))
                if target not in [normalise_link_target(item) for item in refs]:
                    text = replace_section(text, 'References', section(text, 'References') + f'\n- [[{target}]] — {description.strip()}')
                log_targets.append((target, description.strip()))
            elif kind in ('remove-question', 'remove-blocker'):
                value = operation.get('text')
                if not isinstance(value, str) or not value.strip() or '\n' in value:
                    raise DTMError('Removal requires exact single-line text')
                heading = 'Open Questions' if kind == 'remove-question' else 'Blockers'
                lines = section(text, heading).splitlines()
                target = '- ' + value.strip()
                if lines.count(target) != 1:
                    raise DTMError('Removal target is missing or ambiguous')
                lines.remove(target)
                text = replace_section(text, heading, '\n'.join(lines))
            elif kind == 'morning-summary':
                value = operation.get('text')
                if not isinstance(value, str) or not value.strip() or '\n' in value:
                    raise DTMError('Summary must be non-empty and single-line')
                body = section(text, 'Previous Day')
                marker = '<!-- DTM: replace this comment with a concise synthesis of the previous day. -->'
                if marker not in body and morning_summary_present(body) and not operation.get('correct', False):
                    raise DTMError('Summary already set; an explicit correction is required')
                if marker in body:
                    body = body.replace(marker, value.strip())
                elif not morning_summary_present(body):
                    body = body.rstrip() + '\n\n' + value.strip()
                else:
                    first = body.splitlines()[0] if body else ''
                    body = first + '\n\n' + value.strip()
                text = replace_section(text, 'Previous Day', body)
            elif kind == 'focus':
                selections = operation.get('tasks')
                if not isinstance(selections, list) or not all(isinstance(x, str) for x in selections):
                    raise DTMError('Invalid focus change: use {"type":"focus","tasks":["exact top-level task"]}, or "tasks":[] for empty Focus')
                if morning_focus_state(text) != 'unset' and not operation.get('correct', False):
                    raise DTMError('Focus already set; an explicit correction is required')
                eligible = [item['wording'] for item in tasks(text) if item['top_level'] and not item['completed']]
                if len(set(selections)) != len(selections) or any(eligible.count(x) != 1 for x in selections):
                    raise DTMError('Every Focus item must match one unambiguous outstanding top-level task')
                focus_body = '\n'.join(f'{i}. {value}' for i, value in enumerate(selections, 1))
                text = replace_section(text, 'Focus', focus_body or '<!-- DTM: focus intentionally empty -->')
            else:
                raise DTMError(f'Unsupported change type: {kind!r}')
        if handoff_id and not captured:
            raise DTMError('A captured handoff requires an activity entry')
        if log_targets:
            log_text = LOG.read_text(encoding='utf-8') if LOG.exists() else ''
            entries = log_entries_by_date(log_text, day)
            logged_targets = set().union(*(normalised_link_targets(entry) for entry in entries))
            additions = []
            for target, desc in log_targets:
                if target not in logged_targets:
                    additions.append((target, desc))
                    logged_targets.add(target)
            if additions:
                log_text += '\n## [' + day.isoformat() + '] dtm | Operational references\n\n' + '\n'.join(f'- [[{target}]] — {desc}' for target, desc in additions) + '\n'
                if not LOG.exists():
                    LOG.touch()
                atomic_write(LOG, log_text)
        atomic_write(path, text)
    print(json.dumps({'status': 'updated', 'path': str(path.relative_to(ROOT)), 'snapshot': snapshot(text)}))
    return 0


def current_snapshot_note(day: date, expected: str) -> str:
    text = read_note(day)
    if text is None:
        raise DTMError('Daily Note does not exist; open it before making changes')
    if not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise DTMError('Invalid snapshot; copy the snapshot from context')
    if snapshot(text) != expected:
        raise DTMError('Stale snapshot; refresh context and match again')
    return text


def complete_task(day: date, expected: str, wording: str, heading: str | None,
                  ancestors: list[str] | None, activity: str | None) -> int:
    text = current_snapshot_note(day, expected)
    matches = [item for item in tasks(text) if item['wording'] == wording
               and (heading is None or item['section'] == heading)
               and (ancestors is None or item['path'][:-1] == ancestors)]
    if not matches:
        raise DTMError('No exact task match; use context --task to find its exact wording')
    if len(matches) > 1:
        candidates = [{'section': item['section'], 'path': item['path']} for item in matches]
        raise DTMError('Ambiguous task; specify --section and/or --ancestor: ' + json.dumps(candidates, ensure_ascii=False))
    match = matches[0]
    if match['completed']:
        print(json.dumps({'task': 'already-complete', 'section': match['section'], 'path': match['path']}))
        return 0
    changes = [{'type': 'complete-task', 'section': match['section'], 'path': match['path']}]
    if activity is not None:
        changes.append({'type': 'activity', 'text': activity})
    return apply_changes(day, {'snapshot': expected, 'changes': changes})


def prepare_morning(day: date, expected: str, summary: str | None,
                    focus: list[str] | None) -> int:
    if summary is not None and (not summary.strip() or '\n' in summary):
        raise DTMError('Invalid morning summary: use a non-empty single line')
    text = current_snapshot_note(day, expected)
    previous_body = section(text, 'Previous Day')
    marker = '<!-- DTM: replace this comment with a concise synthesis of the previous day. -->'
    summary_pending = note_exists(day - timedelta(days=1)) and (marker in previous_body or not morning_summary_present(previous_body))
    changes = []
    if summary is not None and summary_pending:
        changes.append({'type': 'morning-summary', 'text': summary})
    if focus is not None and morning_focus_state(text) == 'unset':
        changes.append({'type': 'focus', 'tasks': focus})
    if not changes:
        print(json.dumps({'morning': 'unchanged', 'snapshot': expected}))
        return 0
    return apply_changes(day, {'snapshot': expected, 'changes': changes})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("open", "close", "rollover"):
        command_parser = sub.add_parser(command)
        command_parser.add_argument("--date", type=parse_date, default=None)
    activity_parser = sub.add_parser("activity")
    activity_parser.add_argument("--date", type=parse_date, default=None)
    activity_parser.add_argument("--actor", default="DTM")
    activity_parser.add_argument("--time", dest="timestamp")
    activity_parser.add_argument("message")
    context_parser = sub.add_parser('context')
    context_parser.add_argument('--date', type=parse_date, default=None)
    context_parser.add_argument('--section', action='append', default=[])
    context_parser.add_argument('--task')
    context_parser.add_argument('--previous', action='store_true')
    context_parser.add_argument('--limit', type=int, default=10)
    context_parser.add_argument('--offset', type=int, default=0)
    apply_parser = sub.add_parser('apply')
    apply_parser.add_argument('--date', type=parse_date, default=None)
    apply_parser.add_argument('--patch', type=Path, required=True)
    complete_parser = sub.add_parser('complete', help='complete one exact task', formatter_class=argparse.RawDescriptionHelpFormatter,
        description='Complete an exact task using the context snapshot.',
        epilog='Example: python3 tools/dtm.py complete --date 2030-01-02 --snapshot SNAPSHOT --task "Review plan"')
    complete_parser.add_argument('--date', type=parse_date, default=None)
    complete_parser.add_argument('--snapshot', required=True)
    complete_parser.add_argument('--task', required=True, help='exact task wording from context')
    complete_parser.add_argument('--section', choices=list(AREA_SECTION.values()))
    complete_parser.add_argument('--ancestor', action='append', help='exact ancestor wording, root first; repeat as needed')
    complete_parser.add_argument('--activity', help='optional activity recorded in the same write')
    morning_parser = sub.add_parser('morning', help='record pending morning preparation', formatter_class=argparse.RawDescriptionHelpFormatter,
        description='Set only pending morning summary and/or Focus using the context snapshot.',
        epilog='Example: python3 tools/dtm.py morning --date 2030-01-02 --snapshot SNAPSHOT --summary "Reviewed yesterday." --empty-focus')
    morning_parser.add_argument('--date', type=parse_date, default=None)
    morning_parser.add_argument('--snapshot', required=True)
    morning_parser.add_argument('--summary', help='evidence-based recap')
    focus_group = morning_parser.add_mutually_exclusive_group()
    focus_group.add_argument('--focus', action='append', help='exact top-level task wording; repeat for more')
    focus_group.add_argument('--empty-focus', action='store_true', help='explicitly leave Focus empty')
    handoff_parser = sub.add_parser('handoff-status', help='check whether a handoff ID was captured')
    handoff_parser.add_argument('handoff_id')
    lint_parser = sub.add_parser("lint")
    lint_parser.add_argument("--date", type=parse_date)
    sub.add_parser("status")
    args = parser.parse_args()
    try:
        if args.command in ('open', 'close', 'rollover', 'activity', 'context', 'apply', 'complete', 'morning') and args.date is None:
            args.date = local_now().date()
        if args.command == "open":
            with write_guard():
                open_day(args.date)
            return 0
        if args.command == "close":
            with write_guard():
                close_day(args.date)
            return 0
        if args.command == "rollover":
            with write_guard():
                return rollover(args.date)
        if args.command == "activity":
            with write_guard():
                append_activity(args.date, args.actor, args.message, args.timestamp)
            return 0
        if args.command == 'context':
            return context(args.date, args.section, args.task, args.previous, args.limit, args.offset)
        if args.command == 'handoff-status':
            print(json.dumps({'handoff': 'already-captured' if handoff_captured(args.handoff_id) else 'not-captured'}))
            return 0
        if args.command == 'apply':
            try:
                payload = json.loads(args.patch.read_text(encoding='utf-8'))
            except (OSError, json.JSONDecodeError) as exc:
                raise DTMError(f'Invalid patch JSON: {exc}; expected {{"snapshot":"...","changes":[...]}}') from exc
            if not isinstance(payload, dict):
                raise DTMError('Patch must be a JSON object')
            return apply_changes(args.date, payload)
        if args.command == 'complete':
            return complete_task(args.date, args.snapshot, args.task, args.section, args.ancestor, args.activity)
        if args.command == 'morning':
            if args.summary is None and args.focus is None and not args.empty_focus:
                raise DTMError('Morning requires --summary, --focus or --empty-focus')
            return prepare_morning(args.date, args.snapshot, args.summary, [] if args.empty_focus else args.focus)
        if args.command == "lint":
            return lint(args.date)
        return status()
    except DTMError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
