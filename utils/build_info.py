import json
import os
import sys

APP_VERSION = "1.0.0"


def get_build_time():
    if not getattr(sys, "frozen", False):
        return "未打包"

    metadata_path = os.path.join(sys._MEIPASS, "build_info.json")
    with open(metadata_path, encoding="utf-8") as metadata_file:
        metadata = json.load(metadata_file)

    if not isinstance(metadata, dict):
        raise ValueError(f"打包信息格式无效：{metadata_path}")

    build_time = metadata.get("build_time")
    if not isinstance(build_time, str) or not build_time:
        raise ValueError(f"打包信息缺少有效的编译时间：{metadata_path}")
    return build_time
