"""
@author: sunliguo
@contact: QQ376440229
@Created on: 2023-11-13 20:42
"""
import csv
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import cv2
import numpy as np

from lib.Camera import Camera
from lib.OnvifClient import OnvifClient
from utils.log_utils import pause_event
from utils.tool import get_cam_list

logger = logging.getLogger('camera_logger')
DEFAULT_MAX_WORKERS = 8
RETRY_PORT_CHECK_TIMEOUT_SECONDS = 2.0
RETRY_VIDEO_OPEN_TIMEOUT_MS = 10000
RETRY_VIDEO_READ_TIMEOUT_MS = 15000
RETRY_ONVIF_TIMEOUT = (10, 20)


def batch_capture_computer_cameras(folder_path=None,
                                   is_water_mark=True,
                                   max_index=3,
                                   watermark_style=None,
                                   progress_callback=None):
    """
    电脑所有可用摄像头批量截图
    @param folder_path: 统一保存文件夹路径
    @param is_water_mark: 是否添加水印
    @param max_index: 最大摄像头索引
    @param progress_callback: 每检查一个索引后接收（已检查数、成功数、总索引数）
    @return: dict 键：摄像头索引，值：截图结果（status, file_path/error_msg）
    """
    capture_results = {}
    found_camera = False

    for cam_index in range(max_index):
        cam = Camera(
            camera_type="computer",
            cam_index=cam_index,
            folder_path=folder_path,
            is_water_mark=is_water_mark,
            watermark_style=watermark_style,
        )
        result = cam.capture()
        status, info = result

        if status == 1:
            found_camera = True
            logger.info(f"摄像头{cam_index}截图成功")
            capture_results[cam_index] = result
        else:
            logger.debug(f"摄像头{cam_index}不可用:{info}")

        if progress_callback is not None:
            progress_callback(
                cam_index + 1,
                len(capture_results),
                max_index,
            )

    if not found_camera:
        logger.warning("未检测到可用电脑摄像头")

    return capture_results


def _capture_one_impl(
    index, camera_info, camera_type, folder_path, is_water_mark, timings=None,
    watermark_style=None, retry=False,
):
    """Capture one camera and return a normalized result tuple."""
    ip = str(camera_info.get('ip', 'unknown'))
    channel_no = camera_info.get('channel_no')
    if camera_type == 'hik' and channel_no is not None:
        logger.info("开始截图 IP: %s 通道: %s", ip, channel_no)
    else:
        logger.info("开始截图 IP: %s", ip)

    if camera_type == 'onvif':
        port = camera_info.get('port') or camera_info.get('onvif_port') or 80
        client = OnvifClient(
            ip=ip,
            port=int(port),
            username=camera_info.get('username') or 'admin',
            password=camera_info.get('password', ''),
            folder_path=folder_path,
        )
        try:
            if retry:
                file_path = client.Snapshot(
                    file_dir=folder_path, timeout=RETRY_ONVIF_TIMEOUT
                )
            else:
                file_path = client.Snapshot(file_dir=folder_path)
        finally:
            if timings is not None:
                timings.update(client.last_timings)
        if file_path and is_water_mark:
            watermark_started = time.perf_counter()
            watermark_camera = Camera(
                ip=ip,
                username=camera_info.get('username') or 'admin',
                password=camera_info.get('password', ''),
                camera_type='onvif',
                folder_path=folder_path,
                is_water_mark=False,
                watermark_style=watermark_style,
            )
            watermark_camera.frame = cv2.imdecode(
                np.fromfile(file_path, dtype=np.uint8),
                cv2.IMREAD_COLOR,
            )
            if watermark_camera.frame is None:
                raise RuntimeError(f"读取 ONVIF 快照失败：{file_path}")
            watermark_camera.file_name = os.path.basename(file_path)
            watermark_camera.watermark()
            encoded_ok, encoded_image = cv2.imencode(
                ".jpg", watermark_camera.frame
            )
            if not encoded_ok or encoded_image is None:
                raise RuntimeError("ONVIF 快照添加水印后编码失败")
            encoded_image.tofile(file_path)
            if timings is not None:
                timings["添加水印"] = time.perf_counter() - watermark_started
        if file_path:
            return index, ip, 1, file_path
        return index, ip, 0, "ONVIF 快照失败"

    camera = Camera(
        ip=ip,
        username=camera_info.get('username') or 'admin',
        password=camera_info.get('password', ''),
        camera_type=camera_type,
        channel_no=(
            camera_info.get('channel_no') or None
            if camera_type == 'hik'
            else None
        ),
        onvif_port=int(camera_info.get('onvif_port') or camera_info.get('port') or 80),
        folder_path=folder_path,
        is_water_mark=is_water_mark,
        watermark_style=watermark_style,
        device_info_port=(
            camera_info.get('http_port')
            or camera_info.get('web_port')
            or 80
        ),
        force_timeout_options=retry,
        use_dahua_cgi_snapshot=retry and camera_type == "dahua",
    )
    if retry:
        camera.PORT_CHECK_TIMEOUT = RETRY_PORT_CHECK_TIMEOUT_SECONDS
        camera.VIDEO_OPEN_TIMEOUT_MS = RETRY_VIDEO_OPEN_TIMEOUT_MS
        camera.VIDEO_READ_TIMEOUT_MS = RETRY_VIDEO_READ_TIMEOUT_MS
    status, result = camera.capture()
    if timings is not None:
        timings.update(camera.last_timings)
    return index, ip, status, result


