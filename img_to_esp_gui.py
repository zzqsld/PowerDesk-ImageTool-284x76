import io
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageFilter, ImageTk


TARGET_W = 284
TARGET_H = 76
TARGET_RATIO = TARGET_W / TARGET_H
MAX_BYTES_DEFAULT = 6 * 1024
PAD_COLOR_DEFAULT = "#000000"
PREVIEW_SCALE = 2

ALGO_LABEL_TO_KEY = {
    "均衡(推荐)": "BALANCED",
    "照片保真": "PHOTO",
    "线稿清晰": "LINE_ART",
    "像素合并": "PIXEL_MERGE",
}


class ImageScalerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("ESP32 背景图缩放工具 (284x76 <= 6KB)")
        self.root.geometry("1180x760")

        self.image_path = ""
        self.base_img = None
        self.src_img = None
        self.display_img = None
        self.tk_img = None
        self.preview_tk_img = None
        self.content_scale = 1.0

        self.canvas_w = 900
        self.canvas_h = 620
        self.fit_scale = 1.0
        self.scale_to_canvas = 1.0
        self.view_zoom = 1.0
        self.pan_x = 0
        self.pan_y = 0
        self.offset_x = 0
        self.offset_y = 0

        self.selection = None  # (x1, y1, x2, y2) in source image coordinates
        self.last_output_img = None
        self.drag_mode = None
        self.drag_start = None
        self.start_selection = None
        self.pan_start = None

        self._build_ui()
        self._load_workspace_images()

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=8)
        main.pack(fill="both", expand=True)

        left = ttk.Frame(main)
        left.pack(side="left", fill="both", expand=True)

        right = ttk.LabelFrame(main, text="导出设置", padding=10)
        right.pack(side="right", fill="y")

        top_bar = ttk.Frame(left)
        top_bar.pack(fill="x", pady=(0, 8))

        ttk.Button(top_bar, text="打开图片", command=self.open_image_dialog).pack(side="left")
        ttk.Button(top_bar, text="重置选区", command=self.reset_selection).pack(side="left", padx=6)

        self.path_var = tk.StringVar(value="未加载图片")
        ttk.Label(top_bar, textvariable=self.path_var).pack(side="left", padx=8)

        self.canvas = tk.Canvas(left, width=self.canvas_w, height=self.canvas_h, bg="#1f1f1f", highlightthickness=1)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<ButtonPress-3>", self.on_pan_press)
        self.canvas.bind("<B3-Motion>", self.on_pan_drag)
        self.canvas.bind("<ButtonRelease-3>", self.on_pan_release)
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)

        info = ttk.Label(
            left,
            text=(
                "操作: 选区固定为 284x76 像素；左键可放置/拖动选区。"
                " 原图缩放会改变实际内容大小；右键拖动画布平移，滚轮缩放原图视图。"
                " 实际导出效果以右侧 284x76 实时预览为准。"
            ),
        )
        info.pack(fill="x", pady=(6, 0))

        ttk.Label(right, text="原图内容缩放(影响导出)").pack(anchor="w")
        content_line = ttk.Frame(right)
        content_line.pack(anchor="w", fill="x", pady=(2, 8))
        self.content_zoom_var = tk.DoubleVar(value=100.0)
        self.content_zoom_scale = ttk.Scale(
            content_line,
            from_=5,
            to=300,
            variable=self.content_zoom_var,
            command=self.on_content_zoom_slider,
        )
        self.content_zoom_scale.pack(side="left", fill="x", expand=True)
        self.content_zoom_label_var = tk.StringVar(value="100%")
        ttk.Label(content_line, textvariable=self.content_zoom_label_var, width=6).pack(side="left", padx=(6, 0))

        ttk.Label(right, text="原图视图缩放").pack(anchor="w")
        zoom_line = ttk.Frame(right)
        zoom_line.pack(anchor="w", fill="x", pady=(2, 8))
        self.zoom_var = tk.DoubleVar(value=100.0)
        self.zoom_scale = ttk.Scale(zoom_line, from_=20, to=500, variable=self.zoom_var, command=self.on_zoom_slider)
        self.zoom_scale.pack(side="left", fill="x", expand=True)
        self.zoom_label_var = tk.StringVar(value="100%")
        ttk.Label(zoom_line, textvariable=self.zoom_label_var, width=6).pack(side="left", padx=(6, 0))
        ttk.Button(right, text="重置视图", command=self.reset_view).pack(anchor="w", pady=(0, 10))

        self.mode_var = tk.StringVar(value="region")
        ttk.Label(right, text="缩放模式").pack(anchor="w")
        ttk.Radiobutton(right, text="手动区域缩放", value="region", variable=self.mode_var).pack(anchor="w", pady=(2, 0))
        ttk.Radiobutton(right, text="整图等比缩放(无裁剪)", value="fit", variable=self.mode_var).pack(anchor="w", pady=(2, 8))

        ttk.Label(right, text="压缩算法").pack(anchor="w")
        self.algo_var = tk.StringVar(value="均衡(推荐)")
        algo_box = ttk.Combobox(right, textvariable=self.algo_var, width=18, state="readonly")
        algo_box["values"] = tuple(ALGO_LABEL_TO_KEY.keys())
        algo_box.pack(anchor="w", pady=(2, 6))

        self.pixel_block_row = ttk.Frame(right)
        self.pixel_block_row.pack(anchor="w", fill="x", pady=(0, 10))
        ttk.Label(self.pixel_block_row, text="像素合并块").pack(side="left")
        self.pixel_block_var = tk.StringVar(value="2")
        ttk.Spinbox(self.pixel_block_row, from_=1, to=12, width=5, textvariable=self.pixel_block_var).pack(side="left", padx=(8, 0))

        ttk.Label(right, text="质量优先度").pack(anchor="w")
        quality_line = ttk.Frame(right)
        quality_line.pack(anchor="w", fill="x", pady=(2, 10))
        self.quality_pref_var = tk.DoubleVar(value=60.0)
        self.quality_scale = ttk.Scale(
            quality_line,
            from_=0,
            to=100,
            variable=self.quality_pref_var,
            command=self.on_quality_slider,
        )
        self.quality_scale.pack(side="left", fill="x", expand=True)
        self.quality_label_var = tk.StringVar(value="60%")
        ttk.Label(quality_line, textvariable=self.quality_label_var, width=6).pack(side="left", padx=(6, 0))
        ttk.Label(right, text="0%=体积优先, 100%=质量优先", foreground="#707070").pack(anchor="w", pady=(0, 8))
        ttk.Label(right, text="原图内容缩放最小可到 5%", foreground="#707070").pack(anchor="w", pady=(0, 8))

        ttk.Label(right, text=f"实时预览 ({TARGET_W}x{TARGET_H} 像素)").pack(anchor="w")
        self.preview_canvas = tk.Canvas(
            right,
            width=TARGET_W * PREVIEW_SCALE,
            height=TARGET_H * PREVIEW_SCALE,
            bg="#101010",
            highlightthickness=1,
        )
        self.preview_canvas.pack(anchor="w", pady=(4, 10))

        ttk.Button(right, text="导出 284x76", command=self.export_image).pack(fill="x")

        self.status_var = tk.StringVar(value="等待加载图片")
        ttk.Label(right, textvariable=self.status_var, wraplength=240).pack(anchor="w", pady=(12, 0))

        self.mode_var.trace_add("write", self._on_preview_related_change)
        self.algo_var.trace_add("write", self._on_preview_related_change)
        self.pixel_block_var.trace_add("write", self._on_preview_related_change)
        self._update_algo_dependent_ui()

    def _load_workspace_images(self):
        cwd = os.getcwd()
        candidates = []
        for name in os.listdir(cwd):
            if name.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".webp")):
                candidates.append(os.path.join(cwd, name))
        if candidates:
            self.load_image(candidates[0])

    def open_image_dialog(self):
        path = filedialog.askopenfilename(
            title="选择图片",
            filetypes=[("Image Files", "*.png;*.jpg;*.jpeg;*.bmp;*.webp"), ("All Files", "*.*")],
        )
        if path:
            self.load_image(path)

    def load_image(self, path: str):
        try:
            img = Image.open(path).convert("RGB")
        except Exception as e:
            messagebox.showerror("打开失败", f"无法打开图片: {e}")
            return

        self.image_path = path
        self.base_img = img
        self.content_scale = 1.0
        self.content_zoom_var.set(100.0)
        self.content_zoom_label_var.set("100%")
        self.view_zoom = 1.0
        self.zoom_var.set(100.0)
        self.zoom_label_var.set("100%")
        self.pan_x = 0
        self.pan_y = 0
        self.path_var.set(path)
        self._rebuild_scaled_image(keep_selection_center=False)
        self.draw()
        self.status_var.set(f"已加载: {os.path.basename(path)} ({img.width}x{img.height})")

    def _rebuild_scaled_image(self, keep_selection_center=True, previous_scale=None):
        if not self.base_img:
            return

        old_scale = previous_scale if previous_scale is not None else self.content_scale
        center_x = None
        center_y = None
        if keep_selection_center and self.selection and self.src_img and old_scale > 0:
            x1, y1, x2, y2 = self.selection
            center_x = (x1 + x2) / 2 / old_scale
            center_y = (y1 + y2) / 2 / old_scale

        sw = max(1, int(self.base_img.width * self.content_scale))
        sh = max(1, int(self.base_img.height * self.content_scale))
        self.src_img = self.base_img.resize((sw, sh), Image.Resampling.LANCZOS)

        if center_x is None or center_y is None:
            self._make_default_selection()
            return

        new_cx = int(center_x * self.content_scale)
        new_cy = int(center_y * self.content_scale)
        sel_w = min(TARGET_W, self.src_img.width)
        sel_h = min(TARGET_H, self.src_img.height)
        self.selection = self._fixed_selection_at(new_cx - sel_w // 2, new_cy - sel_h // 2)

    def _setup_display_image(self):
        if not self.src_img:
            return
        sw, sh = self.src_img.size

        # Keep display mapping stable by fitting against the original image size.
        # This prevents selection box inflation when content scale is reduced.
        if self.base_img:
            bw, bh = self.base_img.size
            self.fit_scale = min(self.canvas_w / bw, self.canvas_h / bh)
        else:
            self.fit_scale = min(self.canvas_w / sw, self.canvas_h / sh)

        self.scale_to_canvas = self.fit_scale * self.view_zoom
        dw = max(1, int(sw * self.scale_to_canvas))
        dh = max(1, int(sh * self.scale_to_canvas))

        if dw <= self.canvas_w:
            self.pan_x = 0
        else:
            base_x = (self.canvas_w - dw) // 2
            min_pan_x = self.canvas_w - dw - base_x
            max_pan_x = -base_x
            self.pan_x = max(min_pan_x, min(max_pan_x, self.pan_x))

        if dh <= self.canvas_h:
            self.pan_y = 0
        else:
            base_y = (self.canvas_h - dh) // 2
            min_pan_y = self.canvas_h - dh - base_y
            max_pan_y = -base_y
            self.pan_y = max(min_pan_y, min(max_pan_y, self.pan_y))

        self.offset_x = (self.canvas_w - dw) // 2 + int(self.pan_x)
        self.offset_y = (self.canvas_h - dh) // 2 + int(self.pan_y)
        self.display_img = self.src_img.resize((dw, dh), Image.Resampling.LANCZOS)
        self.tk_img = ImageTk.PhotoImage(self.display_img)

    def _make_default_selection(self):
        if not self.src_img:
            return
        w, h = self.src_img.size
        sel_w = min(TARGET_W, w)
        sel_h = min(TARGET_H, h)
        x1 = (w - sel_w) // 2
        y1 = (h - sel_h) // 2
        self.selection = (x1, y1, x1 + sel_w, y1 + sel_h)

    def draw(self):
        self._setup_display_image()
        self.canvas.delete("all")
        if self.tk_img is None:
            self.update_preview()
            return

        self.canvas.create_image(self.offset_x, self.offset_y, image=self.tk_img, anchor="nw")

        if self.selection:
            x1, y1, x2, y2 = self.selection
            cx1, cy1 = self.src_to_canvas(x1, y1)
            cx2, cy2 = self.src_to_canvas(x2, y2)

            self.canvas.create_rectangle(cx1, cy1, cx2, cy2, outline="#00e6a8", width=2)

            self.canvas.create_text(
                cx1 + 6,
                cy1 + 6,
                anchor="nw",
                fill="#00e6a8",
                text=f"选区: {x2 - x1}x{y2 - y1}px",
            )

        self.update_preview()

    def _on_preview_related_change(self, *_args):
        self._update_algo_dependent_ui()
        self.update_preview()

    def _update_algo_dependent_ui(self):
        if not hasattr(self, "pixel_block_row"):
            return
        is_pixel_merge = self.algo_var.get().strip() == "像素合并"
        if is_pixel_merge:
            if not self.pixel_block_row.winfo_ismapped():
                self.pixel_block_row.pack(anchor="w", fill="x", pady=(0, 10))
        else:
            if self.pixel_block_row.winfo_ismapped():
                self.pixel_block_row.pack_forget()

    def on_content_zoom_slider(self, _value):
        if not self.base_img:
            return
        prev_scale = self.content_scale
        percent = self.content_zoom_var.get()
        self.content_scale = max(0.05, min(3.0, percent / 100.0))
        self.content_zoom_label_var.set(f"{int(percent)}%")
        self._rebuild_scaled_image(keep_selection_center=True, previous_scale=prev_scale)
        self.draw()

    def reset_view(self):
        self.view_zoom = 1.0
        self.pan_x = 0
        self.pan_y = 0
        self.zoom_var.set(100.0)
        self.zoom_label_var.set("100%")
        self.draw()

    def on_zoom_slider(self, _value):
        if not self.src_img:
            return
        zoom_percent = self.zoom_var.get()
        self.view_zoom = max(0.2, min(5.0, zoom_percent / 100.0))
        self.zoom_label_var.set(f"{int(zoom_percent)}%")
        self.draw()

    def on_mouse_wheel(self, event):
        if not self.src_img:
            return
        step = 5
        current = self.zoom_var.get()
        if event.delta > 0:
            new_val = min(500.0, current + step)
        else:
            new_val = max(20.0, current - step)
        self.zoom_var.set(new_val)
        self.on_zoom_slider(None)

    def src_to_canvas(self, x, y):
        cx = int(round(x * self.scale_to_canvas + self.offset_x))
        cy = int(round(y * self.scale_to_canvas + self.offset_y))
        return cx, cy

    def canvas_to_src(self, cx, cy):
        if not self.src_img:
            return 0, 0
        x = int(round((cx - self.offset_x) / self.scale_to_canvas))
        y = int(round((cy - self.offset_y) / self.scale_to_canvas))
        x = max(0, min(self.src_img.width - 1, x))
        y = max(0, min(self.src_img.height - 1, y))
        return x, y

    def clamp_rect(self, x1, y1, x2, y2):
        if not self.src_img:
            return x1, y1, x2, y2
        w, h = self.src_img.size
        x1 = max(0, min(x1, w - 1))
        y1 = max(0, min(y1, h - 1))
        x2 = max(1, min(x2, w))
        y2 = max(1, min(y2, h))
        if x2 <= x1:
            x2 = min(w, x1 + 1)
        if y2 <= y1:
            y2 = min(h, y1 + 1)
        return x1, y1, x2, y2

    def _point_in_selection(self, x, y):
        if not self.selection:
            return False
        x1, y1, x2, y2 = self.selection
        return x1 <= x <= x2 and y1 <= y <= y2

    def _fixed_selection_at(self, left_x, top_y):
        if not self.src_img:
            return None
        w, h = self.src_img.size
        sel_w = min(TARGET_W, w)
        sel_h = min(TARGET_H, h)
        x1 = max(0, min(left_x, w - sel_w))
        y1 = max(0, min(top_y, h - sel_h))
        return (x1, y1, x1 + sel_w, y1 + sel_h)

    def on_press(self, event):
        if not self.src_img:
            return
        x, y = self.canvas_to_src(event.x, event.y)
        self.drag_start = (x, y)
        self.start_selection = self.selection

        if self.selection and self._point_in_selection(x, y):
            self.drag_mode = "move"
        else:
            self.drag_mode = "new"
            sel_w = min(TARGET_W, self.src_img.width)
            sel_h = min(TARGET_H, self.src_img.height)
            self.selection = self._fixed_selection_at(x - sel_w // 2, y - sel_h // 2)
            self.draw()

    def on_drag(self, event):
        if not self.src_img or not self.drag_mode or not self.drag_start:
            return
        x, y = self.canvas_to_src(event.x, event.y)

        if self.drag_mode == "new":
            sel_w = min(TARGET_W, self.src_img.width)
            sel_h = min(TARGET_H, self.src_img.height)
            self.selection = self._fixed_selection_at(x - sel_w // 2, y - sel_h // 2)

        elif self.drag_mode == "move":
            if not self.start_selection:
                return
            sx, sy = self.drag_start
            ox1, oy1, ox2, oy2 = self.start_selection
            dx, dy = x - sx, y - sy
            nw = ox2 - ox1
            nh = oy2 - oy1
            nx1 = ox1 + dx
            ny1 = oy1 + dy
            if nx1 < 0:
                nx1 = 0
            if ny1 < 0:
                ny1 = 0
            if nx1 + nw > self.src_img.width:
                nx1 = self.src_img.width - nw
            if ny1 + nh > self.src_img.height:
                ny1 = self.src_img.height - nh
            self.selection = (nx1, ny1, nx1 + nw, ny1 + nh)

        self.draw()

    def on_release(self, _event):
        self.drag_mode = None
        self.drag_start = None
        self.start_selection = None

    def on_pan_press(self, event):
        self.pan_start = (event.x, event.y, self.pan_x, self.pan_y)

    def on_pan_drag(self, event):
        if not self.src_img or not self.pan_start:
            return
        sx, sy, ox, oy = self.pan_start
        self.pan_x = ox + (event.x - sx)
        self.pan_y = oy + (event.y - sy)
        self.draw()

    def on_pan_release(self, _event):
        self.pan_start = None

    def reset_selection(self):
        if not self.src_img:
            return
        self._make_default_selection()
        self.draw()

    def _fit_full_image(self):
        if not self.src_img:
            return None

        dst = Image.new("RGB", (TARGET_W, TARGET_H), PAD_COLOR_DEFAULT)
        ratio = min(TARGET_W / self.src_img.width, TARGET_H / self.src_img.height)
        nw = max(1, int(self.src_img.width * ratio))
        nh = max(1, int(self.src_img.height * ratio))
        resized = self.src_img.resize((nw, nh), Image.Resampling.LANCZOS)
        x = (TARGET_W - nw) // 2
        y = (TARGET_H - nh) // 2
        dst.paste(resized, (x, y))
        return dst

    def _region_resize(self):
        if not self.src_img or not self.selection:
            return None
        x1, y1, x2, y2 = self.selection
        crop = self.src_img.crop((x1, y1, x2, y2))
        return crop.resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)

    def _apply_pipeline(self, img: Image.Image):
        algo = ALGO_LABEL_TO_KEY.get(self.algo_var.get().strip(), "BALANCED")
        out = img.convert("RGB")

        if algo == "PHOTO":
            out = out.filter(ImageFilter.GaussianBlur(radius=0.2))
            out = out.filter(ImageFilter.UnsharpMask(radius=1.0, percent=120, threshold=3))
            return out

        if algo == "LINE_ART":
            out = out.filter(ImageFilter.UnsharpMask(radius=1.2, percent=180, threshold=1))
            out = out.quantize(colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG).convert("RGB")
            return out

        if algo == "PIXEL_MERGE":
            try:
                block = int(self.pixel_block_var.get().strip())
            except Exception:
                block = 2
            block = max(1, min(12, block))
            if block > 1:
                sw = max(1, TARGET_W // block)
                sh = max(1, TARGET_H // block)
                # Box downsample approximates averaging neighboring pixels, then nearest upsample keeps merged blocks.
                out = out.resize((sw, sh), Image.Resampling.BOX).resize((TARGET_W, TARGET_H), Image.Resampling.NEAREST)
            return out

        # BALANCED
        out = out.filter(ImageFilter.GaussianBlur(radius=0.15))
        out = out.filter(ImageFilter.UnsharpMask(radius=1.0, percent=140, threshold=2))
        return out

    def _current_output_image(self):
        if not self.src_img:
            return None
        if self.mode_var.get() == "fit":
            base = self._fit_full_image()
        else:
            base = self._region_resize()
        if base is None:
            return None
        return self._apply_pipeline(base)

    def _get_output_image_strict(self):
        out = self._current_output_image()
        if out is None:
            return None
        if out.size != (TARGET_W, TARGET_H):
            out = out.resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
        return out

    def update_preview(self):
        if not hasattr(self, "preview_canvas"):
            return

        self.preview_canvas.delete("all")
        out_img = self._get_output_image_strict()
        self.last_output_img = out_img
        if out_img is None:
            self.preview_canvas.create_text(
                (TARGET_W * PREVIEW_SCALE) // 2,
                (TARGET_H * PREVIEW_SCALE) // 2,
                text="无预览",
                fill="#b0b0b0",
            )
            return

        preview_img = out_img.resize((TARGET_W * PREVIEW_SCALE, TARGET_H * PREVIEW_SCALE), Image.Resampling.NEAREST)
        self.preview_tk_img = ImageTk.PhotoImage(preview_img)
        self.preview_canvas.create_image(0, 0, image=self.preview_tk_img, anchor="nw")
        self.preview_canvas.create_text(
            6,
            6,
            anchor="nw",
            fill="#00e6a8",
            text=f"{TARGET_W}x{TARGET_H}px",
        )

    def _encode_png_candidates(self, img: Image.Image):
        candidates = []
        algo = ALGO_LABEL_TO_KEY.get(self.algo_var.get().strip(), "BALANCED")
        if algo == "PHOTO":
            palette_steps = (256, 192, 128, 96, 64)
        elif algo == "LINE_ART":
            palette_steps = (128, 96, 64, 48, 32, 24, 16)
        elif algo == "PIXEL_MERGE":
            palette_steps = (64, 48, 32, 24, 16)
        else:
            palette_steps = (256, 160, 128, 96, 64, 48, 32)

        for colors in palette_steps:
            for dither, dname in ((Image.Dither.NONE, "nd"), (Image.Dither.FLOYDSTEINBERG, "fs")):
                pal = img.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=dither)
                buff = io.BytesIO()
                pal.save(buff, format="PNG", optimize=True, compress_level=9)
                data = buff.getvalue()
                qloss = (256 - colors) / 256.0 + (0.04 if dname == "nd" else 0.0)
                candidates.append((data, f"PNG({colors}色,{dname})", qloss))
        return candidates

    def _encode_jpg_candidates(self, img: Image.Image):
        candidates = []
        rgb = img.convert("RGB")
        for q in (95, 85, 75, 65, 55, 45, 35, 25):
            buff = io.BytesIO()
            # Use baseline JPEG (non-progressive) for better compatibility on embedded decoders.
            rgb.save(
                buff,
                format="JPEG",
                quality=q,
                progressive=False,
                optimize=False,
                subsampling=2,
            )
            data = buff.getvalue()
            if not self._is_compatible_jpeg(data):
                continue
            qloss = (100 - q) / 100.0
            candidates.append((data, f"JPG(q={q})", qloss))

        # Fallback path, still baseline but with optimize enabled for tighter size.
        if not candidates:
            for q in (85, 75, 65, 55, 45, 35):
                buff = io.BytesIO()
                rgb.save(
                    buff,
                    format="JPEG",
                    quality=q,
                    progressive=False,
                    optimize=True,
                    subsampling=2,
                )
                data = buff.getvalue()
                if not self._is_compatible_jpeg(data):
                    continue
                qloss = (100 - q) / 100.0
                candidates.append((data, f"JPG(opt,q={q})", qloss))

        return candidates

    def _is_compatible_jpeg(self, data: bytes):
        if not data or len(data) < 4:
            return False
        # SOI ... EOI
        if not (data.startswith(b"\xFF\xD8") and data.endswith(b"\xFF\xD9")):
            return False
        # Baseline SOF0 marker is FF C0; progressive SOF2 is FF C2.
        if b"\xFF\xC2" in data:
            return False
        return b"\xFF\xC0" in data

    def _pick_best(self, img: Image.Image, max_bytes: int, fmt: str):
        candidate_list = []
        if fmt in ("AUTO", "PNG"):
            candidate_list.extend(self._encode_png_candidates(img))
        if fmt in ("AUTO", "JPG"):
            candidate_list.extend(self._encode_jpg_candidates(img))

        if not candidate_list:
            raise ValueError("无可用编码格式")

        under = [(d, n, qloss) for d, n, qloss in candidate_list if len(d) <= max_bytes]
        if under:
            quality_pref = max(0.0, min(1.0, self.quality_pref_var.get() / 100.0))
            weighted = []
            for data, name, qloss in under:
                size_norm = len(data) / max_bytes
                score = (1.0 - quality_pref) * size_norm + quality_pref * qloss
                weighted.append((score, data, name))
            weighted.sort(key=lambda x: x[0])
            _, best_data, best_name = weighted[0]
            return (best_data, best_name), True

        candidate_list.sort(key=lambda x: len(x[0]))
        d, n, _ = candidate_list[0]
        return (d, n), False

    def on_quality_slider(self, _value):
        self.quality_label_var.set(f"{int(self.quality_pref_var.get())}%")
        self.update_preview()

    def export_image(self):
        if not self.src_img:
            messagebox.showwarning("提示", "请先加载图片")
            return
        max_bytes = MAX_BYTES_DEFAULT

        out_img = self.last_output_img if self.last_output_img is not None else self._get_output_image_strict()

        if out_img is None:
            messagebox.showerror("错误", "生成图片失败")
            return

        fmt = "JPG"
        try:
            (data, method), ok = self._pick_best(out_img, max_bytes, fmt)
        except Exception as e:
            messagebox.showerror("编码失败", str(e))
            return

        ext = ".jpg"
        default_name = f"esp_bg_284x76{ext}"
        save_path = filedialog.asksaveasfilename(
            title="保存图片",
            defaultextension=ext,
            initialfile=default_name,
            filetypes=[("JPEG", "*.jpg;*.jpeg"), ("All Files", "*.*")],
        )
        if not save_path:
            return

        with open(save_path, "wb") as f:
            f.write(data)

        size_kb = len(data) / 1024
        algo = self.algo_var.get().strip()
        msg = (
            f"导出完成: {save_path}\n尺寸: {TARGET_W}x{TARGET_H} px\n大小: {size_kb:.2f}KB"
            f"\n编码: {method} (Baseline JPEG)\n算法: {algo}"
        )
        if ok:
            msg += "\n结果已满足大小限制"
        else:
            msg += "\n注意: 没有候选能压到限制以内，已导出最小结果"
        self.status_var.set(msg.replace("\n", " | "))
        messagebox.showinfo("完成", msg)


def main():
    root = tk.Tk()
    app = ImageScalerApp(root)
    app.draw()
    root.mainloop()


if __name__ == "__main__":
    main()