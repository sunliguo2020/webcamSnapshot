"""
@author: sunliguo
@contact: QQ376440229
@Created on: 2023-06-16 12:14
图形界面生成exe文件
"""
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from importlib.util import find_spec

from utils.build_info import APP_VERSION

project_dir = os.path.dirname(os.path.abspath(__file__))


if find_spec("PyInstaller") is None:
    print(
        "缺少打包依赖 PyInstaller。请先运行："
        f'"{sys.executable}" -m pip install -r '
        f'"{os.path.join(project_dir, "requirements.txt")}"'
    )
    raise SystemExit(1)


def select_build_mode():
    """Prompt for a PyInstaller build mode."""
    while True:
        print("请选择打包模式：")
        print("1. 单文件版（运行时会解压依赖）")
        print("2. 目录版（推荐，需交付整个文件夹）")
        choice = input("请输入 1 或 2: ").strip()
        if choice == "1":
            return "--onefile", "单文件版"
        if choice == "2":
            return "--onedir", "目录版"
        print("输入无效，请输入 1 或 2。\n")


build_option, build_suffix = select_build_mode()
build_started_at = datetime.now().astimezone()

with tempfile.TemporaryDirectory(prefix="webcamSnapshot-build-") as build_dir:
    build_info_path = os.path.join(build_dir, "build_info.json")
    with open(build_info_path, "w", encoding="utf-8") as build_info_file:
        json.dump(
            {
                "version": APP_VERSION,
                "build_time": build_started_at.isoformat(
                    sep=" ", timespec="seconds"
                ),
            },
            build_info_file,
            ensure_ascii=False,
        )

    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--clean",
            "--noconfirm",
            build_option,
            "--noupx",
            "-w",
            "-i",
            os.path.join(project_dir, "cam_capture.ico"),
            "--paths",
            project_dir,
            "--add-data",
            f"{build_info_path}{os.pathsep}.",
            "-n",
            (
                f'摄像头批量截图_'
                f'{build_started_at.strftime("%Y%m%d")}_{build_suffix}'
            ),
            os.path.join(project_dir, "main.py"),
        ],
        cwd=project_dir,
        check=True,
    )