def _capture_one(
    index, camera_info, camera_type, folder_path, is_water_mark,
    watermark_style=None, retry=False,
):
    """Capture one camera and include its elapsed-time measurements."""
    pause_event.wait()
    capture_started = time.perf_counter()
    ip = str(camera_info.get('ip', 'unknown'))
    timings = {}
    if retry:
        logger.info("开始第二次截图 IP: %s", ip)
    try:
        result = _capture_one_impl(
            index,
            camera_info,
            camera_type,
            folder_path,
            is_water_mark,
            timings,
            watermark_style,
            retry,
        )
    except Exception as error:
        logger.exception("截图任务异常 IP: %s", ip)
        result = (index, ip, 0, str(error))
        if camera_type == 'onvif' and not timings:
            timings["ONVIF连接和配置"] = time.perf_counter() - capture_started

    elapsed = time.perf_counter() - capture_started
    timings["单台任务耗时"] = elapsed
    logger.info(
        "[耗时] 单台任务 IP=%s 类型=%s 结果=%s 总耗时=%.3fs",
        ip,
        camera_type,
        "成功" if result[2] == 1 else "失败",
        elapsed,
    )
    return (*result, elapsed, timings)


def _capture_camera_records(
    cameras,
    csv_file,
    camera_type,
    folder_path=None,
    is_water_mark=True,
    max_workers=DEFAULT_MAX_WORKERS,
    watermark_style=None,
    progress_callback=None,
):
    """Capture parsed camera records with bounded concurrency."""
    batch_started = time.perf_counter()
    statistics = {
        'total': 0,
        'success': 0,
        'failed': 0,
        'failed_ips': [],
        'errors': [],
        'fail_log_file': None,
        'timing': {
            'camera_seconds': [],
            'phase_seconds': {},
            'phase_counts': {},
            'capture_wall_seconds': 0.0,
            'report_seconds': 0.0,
            'total_seconds': 0.0,
            'worker_count': 0,
        },
    }

    statistics['total'] = len(cameras)
    if progress_callback is not None:
        progress_callback(0, 0, statistics['total'])
    if not cameras:
        statistics['errors'].append("CSV 中没有有效的摄像头记录")
        statistics['timing']['total_seconds'] = (
            time.perf_counter() - batch_started
        )
        log_statistics(statistics)
        return [], statistics

    results = [None] * len(cameras)
    completed_indices = set()
    progress_counts = [0, 0]

    def report_progress(result_index):
        if (
            progress_callback is None
            or result_index in completed_indices
        ):
            return
        completed_indices.add(result_index)
        if results[result_index][0] == 1:
            progress_counts[0] += 1
        else:
            progress_counts[1] += 1
        progress_callback(*progress_counts, len(cameras))

    worker_count = max(1, min(int(max_workers), len(cameras)))
    statistics['timing']['worker_count'] = worker_count
    capture_started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = {
            executor.submit(
                _capture_one,
                index,
                camera_info,
                camera_type,
                folder_path,
                is_water_mark,
                watermark_style,
            ): index
            for index, camera_info in enumerate(cameras)
        }

        for future in as_completed(futures):
            index = futures[future]
            camera_info = cameras[index]
            ip = str(camera_info.get('ip', 'unknown'))
            try:
                (
                    result_index,
                    ip,
                    status,
                    info,
                    camera_elapsed,
                    camera_timings,
                ) = future.result()
            except Exception as error:
                result_index, status, info = index, 0, str(error)
                camera_elapsed, camera_timings = 0.0, {}
                logger.exception("截图任务异常 IP: %s", ip)

            results[result_index] = (status, info)
            if camera_elapsed:
                statistics['timing']['camera_seconds'].append(camera_elapsed)
            for phase, elapsed in camera_timings.items():
                phase_seconds = statistics['timing']['phase_seconds']
                phase_counts = statistics['timing']['phase_counts']
                phase_seconds[phase] = phase_seconds.get(phase, 0.0) + elapsed
                phase_counts[phase] = phase_counts.get(phase, 0) + 1
            if status == 1:
                logger.info("截图成功 IP: %s", ip)
                report_progress(result_index)
            else:
                logger.info("首次截图失败，待重试 IP: %s - %s", ip, info)
    failed_indices = [
        index for index, result in enumerate(results)
        if result is not None and result[0] != 1
    ]
    if failed_indices:
        logger.info("首轮截图失败 %d 台，开始逐台重试", len(failed_indices))
        retry_worker_count = max(
            1, min(int(max_workers), len(failed_indices))
        )
        with ThreadPoolExecutor(max_workers=retry_worker_count) as executor:
            futures = {
                executor.submit(
                    _capture_one,
                    index,
                    cameras[index],
                    camera_type,
                    folder_path,
                    is_water_mark,
                    watermark_style,
                    True,
                ): index
                for index in failed_indices
            }

            for future in as_completed(futures):
                index = futures[future]
                camera_info = cameras[index]
                ip = str(camera_info.get('ip', 'unknown'))
                try:
                    (
                        result_index,
                        ip,
                        status,
                        info,
                        camera_elapsed,
                        camera_timings,
                    ) = future.result()
                except Exception as error:
                    result_index, status, info = index, 0, str(error)
                    camera_elapsed, camera_timings = 0.0, {}
                    logger.exception("二次截图任务异常 IP: %s", ip)

                results[result_index] = (status, info)
                report_progress(result_index)
                if camera_elapsed:
                    statistics['timing']['camera_seconds'].append(
                        camera_elapsed
                    )
                for phase, elapsed in camera_timings.items():
                    phase_seconds = statistics['timing']['phase_seconds']
                    phase_counts = statistics['timing']['phase_counts']
                    phase_seconds[phase] = (
                        phase_seconds.get(phase, 0.0) + elapsed
                    )
                    phase_counts[phase] = phase_counts.get(phase, 0) + 1
                if status == 1:
                    logger.info("二次截图成功 IP: %s", ip)

    for index, (status, info) in enumerate(results):
        ip = str(cameras[index].get('ip', 'unknown'))
        if status == 1:
            statistics['success'] += 1
        else:
            statistics['failed'] += 1
            statistics['failed_ips'].append((ip, info))
            logger.warning("截图失败 IP: %s - %s", ip, info)
    statistics['timing']['capture_wall_seconds'] = (
        time.perf_counter() - capture_started
    )

    report_started = time.perf_counter()
    if statistics['failed_ips']:
        try:
            report_dir = folder_path or os.path.join(os.getcwd(), 'fail_logs')
            os.makedirs(report_dir, exist_ok=True)
            csv_name = os.path.splitext(os.path.basename(csv_file))[0]
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            fail_log_file = os.path.join(
                report_dir, f"{csv_name}_failed_{timestamp}.csv"
            )
            with open(fail_log_file, 'w', newline='', encoding='utf-8-sig') as file:
                writer = csv.writer(file)
                writer.writerow(['IP地址', '错误信息', '时间'])
                for ip, error in statistics['failed_ips']:
                    writer.writerow([
                        ip,
                        error,
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    ])
            statistics['fail_log_file'] = fail_log_file
            logger.info("失败IP已保存到文件: %s", fail_log_file)
        except OSError as error:
            logger.exception("保存失败IP记录失败")
            statistics['errors'].append(f"保存失败记录失败: {error}")

    statistics['timing']['report_seconds'] = time.perf_counter() - report_started
    statistics['timing']['total_seconds'] = time.perf_counter() - batch_started
    log_statistics(statistics)
    return results, statistics


