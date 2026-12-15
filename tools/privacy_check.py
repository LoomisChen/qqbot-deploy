#!/usr/bin/env python3
"""提交前的隐私/密钥自检。

用法：
  python tools/privacy_check.py              # 检查已暂存的文件（默认）
  python tools/privacy_check.py --all        # 检查所有已跟踪文件
  python tools/privacy_check.py --path a.py  # 检查指定文件

退出码：0 = 干净，1 = 发现问题。
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 本机私人词表（不入库）：.git/info/privacy_denylist.txt，每行一个词。
DENYLIST_FILE = os.path.join(ROOT, ".git", "info", "privacy_denylist.txt")


def load_denylist() -> list[str]:
    try:
        with open(DENYLIST_FILE, encoding="utf-8") as fh:
            return [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]
    except OSError:
        return []


DENYLIST = load_denylist()

SAFE_NUMBERS = {f"1000000{i:02d}" for i in range(1, 21)} | {
    "123456789",      # 示例群号
    "1073741824",     # 1 GiB 字节数
    "4294967295",     # uint32 上限
    "1234567890",     # 常见占位
    "111222333", "222333444", "333444555", "444555666",   # 测试用例里的假群号
}
SAFE_SUBSTRINGS = ("not-configured", "sk-test", "sk-xxxxxxxx", "在这里填", "your-key",
                   "placeholder", "example")

PATTERNS = [
    ("API_KEY", re.compile(r"sk-[A-Za-z0-9][A-Za-z0-9._\-]{20,}")),
    ("ALIYUN_AK", re.compile(r"LTAI[0-9A-Za-z]{10,}")),
    ("PRIVATE_KEY", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("GITHUB_TOKEN", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("INSTANCE_ID", re.compile(r"\bi-bp[0-9a-z]{8,}")),
    ("INSTANCE_HOST", re.compile(r"\biZbp[0-9a-z]{8,}")),
    ("PUBLIC_IP", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("WIN_USER_PATH", re.compile(r"[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}[A-Za-z0-9._\-]+")),
    ("PHONE", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("LONG_NUMBER", re.compile(r"(?<![0-9A-Za-z])\d{8,11}(?![0-9A-Za-z])")),
]

PRIVATE_IP = re.compile(
    r"^(?:0\.0\.0\.0|127\.|10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.|169\.254\.|"
    r"198\.51\.100\.|203\.0\.113\.|255\.255\.|224\.|240\.)")

SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".gz", ".tgz", ".xlsx",
            ".docx", ".pptx", ".ico", ".woff", ".woff2", ".ttf", ".bin"}
SKIP_FILES = {"LICENSE"}


def git_exe() -> str:
    env = os.environ.get("GIT_EXE")
    if env and os.path.isfile(env):
        return env
    local = os.path.join(ROOT, ".tools", "mingit", "cmd", "git.exe")
    if os.path.isfile(local):
        return local
    return "git"


def git(*args: str) -> str:
    try:
        out = subprocess.run([git_exe(), "-C", ROOT] + list(args), capture_output=True,
                             text=True, encoding="utf-8").stdout
    except FileNotFoundError:
        print("找不到 git（可设环境变量 GIT_EXE 指向 git.exe）", file=sys.stderr)
        return ""
    return out


def staged_files() -> list[str]:
    out = git("diff", "--cached", "--name-only", "--diff-filter=ACM")
    return [p for p in out.splitlines() if p.strip()]


def tracked_files() -> list[str]:
    return [p for p in git("ls-files").splitlines() if p.strip()]


def is_timestamp(num: str) -> bool:
    """10 位秒级 / 13 位毫秒级时间戳（2020-2033）不算隐私号码。

    范围故意收窄到 1.6e9~2.0e9：QQ 号常见段（如 2.39e9）不会被误放行。
    """
    try:
        v = int(num)
    except ValueError:
        return False
    if len(num) == 10:
        return 1_600_000_000 <= v <= 2_000_000_000
    if len(num) == 13:
        return 1_600_000_000_000 <= v <= 2_000_000_000_000
    return False


def is_date_like(num: str) -> bool:
    """YYYYMMDD 形式的日期（如备份文件 20261213）不是 QQ 号。"""
    if len(num) != 8 or not num.isdigit():
        return False
    y, m, d = int(num[:4]), int(num[4:6]), int(num[6:8])
    return 1990 <= y <= 2035 and 1 <= m <= 12 and 1 <= d <= 31


def check_gitignore(path: str, lines: list[str]) -> list[tuple[int, str]]:
    """`.gitignore` 是非注释行里的非 ASCII 模式 = 私人目录名，会泄露本地信息。"""
    if os.path.basename(path) != ".gitignore":
        return []
    problems = []
    for no, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if any(ord(ch) > 127 for ch in stripped):
            problems.append((no, f"GITIGNORE_PRIVATE_PATH: {stripped[:60]}"))
    return problems


def scan_line(line: str, path: str) -> list[str]:
    problems = []
    for term in DENYLIST:
        if term in line:
            problems.append(f"PRIVACY_TERM: {term}")
    for name, pattern in PATTERNS:
        for m in pattern.finditer(line):
            text = m.group(0)
            if name == "API_KEY" and any(s in text for s in SAFE_SUBSTRINGS):
                continue
            if name == "PUBLIC_IP":
                if PRIVATE_IP.match(text):
                    continue
                parts = text.split(".")
                if len(parts) != 4 or any(int(p) > 255 for p in parts):
                    continue
            if name == "INSTANCE_ID" and text.startswith("i-xxxx"):
                continue
            if name == "INSTANCE_HOST" and text.startswith("iZxxx"):
                continue
            if name == "LONG_NUMBER":
                if text in SAFE_NUMBERS or is_timestamp(text) or is_date_like(text):
                    continue
                # URL / 文档里的文章编号不是隐私号
                if "http://" in line or "https://" in line:
                    continue
                if path.endswith((".lock", ".min.js", "package-lock.json")):
                    continue
            problems.append(f"{name}: {text[:60]}")
    return problems


def read_lines(rel: str) -> list[str] | None:
    """优先读 git 索引里的内容（即真正要被提交的版本），读不到再退回工作区文件。"""
    try:
        out = subprocess.run([git_exe(), "-C", ROOT, "show", f":{rel}"],
                             capture_output=True)
        if out.returncode == 0:
            return out.stdout.decode("utf-8", "replace").splitlines(keepends=True)
    except FileNotFoundError:
        pass
    full = os.path.join(ROOT, rel)
    try:
        with open(full, encoding="utf-8") as fh:
            return fh.readlines()
    except (UnicodeDecodeError, OSError):
        return None


def check(paths: list[str]) -> int:
    findings = 0
    for rel in paths:
        if rel in SKIP_FILES or os.path.splitext(rel)[1].lower() in SKIP_EXT:
            continue
        lines = read_lines(rel)
        if lines is None:
            continue
        for no, line in enumerate(lines, 1):
            for problem in scan_line(line, rel):
                findings += 1
                print(f"{rel}:{no}: [{problem}] {line.strip()[:100]}")
        for no, problem in check_gitignore(rel, lines):
            findings += 1
            print(f"{rel}:{no}: [{problem}] {lines[no - 1].strip()[:100]}")
    if findings:
        print(f"\n❌ 发现 {findings} 处可疑内容，已阻止提交。")
        print("   确属误报时：改掉它，或在该文件里加注释说明（如 # privacy-ok）。")
        return 1
    print(f"✅ 隐私检查通过（{len(paths)} 个文件）")
    return 0


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="检查所有已跟踪文件")
    ap.add_argument("--path", action="append", default=[], help="检查指定文件")
    args = ap.parse_args()

    if args.path:
        targets = args.path
    elif args.all:
        targets = tracked_files()
    else:
        targets = staged_files()

    if not targets:
        print("没有待检查的文件（暂存区为空）")
        return 0
    return check(targets)


if __name__ == "__main__":
    sys.exit(main())
