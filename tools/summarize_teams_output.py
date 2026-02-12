"""Summarize Teams export JSON by date and conversation.

Input format: a JSON array of message-like objects produced by ms_teams_parser.exe.

Outputs:
- Markdown report grouped by date -> conversation.
- JSON summary with the same structure (useful for further analysis).

This intentionally does not attempt to resolve conversationId -> Team/Channel names
because that metadata is not present in teams_output.json.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True)
class Message:
    created: datetime
    date_key: str  # YYYY-MM-DD
    time_key: str  # HH:MM:SS
    conversation_id: str
    creator: str
    is_from_me: bool
    content: str
    mentions: tuple[str, ...]
    subject: str
    title: str


_ISO_Z_RE = re.compile(r"Z$")


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, (int, float)):
        # Some timestamps are ms since epoch in string/float fields; keep best-effort.
        try:
            return datetime.fromtimestamp(float(value) / 1000.0, tz=timezone.utc)
        except Exception:
            return None
    if not isinstance(value, str):
        return None

    text = value.strip()
    # Normalize common ISO variants.
    text = _ISO_Z_RE.sub("+00:00", text)
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            # Treat naive times as local-ish; keep naive to avoid wrong tz math.
            return dt
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _safe_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _extract_mentions(properties: Any) -> tuple[str, ...]:
    if not isinstance(properties, dict):
        return tuple()
    mentions = properties.get("mentions")
    if not isinstance(mentions, list):
        return tuple()

    names: list[str] = []
    for m in mentions:
        if not isinstance(m, dict):
            continue
        name = _safe_str(m.get("displayName")).strip()
        if name:
            names.append(name)
    return tuple(names)


def _normalize_content(text: str) -> str:
    # Keep newlines but normalize Windows line endings and strip trailing whitespace.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Avoid runaway whitespace at ends.
    return "\n".join(line.rstrip() for line in text.split("\n")).strip()


def _load_messages(items: Iterable[dict[str, Any]]) -> list[Message]:
    out: list[Message] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("record_type") not in (None, "message"):
            continue

        created = _parse_dt(item.get("createdTime"))
        if created is None:
            # Fall back to other timestamp-ish fields.
            created = (
                _parse_dt(item.get("version"))
                or _parse_dt(item.get("clientArrivalTime"))
                or _parse_dt(item.get("originalArrivalTime"))
            )
        if created is None:
            continue

        if created.tzinfo is not None:
            # Keep a stable date/time in UTC.
            created_utc = created.astimezone(timezone.utc)
            date_key = created_utc.date().isoformat()
            time_key = created_utc.time().replace(microsecond=0).isoformat()
        else:
            date_key = created.date().isoformat()
            time_key = created.time().replace(microsecond=0).isoformat()

        properties = item.get("properties")
        content = _normalize_content(_safe_str(item.get("content")))

        out.append(
            Message(
                created=created,
                date_key=date_key,
                time_key=time_key,
                conversation_id=_safe_str(item.get("conversationId")),
                creator=_safe_str(item.get("creator")),
                is_from_me=bool(item.get("isFromMe")),
                content=content,
                mentions=_extract_mentions(properties),
                subject=_safe_str(properties.get("subject") if isinstance(properties, dict) else ""),
                title=_safe_str(properties.get("title") if isinstance(properties, dict) else ""),
            )
        )

    out.sort(key=lambda m: (m.date_key, m.time_key, m.conversation_id))
    return out


def _conversation_label(messages: list[Message]) -> str:
    conv_id = messages[0].conversation_id if messages else ""

    def _clean(s: str) -> str:
        return re.sub(r"\s+", " ", s).strip()

    titles = [_clean(m.title) for m in messages if _clean(m.title)]
    subjects = [_clean(m.subject) for m in messages if _clean(m.subject)]
    best = ""
    if titles:
        best = Counter(titles).most_common(1)[0][0]
    elif subjects:
        best = Counter(subjects).most_common(1)[0][0]

    # Participants approximation: creators + mention displayNames.
    mention_names: list[str] = []
    for m in messages:
        mention_names.extend(list(m.mentions))
    top_mentions = [name for name, _ in Counter(mention_names).most_common(3)]

    kind = "Meeting" if conv_id.startswith("19:meeting_") else "Chat"

    if best:
        base = best
    elif top_mentions:
        base = f"{kind} ({', '.join(top_mentions)})"
    else:
        # Shorten conversation id for readability.
        short = conv_id
        if len(short) > 44:
            short = short[:44] + "…"
        base = f"{kind} ({short})" if short else kind

    return base


def _sender_label(m: Message) -> str:
    if m.is_from_me:
        return "Me"
    # If creator is an MRI (8:orgid:...), keep it but shorten.
    creator = m.creator.strip()
    if len(creator) > 32:
        creator = creator[:32] + "…"
    return creator or "Unknown"


def build_summary(messages: list[Message]) -> dict[str, Any]:
    by_date: dict[str, dict[str, list[Message]]] = defaultdict(lambda: defaultdict(list))
    for m in messages:
        by_date[m.date_key][m.conversation_id].append(m)

    # Sort conversations by first message time in that date.
    summary: dict[str, Any] = {"dates": []}
    for date_key in sorted(by_date.keys()):
        convs = by_date[date_key]
        conv_items = []
        for conv_id, msgs in convs.items():
            msgs_sorted = sorted(msgs, key=lambda x: x.time_key)
            conv_items.append(
                {
                    "conversationId": conv_id,
                    "label": _conversation_label(msgs_sorted),
                    "messageCount": len(msgs_sorted),
                    "participantsApprox": sorted(
                        set([
                            _sender_label(m) for m in msgs_sorted
                        ]
                        + [n for m in msgs_sorted for n in m.mentions])
                    ),
                    "messages": [
                        {
                            "time": m.time_key,
                            "sender": _sender_label(m),
                            "content": m.content,
                            "mentions": list(m.mentions),
                        }
                        for m in msgs_sorted
                    ],
                }
            )
        conv_items.sort(key=lambda c: (c["messages"][0]["time"] if c["messages"] else "", c["conversationId"]))

        summary["dates"].append(
            {
                "date": date_key,
                "conversationCount": len(conv_items),
                "conversations": conv_items,
            }
        )

    return summary


def write_markdown(summary: dict[str, Any], out_path: Path, source_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Teams 内容归纳（按日期 → 会话）")
    lines.append("")
    lines.append(f"来源：{source_path.name}")
    lines.append("")

    for date_block in summary.get("dates", []):
        date_key = date_block.get("date", "")
        lines.append(f"## {date_key}")
        lines.append("")

        for conv in date_block.get("conversations", []):
            label = conv.get("label", "")
            conv_id = conv.get("conversationId", "")
            msg_count = conv.get("messageCount", 0)
            participants = conv.get("participantsApprox", [])

            lines.append(f"### {label}")
            lines.append("")
            lines.append(f"- conversationId: {conv_id}")
            lines.append(f"- messages: {msg_count}")
            if participants:
                lines.append(f"- participants(approx): {', '.join(participants)}")
            lines.append("")

            for m in conv.get("messages", []):
                time_key = m.get("time", "")
                sender = m.get("sender", "")
                content = _normalize_content(_safe_str(m.get("content")))

                lines.append(f"- {time_key} {sender}")
                if content:
                    for cl in content.split("\n"):
                        lines.append(f"  {cl}")
                else:
                    lines.append("  (no content)")
                lines.append("")

        lines.append("")

    out_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Summarize teams_output.json by date and conversation")
    ap.add_argument("--input", type=Path, default=Path(__file__).parent.parent / "teams_output.json")
    ap.add_argument("--out-dir", type=Path, default=Path(__file__).parent.parent / "export")
    ap.add_argument("--md-name", type=str, default="teams_by_date.md")
    ap.add_argument("--json-name", type=str, default="teams_by_date.json")
    args = ap.parse_args()

    data = json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit("Input JSON must be an array")

    messages = _load_messages(data)
    summary = build_summary(messages)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    md_path = args.out_dir / args.md_name
    json_path = args.out_dir / args.json_name

    write_markdown(summary, md_path, args.input)
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Wrote: {md_path}")
    print(f"Wrote: {json_path}")
    print(f"Messages: {len(messages)}")
    print(f"Dates: {len(summary.get('dates', []))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