def _capture_csv_cameras(
    csv_file,
    camera_type,
    folder_path=None,
    is_water_mark=True,
    max_workers=DEFAULT_MAX_WORKERS,
    watermark_style=None,
):
    """Read a CSV once and capture its cameras."""
    csv_started = time.perf_counter()
    try:
        if not str(csv_file).lower().endswith('.csv'):
            raise ValueError("请选择 CSV 文件")
        cameras = list(get_cam_list(csv_file))
    except (OSError, UnicodeError, ValueError, csv.Error) as error:
        logger.info(
            "[耗时] CSV读取 文件=%s 有效记录=0 耗时=%.3fs",
            csv_file,
            time.perf_counter() - csv_started,
        )
        logger.exception("读取摄像头 CSV 失败")
        statistics = {
            'total': 0,
            'success': 0,
            'failed': 0,
            'failed_ips': [],
            'errors': [str(error)],
            'fail_log_file': None,
        }
        log_statistics(statistics)
        return [], statistics

    logger.info(
        "[耗时] CSV读取 文件=%s 有效记录=%d 耗时=%.3fs",
        csv_file,
        len(cameras),
        time.perf_counter() - csv_started,
    )
    return _capture_camera_records(
        cameras,
        csv_file,
        camera_type,
        folder_path=folder_path,
        is_water_mark=is_water_mark,
        max_workers=max_workers,
        watermark_style=watermark_style,
    )


