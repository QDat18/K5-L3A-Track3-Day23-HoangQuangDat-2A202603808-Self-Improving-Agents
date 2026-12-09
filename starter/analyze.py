import json
from dataclasses import dataclass
from pathlib import Path


class SplitError(ValueError):
    pass


@dataclass
class Cluster:
    key: str
    task_ids: list[str]
    evidence: list[dict]
    hypothesis: str = ""
    split: str = "dev"


def load_dev_trace(path: str) -> list[dict]:
    """Đọc tệp UTF-8 JSONL tại path, trả danh sách object theo thứ tự tệp.

    Bỏ dòng trắng, tệp rỗng cho danh sách rỗng. Một dòng thiếu split hoặc
    có split khác dev làm hỏng cả lượt đọc và gây SplitError. Tệp thiếu gây
    OSError, JSON lỗi gây ValueError. Ví dụ 2 dòng dev và 1 dòng trắng cho 2 row.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Tác vụ và trace.
    """
    rows: list[dict] = []
    text = Path(path).read_text(encoding="utf-8")
    for line in text.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError("Mỗi dòng trace phải là JSON object")
        if row.get("split") != "dev":
            raise SplitError(f"Chỉ nhận split='dev', nhận: {row.get('split')!r}")
        rows.append(row)
    return rows


def cluster_failures(rows: list[dict], min_size: int = 3) -> list[Cluster]:
    """Nhận trace dev và kích thước cụm tối thiểu, trả các Cluster tất định.

    Cụm dùng khóa family:tag đầu tiên, chỉ gồm tác vụ trượt, tính task_id
    duy nhất. Evidence lưu tối thiểu 2 event test_result thật dưới dạng
    {task_id, split, event}. hypothesis ban đầu rỗng. Loại cụm nhỏ hoặc
    thiếu evidence. Từ chối split khác dev bằng SplitError và min_size < 1
    bằng ValueError. Ví dụ 3 tác vụ cùng họ và tag đủ evidence tạo 1 cụm
    với min_size=3, còn 2 tác vụ tạo 0 cụm.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Hàm học viên.
    """
    if isinstance(min_size, bool) or not isinstance(min_size, int) or min_size < 1:
        raise ValueError("min_size phải là số nguyên >= 1")
    for row in rows:
        if not isinstance(row, dict) or row.get("split") != "dev":
            raise SplitError(f"Chỉ nhận split='dev', nhận: {row.get('split') if isinstance(row, dict) else type(row)}")

    grouped: dict[str, dict[str, list[dict]]] = {}
    for row in rows:
        if row.get("passed"):
            continue
        tags = row.get("failed_tags") or []
        if not tags:
            continue
        family = row.get("family", "")
        task_id = row.get("task_id", "")
        if not family or not task_id:
            continue
        key = f"{family}:{tags[0]}"
        bucket = grouped.setdefault(key, {})
        events = [ev for ev in (row.get("events") or []) if isinstance(ev, dict) and ev.get("type") == "test_result"]
        if task_id not in bucket:
            bucket[task_id] = events

    clusters: list[Cluster] = []
    for key in sorted(grouped):
        task_map = grouped[key]
        task_ids = sorted(task_map)
        if len(task_ids) < min_size:
            continue
        evidence: list[dict] = []
        for task_id in task_ids:
            for ev in task_map[task_id]:
                evidence.append({"task_id": task_id, "split": "dev", "event": ev})
        if len(evidence) < 2:
            continue
        clusters.append(Cluster(key=key, task_ids=task_ids, evidence=evidence, hypothesis="", split="dev"))

    clusters.sort(key=lambda item: (-len(item.task_ids), item.key))
    return clusters
