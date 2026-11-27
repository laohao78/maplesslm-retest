#!/usr/bin/env python3
"""对比两个 rsclbag 的通道清单与各通道条数。

用法: python3 -I compare_bag_channels.py <包A> <包B>

用来验证 fix 包“只有输出不同”：
  - 通道集合应一致
  - 除模块输出（/maplesslm/*、/localization/odomstate_info）外，条数应一致
"""
import re
import subprocess
import sys

LINE = re.compile(r"^\s*-\s+(/\S+)\s+(\d+)\s*$")
NOISE = re.compile(r"rsclbag_00|fd_ ==")

# 模块输出：允许不同
OUTPUT_PREFIXES = ("/maplesslm/", "/localization/odomstate_info")


def bag_channels(path):
    out = subprocess.run(["rsclbag", "info", path], capture_output=True, text=True).stdout
    chans = {}
    for line in out.splitlines():
        if NOISE.search(line):
            continue
        m = LINE.match(line)
        if m:
            chans[m.group(1)] = int(m.group(2))
    return chans


def is_output(name):
    return any(name == p or name.startswith(p) for p in OUTPUT_PREFIXES)


def main():
    if len(sys.argv) != 3:
        print("用法: python3 -I compare_bag_channels.py <包A> <包B>")
        return 2
    a_path, b_path = sys.argv[1], sys.argv[2]
    a = bag_channels(a_path)
    b = bag_channels(b_path)

    only_a = sorted(set(a) - set(b))
    only_b = sorted(set(b) - set(a))
    common = sorted(set(a) & set(b))

    print(f"A: {a_path}  ({len(a)} 通道)")
    print(f"B: {b_path}  ({len(b)} 通道)")
    print()

    bad = 0
    if only_a:
        print("只在 A 里有的通道:")
        for c in only_a:
            print(f"  - {c}  ({a[c]})")
        bad += len(only_a)
    if only_b:
        print("只在 B 里有的通道:")
        for c in only_b:
            print(f"  + {c}  ({b[c]})")
        bad += len(only_b)

    mismatched = []
    same = 0
    for c in common:
        if a[c] == b[c]:
            same += 1
        elif is_output(c):
            continue  # 模块输出，条数本来就该不同
        else:
            mismatched.append((c, a[c], b[c]))

    if mismatched:
        print()
        print("条数不一致的非输出通道:")
        for c, na, nb in mismatched:
            print(f"  ! {c}  A={na}  B={nb}")
        bad += len(mismatched)

    print()
    print(f"逐条一致的非输出通道: {same}")
    print()
    if bad == 0:
        print("结论: 通过 —— 除模块输出外，通道与条数完全一致")
        return 0
    print(f"结论: 未通过 —— {bad} 处差异（见上）")
    return 1


if __name__ == "__main__":
    sys.exit(main())