def capture_cameras(
    cameras,
    camera_type,
    csv_file,
    folder_path=None,
    is_water_mark=True,
    max_workers=DEFAULT_MAX_WORKERS,
    watermark_style=None,
    progress_callback=None,
):
    """Capture already-parsed CSV records using the shared batch pipeline."""
    if camera_type not in {'hik', 'dahua', 'onvif'}:
        raise ValueError(f"不支持的摄像头类型: {camera_type}")
    return _capture_camera_records(
        cameras,
        csv_file,
        camera_type,
        folder_path=folder_path,
        is_water_mark=is_water_mark,
        max_workers=max_workers,
        watermark_style=watermark_style,
        progress_callback=progress_callback,
    )


def expand_hikvision_channels(cameras, start_channel_no, end_channel_no):
    """Create one capture record per Hikvision recorder channel."""
    try:
        start_channel_no = int(start_channel_no)
        end_channel_no = int(end_channel_no)
    except (TypeError, ValueError) as error:
        raise ValueError("通道起止号必须是整数") from error
    if start_channel_no < 1 or end_channel_no < start_channel_no:
        raise ValueError("通道范围必须从大于 0 的起始通道开始，且结束通道不小于起始通道")

    return [
        {**camera, "channel_no": channel_no}
        for camera in cameras
        for channel_no in range(start_channel_no, end_channel_no + 1)
    ]


def expand_hikvision_channel_numbers(cameras, channel_numbers):
    """Create capture records for an explicit set of recorder channels."""
    try:
        normalized_channels = sorted({int(channel) for channel in channel_numbers})
    except (TypeError, ValueError) as error:
        raise ValueError("录像机通道列表必须包含整数") from error
    if not normalized_channels or normalized_channels[0] < 1:
        raise ValueError("录像机通道列表不能为空且通道号必须大于 0")

    return [
        {**camera, "channel_no": channel_no}
        for camera in cameras
        for channel_no in normalized_channels
    ]


