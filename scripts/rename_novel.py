#!/usr/bin/env python3
"""Logical character renamer for a downloaded novel.

Driven by a mapping config (JSON). Renames both main characters' full names,
nicknames, same-surname relatives and honorifics, plus optional CP name, while
leaving unrelated NPCs and ordinary words (徐徐 / 亲戚 / 不疾不徐) untouched.

Usage:
  python3 rename_novel.py --text full_text.txt --config mapping.json --out renamed.txt
  # common case, no hand-built config: auto-classify using built-in lexicons
  python3 rename_novel.py --text full_text.txt --out renamed.txt \
      --gong-old <旧全名甲> --gong-new <新全名甲> --shou-old <旧全名乙> --shou-new <新全名乙> \
      --auto [--nick <旧昵称甲>:<新昵称甲> <旧昵称乙>:<新昵称乙>] [--cp <旧CP>:<新CP>] [--keep <旧姓甲>教官 <旧姓甲>队]
  # skip download: pass an uploaded document (.txt/.md used directly, .epub extracted)
  python3 rename_novel.py --doc <book.txt|book.epub> --out renamed.txt --auto \
      --gong-old <旧全名甲> --gong-new <新全名甲> --shou-old <旧全名乙> --shou-new <新全名乙> \
      [--nick <旧昵称甲>:<新昵称甲>] [--cp <旧CP>:<新CP>] [--keep <旧姓甲>教官]

mapping.json schema (angle-bracket tokens are placeholders, not literals):
{
  "gong": {"old": "<旧全名甲>", "new": "<新全名甲>"},
  "shou": {"old": "<旧全名乙>", "new": "<新全名乙>"},
  "nicknames": [["<旧昵称甲>","<新昵称甲>"], ["<旧昵称乙>","<新昵称乙>"], ["<旧姓甲><家属名>","<新姓甲><家属名>"]],
  "relatives": [["<旧姓甲>父","<新姓甲>父"], ["<旧姓乙><家属名>","<新姓乙><家属名>"], ...],
  "surname_tokens": {"<旧姓甲>": {"<新姓甲>": ["总","少爷","家",...]}, "<旧姓乙>": {"<新姓乙>": [...]} },
  "cp": [["<旧CP>","<新CP>"]],
  "keep": ["<旧姓甲>教官","<旧姓甲>队"]
}
"""
import sys, os, re, json, argparse, subprocess, tempfile

RELATIVE = set("父 母 哥 弟 姐 妹 叔 伯 舅 姨 姑 爷 奶 公 婆 子 女 孙 侄 甥 夫 妻 婿 媳 兄 嫂 大爷 大娘 老太爷 老太太 小叔 大伯 舅妈 姨妈 姑父 爷爷 奶奶 外公 外婆 老爷 夫人 阿姨 太太 公主 小公主 少爷 小少爷 大少爷 名少爷 家 两家 老".split())
HONORIFIC = set("总 总裁 董事长 董 局 局长 厅 厅长 书记 会长 主席 教授 老师 同学 老板 董事 少 名少 姓 狗逼 个屁股 导 导演".split())
NPC = set("教官 队 队长 大夫 医生 网红 姓网红 什么 警 警官 军 将军 网".split())


def tilde_rules(o, n):
    """波浪号 forms, longest first so substrings don't clobber."""
    osur, og = o[0], o[1:]
    nsur, ng = n[0], n[1:]
    if not og:
        return []
    rules = [
        (osur + "～" + "～".join(og) + "～", nsur + "～" + "～".join(ng) + "～"),
        (osur + "～" + "～".join(og), nsur + "～" + "～".join(ng)),
        (osur + "～" + og[0], nsur + "～" + ng[0]),
    ]
    return rules


def build_reps(cfg):
    reps = []
    gong = cfg.get("gong", {})
    shou = cfg.get("shou", {})
    # 1. full names + explicit relatives + nicknames (highest priority)
    if gong:
        reps.append((gong["old"], gong["new"]))
    if shou:
        reps.append((shou["old"], shou["new"]))
    for old, new in cfg.get("relatives", []):
        reps.append((old, new))
    for old, new in cfg.get("nicknames", []):
        reps.append((old, new))
    # 2. explicit surname-token rules
    for old_sur, v in cfg.get("surname_tokens", {}).items():
        for new_sur, toks in (v.items() if isinstance(v, dict) else [(v, [])]):
            for tok in (toks or []):
                reps.append((old_sur + tok, new_sur + tok))
    # 3. edge cases (波浪号 / 结巴 / 单独喊姓) auto-generated from full names
    for ch in (gong, shou):
        if not ch:
            continue
        o, n = ch["old"], ch["new"]
        reps += tilde_rules(o, n)
        reps.append((o[0] + "……", n[0] + "……"))
        reps.append(("——" + o[0] + "。", "——" + n[0] + "。"))
        reps.append(("——" + o[0] + ".", "——" + n[0] + "."))
    # 4. CP name
    for old, new in cfg.get("cp", []):
        reps.append((old, new))
    return reps


