# -*- coding: utf-8 -*-
"""
ONVIF 摄像机 RTSP 地址查询工具
"""

import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from tkinter import ttk

project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from lib.OnvifClient import OnvifClient
from utils.log_config import setup_logging


class OnvifRtspQueryApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("ONVIF 查询 RTSP 地址")
        self.root.geometry("500x380")
        self.root.resizable(False, False)

        self.var_ip = tk.StringVar()
        self.var_port = tk.StringVar(value="80")
        self.var_username = tk.StringVar(value="admin")
        self.var_password = tk.StringVar()

        form = ttk.Frame(root, padding=12)
        form.grid(row=0, column=0, sticky="nsew")

        fields = (
            ("IP 地址:", self.var_ip),
            ("端口:", self.var_port),
            ("用户名:", self.var_username),
            ("密码:", self.var_password),
        )
        for row, (label_text, variable) in enumerate(fields):
            ttk.Label(form, text=label_text).grid(
                row=row, column=0, padx=(0, 8), pady=4, sticky="e"
            )
            entry = ttk.Entry(
                form,
                textvariable=variable,
                show="*" if label_text == "密码:" else None,
                width=30,
            )
            entry.grid(row=row, column=1, pady=4, sticky="w")

        self.query_button = ttk.Button(
            form, text="查询 RTSP 地址", command=self.start_query
        )
        self.query_button.grid(
            row=4, column=0, columnspan=2, pady=(10, 6), sticky="ew"
        )

        self.status_label = ttk.Label(form, text="请输入摄像机信息")
        self.status_label.grid(row=5, column=0, columnspan=2, sticky="w")

        self.text_widget = tk.Text(
            form, height=10, width=58, wrap="word", state="disabled"
        )
        self.text_widget.grid(
            row=6, column=0, columnspan=2, pady=(8, 0), sticky="nsew"
        )

        scrollbar = ttk.Scrollbar(
            form, orient="vertical", command=self.text_widget.yview
        )
        scrollbar.grid(row=6, column=2, pady=(8, 0), sticky="ns")
        self.text_widget.configure(yscrollcommand=scrollbar.set)

    def set_text(self, text: str):
        self.text_widget.configure(state="normal")
        self.text_widget.delete("1.0", tk.END)
        self.text_widget.insert("1.0", text)
        self.text_widget.configure(state="disabled")

    def append_text(self, text: str):
        self.text_widget.configure(state="normal")
        self.text_widget.insert(tk.END, text)
        self.text_widget.configure(state="disabled")

    def set_status(self, text: str):
        self.status_label.configure(text=text)

    def start_query(self):
        ip = self.var_ip.get().strip()
        port_text = self.var_port.get().strip()
        username = self.var_username.get().strip()
        password = self.var_password.get()

        if not ip:
            messagebox.showerror("参数错误", "请输入摄像机 IP 地址")
            return
        if not username:
            messagebox.showerror("参数错误", "请输入用户名")
            return

        try:
            port = int(port_text)
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror("参数错误", "端口必须是 1 到 65535 的整数")
            return

        self.query_button.configure(state="disabled")
        self.set_text("")
        self.set_status("正在连接摄像机...")

        worker = threading.Thread(
            target=self.query_worker,
            args=(ip, port, username, password),
            daemon=True,
        )
        worker.start()

    def query_worker(self, ip: str, port: int, username: str, password: str):
        try:
            client = OnvifClient(
                ip=ip,
                port=port,
                username=username,
                password=password,
            )
            stream_urls = client.GetStreamUri()
            result = "\n".join(stream_urls) if stream_urls else "未查询到 RTSP 地址"
            self.root.after(0, self.show_result, result)
        except Exception as exc:
            self.root.after(0, self.show_error, str(exc))

    def show_result(self, result: str):
        self.set_text(result)
        self.set_status("查询完成")
        self.query_button.configure(state="normal")

    def show_error(self, message: str):
        self.set_text(f"查询失败：{message}")
        self.set_status("查询失败")
        self.query_button.configure(state="normal")


def main():
    setup_logging()
    root = tk.Tk()
    OnvifRtspQueryApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
