# -*- coding: utf-8 -*-
"""导出按下划线分隔的文件名字段，供密码核对使用。"""

import argparse
import csv
import os


def build_parser():
    parser = argparse.ArgumentParser(
        description=(
            "统计目录中文件名的下划线分隔字段并导出 CSV。"
            "导出内容可能包含明文密码，请妥善保管。"
        )
    )
    parser.add_argument("directory", help="要统计的文件目录")
    parser.add_argument(
        "-o",
        "--output",
        default="ip_pass.csv",
        help="CSV 输出文件路径（默认：当前目录下的 ip_pass.csv）",
    )
    return parser


def _raise_walk_error(error):
    raise error


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not os.path.isdir(args.directory):
        parser.error("指定的输入目录不存在或不可访问")

    directory = os.path.abspath(args.directory)
    output_path = os.path.normcase(os.path.abspath(args.output))
    row_count = 0

    with open(args.output, "w", newline="", encoding="utf-8-sig") as output_file:
        writer = csv.writer(output_file)
        for root, dirs, files in os.walk(directory, onerror=_raise_walk_error):
            dirs.sort()
            for filename in sorted(files):
                file_path = os.path.normcase(
                    os.path.abspath(os.path.join(root, filename))
                )
                if file_path == output_path:
                    continue
                writer.writerow(filename.split("_"))
                row_count += 1

    print(
        f"已导出 {row_count} 条记录。CSV 包含文件名中的原始字段，"
        "可能含有明文密码，请妥善保管。"
    )
    return 0


if __name__ == "__main__":
    main()
