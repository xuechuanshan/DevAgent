# -*- coding: utf-8 -*-
"""技能市场：扫描本机已装的 SKILL.md，读 frontmatter，做启停开关。

不复制、不改动原技能文件，只记录「这次会话要不要把它的正文塞进提示词」。
"""
import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(BASE, "data", "state.json")

DEFAULT_ROOTS = [
    os.path.expandvars(r"%LOCALAPPDATA%\Doubao\User Data\Profile 3\.doubao\agent_mode\workspace\.skills"),
    os.path.expandvars(r"%USERPROFILE%\Doubao\skills"),
    os.path.expandvars(r"%USERPROFILE%\.agents\skills"),
    os.path.expanduser(r"~/.doubao/skills"),
    "/usr/local/share/doubao/skills",
]


def _roots():
    cfg = os.path.join(BASE, "config.json")
    if os.path.exists(cfg):
        try:
            with open(cfg, encoding="utf-8") as f:
                custom = json.load(f).get("skill_roots") or []
            if custom:
                return custom
        except Exception:
            pass
    return [r for r in DEFAULT_ROOTS if r and os.path.isdir(r)]


def _frontmatter(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read(4000)
    except Exception:
        return {}
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t")):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta


def _read_state():
    if not os.path.exists(STATE):
        return {"enabled": []}
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"enabled": []}


def _write_state(state):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def catalog():
    """返回技能清单：[{id, name, description, path, root, enabled}]"""
    state = _read_state()
    enabled = set(state.get("enabled") or [])
    rows = []
    seen = set()
    for root in _roots():
        if not os.path.isdir(root):
            continue
        for name in sorted(os.listdir(root)):
            skill_md = os.path.join(root, name, "SKILL.md")
            if not os.path.isfile(skill_md) or skill_md in seen:
                continue
            seen.add(skill_md)
            meta = _frontmatter(skill_md)
            rows.append({
                "id": meta.get("name") or name,
                "name": meta.get("name") or name,
                "description": (meta.get("description") or "")[:300],
                "path": skill_md,
                "root": os.path.basename(root),
                "enabled": (meta.get("name") or name) in enabled,
            })
    rows.sort(key=lambda r: (not r["enabled"], r["name"]))
    return rows


def toggle(skill_id, on):
    state = _read_state()
    cur = set(state.get("enabled") or [])
    if on:
        cur.add(skill_id)
    else:
        cur.discard(skill_id)
    state["enabled"] = sorted(cur)
    _write_state(state)
    return state["enabled"]


def plugin_catalog():
    """插件/连接器清单：内置工具 + 外部 CLI 连接器。"""
    plugins = []
    for pid, label, probe in (
        ("tiana", "Tiana Cloud（部署/托管）", "tiana"),
        ("github", "GitHub（推送/仓库）", "git"),
        ("ollama", "Ollama（本地模型）", None),
    ):
        installed = True
        if probe:
            from shutil import which
            installed = which(probe) is not None
        plugins.append({"id": pid, "name": label, "installed": installed,
                        "note": "" if installed else "本机没找到 " + str(probe)})
    return plugins


def prompt_for(enabled_ids):
    """把启用技能的正文拼进系统提示词（每个技能截断，别撑爆上下文）。"""
    if not enabled_ids:
        return ""
    chunks = []
    for row in catalog():
        if not row["enabled"]:
            continue
        try:
            with open(row["path"], encoding="utf-8", errors="replace") as f:
                body = f.read(3000)
        except Exception:
            continue
        chunks.append("### 技能：{}\n{}".format(row["name"], body))
    if not chunks:
        return ""
    return "\n\n可用技能（按需遵守其中流程）：\n" + "\n\n".join(chunks)