def capture_hikvision_recorder_channels(
    cameras,
    csv_file,
    folder_path=None,
    is_water_mark=True,
    max_workers=1,
    watermark_style=None,
    progress_callback=None,
):
    """Capture recorder channels sequentially using OpenCV's default RTSP transport."""
    return _capture_camera_records(
        cameras,
        csv_file,
        camera_type="hik",
        folder_path=folder_path,
        is_water_mark=is_water_mark,
        max_workers=max_workers,
        watermark_style=watermark_style,
        progress_callback=progress_callback,
    )


def capture_pool(csv_file, *args, **kwargs):
    """Capture Hikvision or Dahua cameras listed in a CSV file."""
    camera_type = kwargs.pop('camera_type', args[0] if args else 'hik')
    folder_path = kwargs.pop('folder_path', None)
    is_water_mark = kwargs.pop('is_water_mark', True)
    max_workers = kwargs.pop('max_workers', DEFAULT_MAX_WORKERS)
    watermark_style = kwargs.pop('watermark_style', None)
    if camera_type not in {'hik', 'dahua'}:
        raise ValueError(f"不支持的摄像头类型: {camera_type}")
    return _capture_csv_cameras(
        csv_file,
        camera_type,
        folder_path=folder_path,
        is_water_mark=is_water_mark,
        max_workers=max_workers,
        watermark_style=watermark_style,
    )


def log_statistics(statistics):
    """格式化输出统计信息到日志"""
    logger.info("\n" + "=" * 50 + "\n截图任务统计报告:")
    logger.info(f" 总计摄像头: {statistics['total']}")
    logger.info(f" 成功数量: {statistics['success']}")
    logger.info(f" 失败数量: {statistics['failed']}")

    timing = statistics.get('timing')
    if timing:
        capture_seconds = timing['capture_wall_seconds']
        throughput = (
            statistics['total'] / capture_seconds
            if capture_seconds > 0
            else 0.0
        )
        logger.info(
            "[耗时统计] 截图批次: 并发数=%d 截图耗时=%.3fs "
            "失败报告耗时=%.3fs 总耗时=%.3fs 速度=%.2f台/秒",
            timing['worker_count'],
            capture_seconds,
            timing['report_seconds'],
            timing['total_seconds'],
            throughput,
        )
        camera_seconds = timing['camera_seconds']
        if camera_seconds:
            logger.info(
                "[耗时统计] 单台任务: 平均=%.3fs 最快=%.3fs 最慢=%.3fs",
                sum(camera_seconds) / len(camera_seconds),
                min(camera_seconds),
                max(camera_seconds),
            )
        for phase in sorted(timing['phase_seconds']):
            count = timing['phase_counts'][phase]
            phase_total = timing['phase_seconds'][phase]
            logger.info(
                "[耗时统计] 阶段=%s 次数=%d 累计=%.3fs 平均=%.3fs",
                phase,
                count,
                phase_total,
                phase_total / count,
            )

    if statistics['failed_ips']:
        logger.info("\n失败摄像头详情:")
        for idx, (ip, error) in enumerate(statistics['failed_ips'], 1):
            logger.info(f"  {idx}. IP: {str(ip).ljust(15)} 错误: {error}")

    if statistics['errors']:
        logger.info("\n系统错误:")
        for idx, error in enumerate(statistics['errors'], 1):
            logger.info(f"  {idx}. {error}")

    if statistics.get('fail_log_file'):
        logger.info(f"\n失败IP记录文件: {statistics['fail_log_file']}")

    logger.info("=" * 50 + "\n")


def onvif_pool(csv_file, *args, **kwargs):
    """Capture ONVIF cameras using the shared CSV batch pipeline."""
    folder_path = kwargs.pop('folder_path', None)
    max_workers = kwargs.pop('max_workers', DEFAULT_MAX_WORKERS)
    return _capture_csv_cameras(
        csv_file,
        'onvif',
        folder_path=folder_path,
        max_workers=max_workers,
    )


if __name__ == '__main__':
    logger.debug('main')
    # capture_pool(r"../txt/ruizhi.csv", folder_path="2023-11-13")
