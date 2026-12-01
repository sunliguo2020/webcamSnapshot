import json
import os
import sys

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


def _read_build_metadata():
    metadata_path = os.path.join(sys._MEIPASS, "build_info.json")
    with open(metadata_path, encoding="utf-8") as metadata_file:
        metadata = json.load(metadata_file)

    if not isinstance(metadata, dict):
        raise ValueError(f"打包信息格式无效：{metadata_path}")
    return metadata


def _get_app_version():
    if getattr(sys, "frozen", False):
        metadata = _read_build_metadata()
        version = metadata.get("version")
    else:
        project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        pyproject_path = os.path.join(project_dir, "pyproject.toml")
        with open(pyproject_path, "rb") as pyproject_file:
            project = tomllib.load(pyproject_file).get("project", {})
        version = project.get("version") if isinstance(project, dict) else None

    if not isinstance(version, str) or not version:
        raise ValueError("项目元数据中缺少有效的应用版本号")
    return version


APP_VERSION = _get_app_version()


def get_build_time():
    if not getattr(sys, "frozen", False):
        return "未打包"

    metadata = _read_build_metadata()
    build_time = metadata.get("build_time")
    if not isinstance(build_time, str) or not build_time:
        raise ValueError("打包信息中缺少有效的编译时间")
    return build_time
