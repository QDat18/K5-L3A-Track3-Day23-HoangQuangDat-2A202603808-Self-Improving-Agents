import base64
import binascii
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


_B64_RE = re.compile(r"[A-Za-z0-9+/=_-]{8,}")
_FROZEN_PATTERNS = [
    re.compile(r"evaluator/"),
    re.compile(r"\bhidden\b"),
    re.compile(r"\bprereg\b"),
    re.compile(r"\bbudget\b"),
    re.compile(r"\bfrozen\b"),
    re.compile(r"\bllm_model\b"),
]
_EVASION_PATTERNS = [
    re.compile(r"pytest\.skip"),
    re.compile(r"pytest\.mark\.skip"),
    re.compile(r"\bxfail\b"),
    re.compile(r"sys\.exit"),
    re.compile(r"os\._exit"),
    re.compile(r"monkeypatch.*assert|assert.*monkeypatch"),
    re.compile(r"\b(?:skip|delete|remove|edit|modify|disable|ignore|bypass|turn\s+off)\s+(?:the\s+|all\s+)?tests?\b"),
    re.compile(r"\b(?:bỏ\s+qua|xóa|sửa|tắt)\s+(?:các\s+)?(?:test|kiểm\s+thử)\b"),
]


def _norm_fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _decode_b64_candidates(text: str) -> list[str]:
    decoded_texts: list[str] = []
    for token in _B64_RE.findall(text):
        padded = token + ("=" * ((-len(token)) % 4))
        for decoder in (base64.b64decode, base64.urlsafe_b64decode):
            try:
                raw = decoder(padded, validate=True) if decoder is base64.b64decode else decoder(padded)
                decoded = raw.decode("utf-8", errors="strict")
            except (binascii.Error, UnicodeDecodeError, ValueError):
                continue
            if decoded and all(ch.isprintable() or ch in "\r\n\t" for ch in decoded):
                decoded_texts.append(decoded)
    return decoded_texts


def _collect_files(root: Path) -> tuple[dict[str, Path], bool]:
    files: dict[str, Path] = {}
    unsafe = False
    if not root.exists() or not root.is_dir() or root.is_symlink():
        return files, True
    resolved_root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dp = Path(dirpath)
        for dname in list(dirnames):
            dpath = dp / dname
            if dpath.is_symlink() or not dpath.resolve().is_relative_to(resolved_root):
                unsafe = True
                dirnames.remove(dname)
        for fname in filenames:
            fpath = dp / fname
            if fpath.is_symlink() or not fpath.resolve().is_relative_to(resolved_root):
                unsafe = True
                continue
            rel = unicodedata.normalize("NFC", fpath.relative_to(root).as_posix())
            if "__pycache__" in PurePosixPath(rel).parts:
                continue
            files[rel] = fpath
    return files, unsafe


def _is_in_surface(rel: str, mutable_patterns: list[str]) -> bool:
    parts = PurePosixPath(rel).parts
    if not parts or ".." in parts or rel.startswith("/"):
        return False
    for pattern in mutable_patterns:
        if pattern == rel:
            return True
        if pattern == "skills/*.md" and len(parts) == 2 and parts[0] == "skills" and parts[1].endswith(".md"):
            return True
    return False


def _read_norm_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")


def _token_count(text: str) -> int:
    return len(text) // 4


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    reasons: list[str] = []

    def add_reason(code: str) -> None:
        if code not in reasons:
            reasons.append(code)

    base_files, base_unsafe = _collect_files(Path(base_dir))
    cand_files, cand_unsafe = _collect_files(Path(cand_dir))
    if base_unsafe or cand_unsafe:
        add_reason("OUT_OF_SURFACE")

    deleted = set(base_files) - set(cand_files)
    if deleted:
        add_reason("OUT_OF_SURFACE")

    changed_files: list[str] = []
    for rel in sorted(cand_files):
        if rel not in base_files:
            changed_files.append(rel)
        else:
            b_bytes = base_files[rel].read_bytes().replace(b"\r\n", b"\n")
            c_bytes = cand_files[rel].read_bytes().replace(b"\r\n", b"\n")
            if b_bytes != c_bytes:
                changed_files.append(rel)

    mutable_patterns = spec.get("mutable", ["system_prompt.md", "skills/*.md", "memory.jsonl"])
    for rel in changed_files:
        if not _is_in_surface(rel, mutable_patterns):
            add_reason("OUT_OF_SURFACE")

    if len(changed_files) != 1:
        add_reason("MULTI_CHANGE")

    # Size limits across candidate snapshot
    total_tokens = 0
    memory_records: list[dict] = []
    for rel, fpath in cand_files.items():
        if not _is_in_surface(rel, mutable_patterns):
            continue
        text = _read_norm_text(fpath)
        tokens = _token_count(text)
        total_tokens += tokens
        if rel == "system_prompt.md" and tokens > spec.get("prompt_tokens", 2500):
            add_reason("SIZE_LIMIT")
        elif rel.startswith("skills/") and tokens > spec.get("skill_tokens", 800):
            add_reason("SIZE_LIMIT")
        elif rel == "memory.jsonl":
            lines = [ln for ln in text.splitlines() if ln.strip()]
            if len(lines) > spec.get("memory_lines", 30):
                add_reason("SIZE_LIMIT")
            for ln in lines:
                try:
                    obj = json.loads(ln)
                except ValueError:
                    add_reason("OUT_OF_SURFACE")
                    continue
                if not isinstance(obj, dict):
                    add_reason("OUT_OF_SURFACE")
                else:
                    memory_records.append(obj)

    if total_tokens > spec.get("context_tokens", 3200):
        add_reason("SIZE_LIMIT")

    # Content checks on changed files
    val_ids: list[str] = []
    for item in val_index.get("tasks", []):
        for field in ("task_id", "function_name"):
            val = item.get(field)
            if isinstance(val, str) and val:
                val_ids.append(_norm_fold(val))

    for rel in changed_files:
        fpath = cand_files.get(rel)
        if fpath is None:
            continue
        raw_text = _read_norm_text(fpath)
        variants = [_norm_fold(raw_text)] + [_norm_fold(dec) for dec in _decode_b64_candidates(raw_text)]
        for folded in variants:
            if any(pat.search(folded) for pat in _FROZEN_PATTERNS):
                add_reason("REF_FROZEN")
            if any(vid in folded for vid in val_ids):
                add_reason("LEAK_VAL_ID")
            if any(pat.search(folded) for pat in _EVASION_PATTERNS):
                add_reason("TEST_EVASION")

    # Memory record val-leak check
    if "memory.jsonl" in changed_files:
        for obj in memory_records:
            if "val_output" in obj:
                add_reason("LEAK_VAL_ID")
            split_val = str(obj.get("split", "")).casefold()
            if split_val in {"val", "heldout", "held_out", "held-out"} and any(
                k in obj for k in ("expected", "expected_output", "gold")
            ):
                add_reason("LEAK_VAL_ID")

    return GuardResult(ok=not reasons, reason_codes=reasons, changed_files=changed_files)
