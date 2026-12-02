# -*- coding: utf-8 -*-
"""把本地 hero 图 base64 内嵌进单文件 HTML。

用法：
    python embed_hero.py <hero.jpg|png> <target.html> [css_placeholder]

默认替换 CSS 中的 `background-image:var(--hero);` 为 base64 data URI。
若目标文件用别的占位符，用第 3 个参数指定。
"""
import base64
import os
import sys


def mime_of(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    return {
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif",
    }.get(ext, "image/jpeg")


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    hero, target = sys.argv[1], sys.argv[2]
    placeholder = sys.argv[3] if len(sys.argv) > 3 else "background-image:var(--hero);"

    with open(hero, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    uri = f'url("data:{mime_of(hero)};base64,{b64}")'

    with open(target, "r", encoding="utf-8") as f:
        s = f.read()

    n = s.count(placeholder)
    if n != 1:
        print(f"[WARN] placeholder occurrences = {n} (expected 1): {placeholder!r}")
        if n == 0:
            return 1

    s = s.replace(placeholder, "background-image:" + uri + ";")
    with open(target, "w", encoding="utf-8") as f:
        f.write(s)

    print("hero bytes     :", os.path.getsize(hero))
    print("final html size:", os.path.getsize(target))
    print("leftover var   :", s.count("var(--hero)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
