import json
import shutil
from pathlib import Path

from harness.contracts import atomic_text
# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.proposals import Proposal, parse_proposal, write_candidate_record


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    if isinstance(max_cards, bool) or not isinstance(max_cards, int) or max_cards < 0:
        raise ValueError("max_cards phải là số nguyên >= 0")

    for cluster in clusters:
        if not isinstance(cluster, dict) or cluster.get("split") != "dev":
            raise ValueError("Chỉ chấp nhận cụm lỗi từ split='dev'")

    limit = min(3, max_cards)
    cards: list[dict] = []
    for cluster in clusters[:limit]:
        events: list[dict] = []
        for ev_wrap in cluster.get("evidence") or []:
            if not isinstance(ev_wrap, dict):
                continue
            if ev_wrap.get("split") not in (None, "dev"):
                raise ValueError("Evidence phải thuộc split='dev'")
            ev = ev_wrap.get("event")
            if isinstance(ev, dict):
                events.append({
                    "suite": ev.get("suite"),
                    "passed": ev.get("passed"),
                    "attempt": ev.get("attempt"),
                    "failed_tags": ev.get("failed_tags"),
                })
        cards.append({
            "key": cluster.get("key", ""),
            "count": len(cluster.get("task_ids") or []),
            "events": events,
        })

    cfg_dir = Path(config_dir)
    config: dict[str, str] = {}
    for rel_path in sorted(p.relative_to(cfg_dir).as_posix() for p in cfg_dir.rglob("*") if p.is_file()):
        if rel_path == "system_prompt.md" or rel_path == "memory.jsonl" or (
            rel_path.startswith("skills/") and rel_path.endswith(".md")
        ):
            config[rel_path] = (cfg_dir / rel_path).read_text(encoding="utf-8")

    payload = json.dumps({"split": "dev", "cards": cards, "config": config}, ensure_ascii=False)
    return [
        {"role": "system", "content": "Propose one focused configuration change based only on dev failure cards."},
        {"role": "user", "content": payload},
    ]


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    base_dir = Path(base_dir)
    out_dir = Path(out_dir)
    if out_dir.exists():
        raise ValueError(f"Thư mục ứng viên đã tồn tại: {out_dir}")
    if not isinstance(proposal.content, str) or not proposal.content.strip():
        raise ValueError("Nội dung thay đổi không được rỗng")

    shutil.copytree(base_dir, out_dir)
    target_path = out_dir / proposal.target_file

    if proposal.change_type == "edit_prompt":
        before = target_path.read_text(encoding="utf-8") if target_path.is_file() else ""
        after = proposal.content
        if after.replace("\r\n", "\n") == before.replace("\r\n", "\n"):
            raise ValueError("Thay đổi prompt không có khác biệt")
    elif proposal.change_type == "add_skill":
        if target_path.exists():
            raise ValueError(f"Skill đã tồn tại: {proposal.target_file}")
        before = ""
        after = proposal.content
    elif proposal.change_type == "add_memory":
        before = target_path.read_text(encoding="utf-8") if target_path.is_file() else ""
        addition = proposal.content.strip() + "\n"
        prefix = before if (not before or before.endswith("\n")) else before + "\n"
        after = prefix + addition
    else:
        raise ValueError(f"change_type không hợp lệ: {proposal.change_type}")

    atomic_text(target_path, after)
    write_candidate_record(out_dir, proposal, before, after)
    return out_dir