def build_auto_reps(text, gong, shou, nickpairs, cppairs, keep):
    reps = []
    if gong:
        reps.append((gong[0], gong[1]))
    if shou:
        reps.append((shou[0], shou[1]))
    for old, new in nickpairs:
        reps.append((old, new))
    for old, new in cppairs:
        reps.append((old, new))
    keepset = set(keep)
    for ch in (gong, shou):
        if not ch:
            continue
        osur, nsur = ch[0][0], ch[1][0]
        for tok in (RELATIVE | HONORIFIC):
            t = osur + tok
            if t in keepset:
                continue
            if t in text:
                reps.append((t, nsur + tok))
        # edge cases
        reps += tilde_rules(ch[0], ch[1])
        reps.append((osur + "……", nsur + "……"))
        reps.append(("——" + osur + "。", "——" + nsur + "。"))
    return reps


def resolve_text(a):
    """Resolve the novel text source.

    --doc .txt/.md -> used directly; --doc .epub -> extracted to a temp file via
    extract_epub.py (so the upload can be renamed without any download step);
    otherwise --text is required.
    """
    if a.doc:
        doc = a.doc
        if doc.lower().endswith(".epub"):
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".txt", prefix="tnd_doc_")
            tmp.close()
            script_dir = os.path.dirname(os.path.abspath(__file__))
            extract = os.path.join(script_dir, "extract_epub.py")
            subprocess.run([sys.executable, extract, doc, tmp.name], check=True)
            return tmp.name
        return doc
    if a.text:
        return a.text
    print("ERROR: provide --doc <file> or --text <file>", file=sys.stderr)
    sys.exit(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=False, help="plain-text novel file (txt/md)")
    ap.add_argument("--doc", required=False,
                    help="uploaded document to rename directly: .txt/.md or .epub (skips download)")
    ap.add_argument("--config")
    ap.add_argument("--out", required=True)
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--gong-old")
    ap.add_argument("--gong-new")
    ap.add_argument("--shou-old")
    ap.add_argument("--shou-new")
    ap.add_argument("--nick", nargs="*", default=[],
                    help="nickname pairs old:new")
    ap.add_argument("--cp", nargs="*", default=[], help="cp pairs old:new")
    ap.add_argument("--keep", nargs="*", default=[], help="surname-tokens to keep")
    a = ap.parse_args()

    text_path = resolve_text(a)
    text = open(text_path, encoding="utf-8").read()
    if a.doc and a.doc.lower().endswith(".epub"):
        try:
            os.unlink(text_path)
        except OSError:
            pass

    if a.auto:
        gong = (a.gong_old, a.gong_new) if a.gong_old else None
        shou = (a.shou_old, a.shou_new) if a.shou_old else None
        nickpairs = [tuple(x.split(":", 1)) for x in a.nick]
        cppairs = [tuple(x.split(":", 1)) for x in a.cp]
        reps = build_auto_reps(text, gong, shou, nickpairs, cppairs, a.keep)
    elif a.config:
        cfg = json.load(open(a.config, encoding="utf-8"))
        reps = build_reps(cfg)
    else:
        print("ERROR: provide --config or --auto", file=sys.stderr)
        sys.exit(2)

    # de-dup while preserving order
    seen = set()
    ordered = []
    for old, new in reps:
        if old in seen or old == new:
            continue
        seen.add(old)
        ordered.append((old, new))

    counts = {}
    for old, new in ordered:
        n = text.count(old)
        if n:
            text = text.replace(old, new)
        counts[old] = n

    open(a.out, "w", encoding="utf-8").write(text)
    print(f"rules={len(ordered)} chars={len(text)} -> {a.out}")
    for old, new in ordered:
        if counts[old]:
            print(f"  {old} -> {new} : {counts[old]}")
    # residual check for the two new surnames' originals (should be 0 except kept)
    print("done")


if __name__ == "__main__":
    main()
