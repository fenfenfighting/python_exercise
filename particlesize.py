import tkinter as tk
from tkinter import filedialog, simpledialog, messagebox
from PIL import Image, ImageTk
import numpy as np
import matplotlib.pyplot as plt
import traceback

# ---------- 主界面类 ----------
class ParticleSizerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("SEM 粒径交互测量工具")
        self.root.geometry("1100x700")

        # —— 变量 ——
        self.raw_image = None
        self.display_image = None
        self.tk_image = None
        self.scale_factor = 1.0
        self.offset_x, self.offset_y = 0, 0
        self.canvas_width, self.canvas_height = 800, 600

        # 标尺相关
        self.scale_pixel_dist = None
        self.scale_real_length = None
        self.scale_unit = "µm"
        self.pixel_to_real = None

        # 测量相关
        self.mode = "idle"
        self.current_line = None
        self.start_x, self.start_y = 0, 0
        self.measured_lines = []
        self.undo_stack = []

        self._build_ui()

    def _build_ui(self):
        self.canvas = tk.Canvas(self.root, width=self.canvas_width, height=self.canvas_height,
                                bg='gray', cursor="cross")
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.canvas.bind("<ButtonPress-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_move)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)

        control_frame = tk.Frame(self.root, width=280, bg='lightgray')
        control_frame.pack(side=tk.RIGHT, fill=tk.Y)

        self.btn_load = tk.Button(control_frame, text="1. 加载 SEM 图片", command=self.load_image)
        self.btn_load.pack(pady=10, padx=10, fill=tk.X)

        self.btn_scale = tk.Button(control_frame, text="2. 设置标尺", command=self.set_scale_mode,
                                   state=tk.DISABLED)
        self.btn_scale.pack(pady=5, padx=10, fill=tk.X)

        self.btn_measure = tk.Button(control_frame, text="3. 开始测量颗粒", command=self.start_measure_mode,
                                     state=tk.DISABLED)
        self.btn_measure.pack(pady=5, padx=10, fill=tk.X)

        self.btn_undo = tk.Button(control_frame, text="撤销上一个线段", command=self.undo_last,
                                  state=tk.DISABLED)
        self.btn_undo.pack(pady=5, padx=10, fill=tk.X)

        self.btn_finish = tk.Button(control_frame, text="4. 完成测量并生成报告", command=self.finish_measurement,
                                    state=tk.DISABLED)
        self.btn_finish.pack(pady=15, padx=10, fill=tk.X)

        self.info_label = tk.Label(control_frame, text="请先加载 SEM 图片。", wraplength=260,
                                   justify=tk.LEFT, bg='lightgray')
        self.info_label.pack(pady=20, padx=10)

        self.listbox = tk.Listbox(control_frame, height=12)
        self.listbox.pack(pady=5, padx=10, fill=tk.BOTH, expand=True)

        tk.Label(control_frame, text="单位：µm", bg='lightgray').pack(side=tk.BOTTOM, pady=5)

    # ---------- 图像加载与显示 ----------
    def load_image(self):
        file_path = filedialog.askopenfilename(
            title="选择 SEM 图片",
            filetypes=[("图片文件", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff"), ("所有文件", "*.*")]
        )
        if not file_path:
            return

        # 尝试打开图片
        try:
            self.raw_image = Image.open(file_path)
            self.raw_image.load()   # 强制加载，提前暴露问题
        except Exception as e:
            messagebox.showerror("图像加载失败", f"无法打开图片：\n{traceback.format_exc()}")
            return

        # 在显示图片前，先清空旧数据并重置界面状态
        self.mode = "idle"
        self.pixel_to_real = None
        self.scale_pixel_dist = None
        self.measured_lines = []
        self.undo_stack = []
        self.listbox.delete(0, tk.END)
        self.canvas.delete("all")
        self._update_buttons("idle")

        # 显示图片
        try:
            self._display_image()
        except Exception as e:
            messagebox.showerror("图像显示失败", f"显示图片时出错：\n{traceback.format_exc()}")
            return

        self.info_label.config(text="图片已加载。请点击“设置标尺”并沿着标尺画一条线。")

    def _display_image(self):
        if self.raw_image is None:
            return
        canvas_w = self.canvas.winfo_width()
        canvas_h = self.canvas.winfo_height()
        if canvas_w < 10:
            canvas_w = self.canvas_width
            canvas_h = self.canvas_height

        img_w, img_h = self.raw_image.size
        scale = min(canvas_w / img_w, canvas_h / img_h) * 0.95
        new_w = int(img_w * scale)
        new_h = int(img_h * scale)

        self.scale_factor = 1.0 / scale
        self.display_image = self.raw_image.resize((new_w, new_h), Image.Resampling.LANCZOS)
        self.tk_image = ImageTk.PhotoImage(self.display_image)

        self.offset_x = (canvas_w - new_w) // 2
        self.offset_y = (canvas_h - new_h) // 2

        self.canvas.delete("all")
        self.canvas.create_image(self.offset_x, self.offset_y, anchor=tk.NW, image=self.tk_image)

    # ---------- 模式切换 ----------
    def set_scale_mode(self):
        self.mode = "scale"
        self._update_buttons("scale")
        self.info_label.config(text="请在图片上沿着标尺画一条直线。\n（按下鼠标左键拖动，松开完成）")

    def start_measure_mode(self):
        if self.pixel_to_real is None:
            messagebox.showwarning("警告", "请先完成标尺设置！")
            return
        self.mode = "measure"
        self._update_buttons("measure")
        self.info_label.config(text="现在可以测量颗粒直径。\n在颗粒边缘拖动鼠标画线段。")

    def _update_buttons(self, mode):
        if mode == "idle":
            self.btn_scale.config(state=tk.NORMAL if self.raw_image else tk.DISABLED)
            self.btn_measure.config(state=tk.DISABLED)
            self.btn_undo.config(state=tk.DISABLED)
            self.btn_finish.config(state=tk.DISABLED)
        elif mode == "scale":
            self.btn_scale.config(state=tk.DISABLED)
            self.btn_measure.config(state=tk.DISABLED)
            self.btn_undo.config(state=tk.DISABLED)
            self.btn_finish.config(state=tk.DISABLED)
        elif mode == "measure":
            self.btn_scale.config(state=tk.DISABLED)
            self.btn_measure.config(state=tk.DISABLED)
            self.btn_undo.config(state=tk.NORMAL)
            self.btn_finish.config(state=tk.NORMAL)
        elif mode == "finished":
            self.btn_scale.config(state=tk.DISABLED)
            self.btn_measure.config(state=tk.DISABLED)
            self.btn_undo.config(state=tk.DISABLED)
            self.btn_finish.config(state=tk.DISABLED)

    # ---------- 鼠标事件 ----------
    def on_mouse_down(self, event):
        if self.mode not in ("scale", "measure"):
            return
        if not self._is_inside_image(event.x, event.y):
            return
        self.start_x, self.start_y = event.x, event.y
        color = "green" if self.mode == "scale" else "red"
        self.current_line = self.canvas.create_line(
            event.x, event.y, event.x, event.y, fill=color, width=2
        )

    def on_mouse_move(self, event):
        if self.current_line is None:
            return
        self.canvas.coords(self.current_line, self.start_x, self.start_y, event.x, event.y)

    def on_mouse_up(self, event):
        if self.current_line is None:
            return
        self.canvas.coords(self.current_line, self.start_x, self.start_y, event.x, event.y)

        pixel_len = self._compute_pixel_length(self.start_x, self.start_y, event.x, event.y)

        if self.mode == "scale":
            self.scale_pixel_dist = pixel_len
            self._finish_scale_mode()
        elif self.mode == "measure":
            self.measured_lines.append((self.current_line, pixel_len))
            self.undo_stack.append(self.current_line)
            real_len = pixel_len * self.pixel_to_real if self.pixel_to_real else 0
            self.listbox.insert(tk.END, f"颗粒 {len(self.measured_lines)}：{real_len:.3f} {self.scale_unit}")
            self.listbox.see(tk.END)

        self.current_line = None

    def _is_inside_image(self, x, y):
        if self.display_image is None:
            return False
        img_w, img_h = self.display_image.size
        return (self.offset_x <= x <= self.offset_x + img_w and
                self.offset_y <= y <= self.offset_y + img_h)

    def _compute_pixel_length(self, x1, y1, x2, y2):
        img_x1 = (x1 - self.offset_x) * self.scale_factor
        img_y1 = (y1 - self.offset_y) * self.scale_factor
        img_x2 = (x2 - self.offset_x) * self.scale_factor
        img_y2 = (y2 - self.offset_y) * self.scale_factor
        return np.sqrt((img_x2 - img_x1) ** 2 + (img_y2 - img_y1) ** 2)

    def _finish_scale_mode(self):
        if self.scale_pixel_dist is None or self.scale_pixel_dist < 1:
            messagebox.showwarning("警告", "标尺线段太短，请重画。")
            return

        real_str = simpledialog.askstring("标尺校准", "请输入标尺线段的真实长度：\n(例如 10 ，单位默认为 µm)")
        if not real_str:
            messagebox.showinfo("提示", "标尺设置已取消。")
            self.canvas.delete(self.current_line)
            self.mode = "idle"
            self._update_buttons("idle")
            return

        try:
            real_len = float(real_str)
        except ValueError:
            messagebox.showerror("错误", "请输入有效的数字！")
            self.canvas.delete(self.current_line)
            return

        if real_len <= 0:
            messagebox.showwarning("警告", "长度必须大于零。")
            self.canvas.delete(self.current_line)
            return

        self.scale_real_length = real_len
        self.pixel_to_real = self.scale_real_length / self.scale_pixel_dist
        self.info_label.config(
            text=f"标尺设置完成：{self.scale_pixel_dist:.1f} 像素 = {real_len} {self.scale_unit}\n"
                 f"换算比：{self.pixel_to_real:.4f} {self.scale_unit}/像素\n"
                 "请点击“开始测量颗粒”。"
        )
        self.mode = "idle"
        self._update_buttons("idle")
        self.btn_measure.config(state=tk.NORMAL)

    # ---------- 撤销 ----------
    def undo_last(self):
        if not self.undo_stack:
            messagebox.showinfo("提示", "没有可以撤销的测量线段。")
            return
        line_id = self.undo_stack.pop()
        self.canvas.delete(line_id)
        self.measured_lines = [(lid, pl) for lid, pl in self.measured_lines if lid != line_id]
        self.listbox.delete(0, tk.END)
        for i, (_, pl) in enumerate(self.measured_lines, start=1):
            real_len = pl * self.pixel_to_real
            self.listbox.insert(tk.END, f"颗粒 {i}：{real_len:.3f} {self.scale_unit}")

    # ---------- 完成并生成报告 ----------
    def finish_measurement(self):
        if not self.measured_lines:
            messagebox.showwarning("警告", "还没有测量任何颗粒！")
            return
        if self.pixel_to_real is None:
            messagebox.showerror("错误", "标尺未设置！")
            return

        diameters = np.array([pl * self.pixel_to_real for _, pl in self.measured_lines])

        mean_d = np.mean(diameters)
        median_d = np.median(diameters)
        std_d = np.std(diameters, ddof=1)
        d10 = np.percentile(diameters, 10)
        d90 = np.percentile(diameters, 90)

        stats_text = (
            f"颗粒总数：{len(diameters)}\n"
            f"平均粒径：{mean_d:.3f} {self.scale_unit}\n"
            f"中位数粒径 (D50)：{median_d:.3f} {self.scale_unit}\n"
            f"D10：{d10:.3f} {self.scale_unit}\n"
            f"D90：{d90:.3f} {self.scale_unit}\n"
            f"标准差：{std_d:.3f} {self.scale_unit}"
        )

        self._plot_distribution(diameters, stats_text)

    def _plot_distribution(self, diameters, stats_text):
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial Unicode MS']
        plt.rcParams['axes.unicode_minus'] = False

        fig, ax = plt.subplots(figsize=(8, 6))
        n, bins, patches = ax.hist(diameters, bins='auto', edgecolor='black', alpha=0.7,
                                   color='steelblue', density=False)
        ax.set_xlabel(f"粒径 ({self.scale_unit})", fontsize=12)
        ax.set_ylabel("频数", fontsize=12)
        ax.set_title("粒径分布直方图", fontsize=14)
        ax.grid(True, linestyle='--', alpha=0.5)

        props = dict(boxstyle='round', facecolor='wheat', alpha=0.5)
        ax.text(0.98, 0.97, stats_text.replace('\n', '\n'), transform=ax.transAxes,
                fontsize=10, verticalalignment='top', horizontalalignment='right', bbox=props)

        plt.tight_layout()
        plt.show()

# ---------- 程序入口 ----------
if __name__ == "__main__":
    root = tk.Tk()
    app = ParticleSizerApp(root)
    root.mainloop()
