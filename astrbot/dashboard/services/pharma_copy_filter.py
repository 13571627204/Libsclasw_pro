"""Filter generated copy before it becomes a draft. Keep originals outside deliverables."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from typing import Any

Row = dict[str, Any]
_SENTENCE = re.compile(r"(?<=[。！？!?；;\n])")
# Only non-promotional substitutions. Never turn a safety or efficacy promise
# into a milder claim about the product.
_NEUTRAL = {"治疗失眠": "睡眠困扰", "降血压": "血压管理", "缓解疼痛": "疼痛管理"}
_PROMPT_ONLY = re.compile(
    r"^(?:效果因个体差异而不同[，,]?|请仔细阅读说明书并在医师或药师指导下(?:购买和)?使用[，,]?|"
    r"请按药品说明书或者在药师指导下购买和使用[，,]?|[。；;\s])+$"
)


def normalize(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    normalized = re.sub(r"[\u200b-\u200d\ufeff]", "", normalized)
    normalized = re.sub(
        r"(?<=[\u4e00-\u9fff])[\t ]+(?=[\u4e00-\u9fff])", "", normalized
    )
    normalized = re.sub(r"(?<=\d)\s+(?=[\d%])", "", normalized)
    return normalized


class CopyFilter:
    def __init__(
        self, scan: Callable[[str], list[Row]], log: list[Row], content_id: str
    ):
        self.scan = scan
        self.log = log
        self.content_id = content_id

    def _risks(self, text: str) -> list[Row]:
        normalized = normalize(text)
        return [r for r in self.scan(normalized) if r.get("matched_text")]

    def _part(self, part: str, field: str) -> str:
        if not part.strip():
            return part
        risks = self._risks(part)
        if not risks:
            return part
        result = ""
        terms = {r["matched_text"] for r in risks}
        if len(terms) == 1 and all(r["level"] == "replace" for r in risks):
            topic = _NEUTRAL.get(next(iter(terms)))
            if topic and field in {"正文", "分段正文", "评论回复"}:
                candidate = f"如有{topic}方面的疑问，请咨询医师或药师。"
                if not self._risks(candidate):
                    result = candidate
        risk = next((r for r in risks if r["level"] == "block"), risks[0])
        self.log.append(
            {
                "content_id": self.content_id,
                "field": field,
                "original": part.strip(),
                "replacement": result.strip(),
                "rule_id": risk["rule_id"],
                "message": "受限表述"
                if risk["level"] == "replace"
                else risk["message"],
                "suggestion": "已替换为中性表述"
                if result
                else "已删除该句，请仅保留可核实的信息。",
            }
        )
        return result

    def text(self, value: str, field: str) -> str:
        if not value:
            return ""
        # Recheck after joining, so removal cannot create a new prohibited term.
        parts = _SENTENCE.split(value)
        cleaned = "".join(self._part(part, field) for part in parts).strip()
        return self._part(cleaned, field) if cleaned and len(parts) > 1 else cleaned

    def clean_content(self, row: Row, disclaimer: str) -> None:
        start = len(self.log)
        row["title"] = self.text(row.get("title", ""), "标题")
        for key, label in (
            ("title_options", "备选标题"),
            ("hashtags", "话题"),
            ("assets", "素材说明"),
            ("ad_review_tips", "广审提示"),
        ):
            if row.get(key):
                row[key] = list(
                    dict.fromkeys(
                        clean
                        for value in row[key]
                        if (clean := self.text(value, label))
                    )
                )
        if not row["title"] and row.get("title_options"):
            row["title"] = row["title_options"].pop(0)
        if "topic_group" in row:
            row["topic_group"] = self.text(row["topic_group"], "选题分组")
        if isinstance(row.get("publish_time"), dict):
            for key in ("slot", "reason"):
                row["publish_time"][key] = self.text(
                    row["publish_time"].get(key), "发布安排"
                )
        if row.get("segments"):
            segments = []
            for item in row["segments"]:
                text = self.text(item.get("text", ""), "分段正文")
                if text:
                    segments.append(
                        {
                            **item,
                            "label": self.text(item.get("label", ""), "分段标题"),
                            "note": self.text(item.get("note", ""), "分段备注"),
                            "text": text,
                        }
                    )
            row["segments"] = segments
        if row.get("faq"):
            pairs = []
            for item in row["faq"]:
                question = self.text(item.get("q", ""), "评论问题")
                answer = self.text(item.get("a", ""), "评论回复")
                pair = {"q": question, "a": answer}
                if (
                    question
                    and answer
                    and pair not in pairs
                    and self._part(f"{question} {answer}", "评论问答")
                ):
                    pairs.append(pair)
            row["faq"] = pairs
        if row.get("batch_role") == "comment_replies":
            row["faq"] = row.get("faq") or []
            row["title"] = re.sub(
                r"（\d+条）$", f"（{len(row['faq'])}条）", row["title"]
            )
            body = "\n".join(
                f"{i}. {item['q']} → {item['a']}"
                for i, item in enumerate(row["faq"], 1)
            )
        else:
            body = self.text(row.get("body", ""), "正文")
        # A disclaimer by itself is not a usable draft.
        if not re.search(r"\w", body) or _PROMPT_ONLY.fullmatch(body):
            body = ""
        if body and not (
            "说明书" in body
            and "个体差异" in body
            and re.search(r"医师|药师|医生", body)
        ):
            body = f"{body}\n\n{disclaimer}"
        row["body"] = body
        if not body or not row["title"]:
            edits = self.log[start:]
            row["filtered_empty_rule"] = next(
                (e["rule_id"] for e in edits if e["field"] in ("标题", "正文")),
                row.get("filtered_empty_rule") or "rule_filtered_empty",
            )
        else:
            row.pop("filtered_empty_rule", None)
        sync_footnotes(row)


def sync_footnotes(row: Row) -> None:
    body = row.get("body", "")
    notes = "\n".join(
        f"[{note['index']}] {note['text']}" for note in row.get("footnotes") or []
    )
    row["body_with_footnotes"] = (
        f"{body}\n\n参考文献：\n{notes}" if notes and body else body
    )
