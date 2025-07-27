import os, json, time, threading, tkinter as tk
from tkinter import ttk
import tkinter.messagebox
from pynput import keyboard, mouse
from datetime import datetime
import math
from functools import partial
import pystray
from PIL import Image, ImageDraw

class KeyMouseTracker:
    def __init__(self):
        self.data_folder = os.path.join(os.getenv('APPDATA'), 'KeyMouseTracker')
        if not os.path.exists(self.data_folder):
            os.makedirs(self.data_folder)
        self.data_file = os.path.join(self.data_folder, "key_mouse_stats.json")
        self.load_data()
        self.load_heatmap_settings()
        self.running = True
        self.keyboard_listener = None
        self.mouse_listener = None
        self.root = None
        self.tray_icon = None
        self.create_tray_icon()
        self.start_time = datetime.now()
        self.last_update_time = datetime.now()
        self.last_save_time = datetime.now()
        self.mouse_pos = None
        self.total_distance = 0
        self.movement_count = 0
        self.movement_times = []
        self.tracked_keys = set()
        self.pressed_keys = {}
        self.keyboard_layout = {
            "row1": ["esc", "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12", "print_screen",
                     "scroll_lock", "pause"],
            "row2": ["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "backspace", "insert", "home",
                     "page_up"],
            "row3": ["tab", "q", "w", "e", "r", "t", "y", "u", "i", "o", "p", "[", "]", "\\", "delete", "end",
                     "page_down"],
            "row4": ["caps_lock", "a", "s", "d", "f", "g", "h", "j", "k", "l", ";", "'", "enter", "up_arrow"],
            "row5": ["shift", "z", "x", "c", "v", "b", "n", "m", ",", ".", "/", "shift_r", "left_arrow", "down_arrow",
                     "right_arrow"],
            "row6": ["ctrl", "cmd", "alt", "space", "alt_gr", "menu", "ctrl_r", "num_lock"],
        }
        self.display_names = {
            "esc": "Esc", "backspace": "⌫", "tab": "Tab", "caps_lock": "Caps", "num_lock": "Num",
            "enter": "Enter", "shift": "Shift", "shift_r": "Shift", "ctrl": "Ctrl", "numpad_enter": "Enter",
            "ctrl_r": "Ctrl", "alt": "Alt", "alt_gr": "Alt", "space": "Space", "menu": "Menu", "cmd": "Win",
            "up_arrow": "↑", "down_arrow": "↓", "left_arrow": "←", "right_arrow": "→", "print_screen": "PrtSc",
            "scroll_lock": "ScrLk", "pause": "Pause", "insert": "Ins", "home": "Home", "page_up": "PgUp",
            "delete": "Del", "end": "End", "page_down": "PgDn", "numpad_divide": "÷", "numpad_multiply": "×",
            "numpad_subtract": "-", "numpad_add": "+", "numpad_decimal": ".", "numpad_0": "0", "numpad_1": "1",
            "numpad_2": "2", "numpad_3": "3", "numpad_4": "4", "numpad_5": "5", "numpad_6": "6", "numpad_7": "7",
            "numpad_8": "8", "numpad_9": "9", "`": "`", "-": "-", "=": "=", "[": "[", "]": "]", "\\": "\\",
            ";": ";", "'": "'", ",": ",", ".": ".", "/": "/"
        }
        for i in range(1, 25):
            self.display_names[f"f{i}"] = f"F{i}"
        self.create_gui()
        self.root.update_idletasks()
        self.dpi = self.root.winfo_fpixels('1i')
        self.pixel_to_meter = 0.0254 / self.dpi
        self.start_listeners()

    def generate_16x16_bmp_monochrome(self):
        img = Image.new('1', (16, 16), color=0)
        draw = ImageDraw.Draw(img)
        return img

    def create_tray_icon(self):
        menu = (
            pystray.MenuItem('Show', self.restore_window, default=True),
            pystray.MenuItem('Save', self.save_data),
            pystray.MenuItem('Exit', self.exit_app)
        )

        icon_image = self.generate_16x16_bmp_monochrome()
        self.tray_icon = pystray.Icon("KeyMouseTracker", icon_image, "KeyMouseTracker", menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def restore_window(self, icon=None, item=None):
        """Восстановить окно из трея"""
        self.root.deiconify()

    def exit_app(self, icon=None, item=None):
        """Завершить работу"""
        self.running = False
        if self.keyboard_listener:
            self.keyboard_listener.stop()
        if self.mouse_listener:
            self.mouse_listener.stop()
        self.save_data()
        self.tray_icon.stop()  # Остановить иконку трея
        self.root.destroy()  # Закрыть окно
    def load_data(self):
        self.stats = {
            "keyboard": {"total_count": 0, "keys": {}, "daily": {}},
            "mouse": {"total_count": 0, "left_click": 0, "right_click": 0, "middle_click": 0,
                      "scroll_up": 0, "scroll_down": 0, "distance_meters": 0, "movements": 0, "daily": {}}
        }
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    self.stats = json.load(f)
                    if "keys" not in self.stats["keyboard"]:
                        self.stats["keyboard"]["keys"] = {}
                    if "scroll_up" not in self.stats["mouse"]:
                        self.stats["mouse"]["scroll_up"] = 0
                    if "scroll_down" not in self.stats["mouse"]:
                        self.stats["mouse"]["scroll_down"] = 0
                    if "distance_meters" not in self.stats["mouse"]:
                        self.stats["mouse"]["distance_meters"] = 0
                    if "movements" not in self.stats["mouse"]:
                        self.stats["mouse"]["movements"] = 0
            except json.JSONDecodeError:
                print("Error reading stats file. Using defaults.")

    def save_data(self):
        with open(self.data_file, "w", encoding="utf-8") as f:
            json.dump(self.stats, f, ensure_ascii=False, indent=2)
        self.last_save_time = datetime.now()

    def get_today_str(self):
        return datetime.now().strftime("%Y-%m-%d")

    def update_daily_stats(self):
        today = self.get_today_str()
        if today not in self.stats["keyboard"]["daily"]:
            self.stats["keyboard"]["daily"][today] = {"total": 0, "keys": {}}
        if today not in self.stats["mouse"]["daily"]:
            self.stats["mouse"]["daily"][today] = {
                "total": 0, "left_click": 0, "right_click": 0, "middle_click": 0,
                "scroll_up": 0, "scroll_down": 0, "distance_meters": 0, "movements": 0
            }

    def load_heatmap_settings(self):
        """Загрузка настроек тепловой карты"""
        self.heatmap_settings = {
            'color_scheme': 'red_green',
            'intensity': 1.0,
            'show_percent': True,
            'show_count': True
        }

        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if "heatmap_settings" in data:
                        self.heatmap_settings.update(data["heatmap_settings"])
            except json.JSONDecodeError:
                pass

    def save_heatmap_settings(self):
        """Сохранение настроек тепловой карты"""
        self.stats["heatmap_settings"] = self.heatmap_settings
        self.save_data()

    def get_key_name(self, key):
        try:
            if hasattr(key, 'name') and key.name:
                name = key.name.lower()
                if name in ['ctrl_l', 'ctrl_r']:
                    return 'ctrl' if name == 'ctrl_l' else 'ctrl_r'
                elif name in ['alt_l', 'alt_r']:
                    return 'alt' if name == 'alt_l' else 'alt_gr'
                elif name in ['cmd', 'cmd_r']:
                    return 'cmd'
                elif name in ['shift', 'shift_r']:
                    return 'shift' if name == 'shift' else 'shift_r'
                elif name in ['left', 'right', 'up', 'down']:
                    return f"{name}_arrow"
                elif name == 'num_lock':
                    return 'num_lock'
                elif name.startswith('f') and name[1:].isdigit():
                    num = int(name[1:])
                    if 1 <= num <= 24:
                        return name
                elif name.startswith('media_'):
                    return name
                elif name in ['print_screen', 'scroll_lock', 'pause', 'insert', 'delete', 'home', 'end', 'page_up',
                              'page_down']:
                    return name
                return name
            elif hasattr(key, 'vk'):
                vk = key.vk
                if vk == 96:
                    return '`'
                elif 97 <= vk <= 105:
                    return str(vk - 96)
                elif vk == 8:
                    return 'backspace'
                elif vk == 9:
                    return 'tab'
                elif vk == 13:
                    return 'enter'
                elif vk == 20:
                    return 'caps_lock'
                elif vk == 16:
                    return 'shift'
                elif vk == 17:
                    return 'ctrl'
                elif vk == 18:
                    return 'alt'
                elif vk == 32:
                    return 'space'
                elif vk == 46:
                    return 'delete'
                elif vk == 45:
                    return 'insert'
                elif vk == 36:
                    return 'home'
                elif vk == 35:
                    return 'end'
                elif vk == 33:
                    return 'page_up'
                elif vk == 34:
                    return 'page_down'
                elif 112 <= vk <= 135:
                    return f"f{vk - 111}"
                elif 65 <= vk <= 90:
                    return chr(vk).lower()
                elif 48 <= vk <= 57:
                    return str(vk - 48)
                elif 96 <= vk <= 105:
                    return f"numpad_{vk - 96}"
                elif vk == 106:
                    return "numpad_multiply"
                elif vk == 107:
                    return "numpad_add"
                elif vk == 108:
                    return "numpad_separator"
                elif vk == 109:
                    return "numpad_subtract"
                elif vk == 110:
                    return "numpad_decimal"
                elif vk == 111:
                    return "numpad_divide"
                elif vk == 144:
                    return "num_lock"
                elif vk == 145:
                    return "scroll_lock"
                elif vk == 19:
                    return "pause"
                elif vk == 44:
                    return "print_screen"
                elif vk == 163:
                    return "insert"
                elif vk == 162:
                    return "delete"
                elif vk == 160:
                    return "home"
                elif vk == 167:
                    return "end"
                elif vk == 166:
                    return "page_up"
                elif vk == 189:
                    return "-"
                elif vk == 187:
                    return "="
                elif vk == 219:
                    return "["
                elif vk == 221:
                    return "]"
                elif vk == 220:
                    return "\\"
                elif vk == 192:
                    return "`"
                elif vk == 186:
                    return ";"
                elif vk == 222:
                    return "'"
                elif vk == 188:
                    return ","
                elif vk == 190:
                    return "."
                elif vk == 191:
                    return "/"
        except:
            return None

    def on_key_press(self, key):
        key_name = self.get_key_name(key)
        if key_name is None:
            return
        if key_name in self.pressed_keys and self.pressed_keys[key_name]:
            return
        self.pressed_keys[key_name] = True
        self.tracked_keys.add(key_name)
        self.update_daily_stats()
        today = self.get_today_str()
        self.stats["keyboard"]["total_count"] += 1
        self.stats["keyboard"]["daily"][today]["total"] += 1
        if key_name not in self.stats["keyboard"]["keys"]:
            self.stats["keyboard"]["keys"][key_name] = 0
        self.stats["keyboard"]["keys"][key_name] += 1
        if key_name not in self.stats["keyboard"]["daily"][today]["keys"]:
            self.stats["keyboard"]["daily"][today]["keys"][key_name] = 0
        self.stats["keyboard"]["daily"][today]["keys"][key_name] += 1
        self.animate_key_press(key_name)
        if (datetime.now() - self.last_update_time).total_seconds() > 0.016:
            self.update_gui()
            self.last_update_time = datetime.now()
        self.check_auto_save()

    def animate_key_press(self, key_name):
        if key_name not in self.key_buttons:
            return
        button = self.key_buttons[key_name]
        original_bg = button.cget("bg")
        original_highlight = button.cget("highlightbackground")
        def interpolate_color(start, end, factor):
            start = self.hex_to_rgb(start)
            end = self.hex_to_rgb(end)
            r = int(start[0] + (end[0] - start[0]) * factor)
            g = int(start[1] + (end[1] - start[1]) * factor)
            b = int(start[2] + (end[2] - start[2]) * factor)
            return f"#{r:02x}{g:02x}{b:02x}"
        def hex_to_rgb(hex_color):
            hex_color = hex_color.lstrip('#')
            return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
        def press_effect():
            for i in range(3):
                self.root.after(i * 10, lambda f=i * 0.3: button.config(
                    bg=interpolate_color(original_bg, "#1a1a1a", f),
                    highlightbackground=interpolate_color(original_highlight, "#444444", f)
                ))
        def glow_effect():
            for i in range(1, 6):
                self.root.after(30 + i * 15, lambda f=i * 0.2: button.config(
                    bg=interpolate_color("#1a1a1a", "#ffffff", f),
                    highlightbackground=interpolate_color("#444444", "#aaaaaa", f)
                ))
        def return_effect():
            for i in range(1, 4):
                self.root.after(120 + i * 30, lambda f=i * 0.3: button.config(
                    bg=interpolate_color("#ffffff", original_bg, f),
                    highlightbackground=interpolate_color("#aaaaaa", original_highlight, f)
                ))

        press_effect()
        glow_effect()
        return_effect()

    def hex_to_rgb(self, hex_color):
        hex_color = hex_color.lstrip('#')
        return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
    def on_key_release(self, key):
        key_name = self.get_key_name(key)
        if key_name is None:
            return
        if key_name in self.pressed_keys:
            self.pressed_keys[key_name] = False

    def on_mouse_click(self, x, y, button, pressed):
        if pressed:
            self.update_daily_stats()
            today = self.get_today_str()
            self.stats["mouse"]["total_count"] += 1
            self.stats["mouse"]["daily"][today]["total"] += 1
            if button == mouse.Button.left:
                self.stats["mouse"]["left_click"] += 1
                self.stats["mouse"]["daily"][today]["left_click"] += 1
            elif button == mouse.Button.right:
                self.stats["mouse"]["right_click"] += 1
                self.stats["mouse"]["daily"][today]["right_click"] += 1
            elif button == mouse.Button.middle:
                self.stats["mouse"]["middle_click"] += 1
                self.stats["mouse"]["daily"][today]["middle_click"] += 1
            if (datetime.now() - self.last_update_time).total_seconds() > 0.5:
                self.update_gui()
                self.last_update_time = datetime.now()
            self.check_auto_save()

    def on_mouse_scroll(self, x, y, dx, dy):
        self.update_daily_stats()
        today = self.get_today_str()
        self.stats["mouse"]["total_count"] += 1
        self.stats["mouse"]["daily"][today]["total"] += 1
        if dy > 0:
            self.stats["mouse"]["scroll_up"] += 1
            if "scroll_up" not in self.stats["mouse"]["daily"][today]:
                self.stats["mouse"]["daily"][today]["scroll_up"] = 0
            self.stats["mouse"]["daily"][today]["scroll_up"] += 1
        elif dy < 0:
            self.stats["mouse"]["scroll_down"] += 1
            if "scroll_down" not in self.stats["mouse"]["daily"][today]:
                self.stats["mouse"]["daily"][today]["scroll_down"] = 0
            self.stats["mouse"]["daily"][today]["scroll_down"] += 1
        if (datetime.now() - self.last_update_time).total_seconds() > 0.5:
            self.update_gui()
            self.last_update_time = datetime.now()
        self.check_auto_save()

    def on_mouse_move(self, x, y):
        current_time = time.time()
        if self.mouse_pos is not None:
            distance_pixels = math.sqrt((x - self.mouse_pos[0]) ** 2 + (y - self.mouse_pos[1]) ** 2)
            distance_meters = distance_pixels * self.pixel_to_meter
            self.total_distance += distance_meters
            self.movement_count += 1
            self.movement_times.append(current_time)
            self.stats["mouse"]["distance_meters"] += distance_meters
            self.stats["mouse"]["movements"] += 1
            self.update_daily_stats()
            today = self.get_today_str()
            self.stats["mouse"]["daily"][today]["distance_meters"] += distance_meters
            self.stats["mouse"]["daily"][today]["movements"] += 1

        self.mouse_pos = (x, y)

    def get_average_speed_mps(self):
        if len(self.movement_times) < 2:
            return 0
        total_time = self.movement_times[-1] - self.movement_times[0]
        if total_time == 0:
            return 0
        return self.total_distance / total_time

    def check_auto_save(self):
        if (datetime.now() - self.last_save_time).total_seconds() > 30:
            self.save_data()

    def create_gui(self):
        self.root = tk.Tk()
        self.root.title("Konstr's Key and Mouse Tracker 1.2")
        self.root.geometry("880x620")
        self.root.minsize(880, 620)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.withdraw()
        self.today_key_count_var = tk.StringVar(value="0")
        self.today_mouse_count_var = tk.StringVar(value="0")
        self.total_key_count_var = tk.StringVar(value="0")
        self.total_mouse_count_var = tk.StringVar(value="0")
        self.today_left_click_var = tk.StringVar(value="0")
        self.today_right_click_var = tk.StringVar(value="0")
        self.today_middle_click_var = tk.StringVar(value="0")
        self.today_scroll_up_var = tk.StringVar(value="0")
        self.today_scroll_down_var = tk.StringVar(value="0")
        self.today_distance_var = tk.StringVar(value="0.00")
        self.total_distance_var = tk.StringVar(value="0.00")
        self.avg_speed_var = tk.StringVar(value="0.00")
        self.running_time_var = tk.StringVar(value="00:00:00")
        self.last_save_var = tk.StringVar(value="Never")
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        general_tab = ttk.Frame(notebook)
        daily_tab = ttk.Frame(notebook)
        keyboard_tab = ttk.Frame(notebook)
        keys_tab = ttk.Frame(notebook)
        mouse_tab = ttk.Frame(notebook)
        notebook.add(general_tab, text="General")
        notebook.add(daily_tab, text="Daily")
        notebook.add(keyboard_tab, text="Keyboard")
        notebook.add(keys_tab, text="Keys")
        notebook.add(mouse_tab, text="Mouse")
        general_frame = ttk.LabelFrame(general_tab, text="Statistics")
        general_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        labels = [
            ("Running time:", self.running_time_var),
            ("Last save:", self.last_save_var),
            ("Total key presses:", self.total_key_count_var),
            ("Total mouse actions:", self.total_mouse_count_var),
            ("Today key presses:", self.today_key_count_var),
            ("Today mouse actions:", self.today_mouse_count_var),
            ("Today left clicks:", self.today_left_click_var),
            ("Today right clicks:", self.today_right_click_var),
            ("Today middle clicks:", self.today_middle_click_var),
            ("Today scroll up:", self.today_scroll_up_var),
            ("Today scroll down:", self.today_scroll_down_var),
            ("Today distance (m):", self.today_distance_var),
            ("Total distance (m):", self.total_distance_var),
            ("Average speed (m/s):", self.avg_speed_var)
        ]
        for i, (text, var) in enumerate(labels):
            ttk.Label(general_frame, text=text).grid(row=i, column=0, padx=5, pady=5, sticky=tk.W)
            ttk.Label(general_frame, textvariable=var).grid(row=i, column=1, padx=5, pady=5, sticky=tk.W)
        ttk.Button(general_frame, text="Save Statistics", command=self.save_data).grid(
            row=len(labels), column=0, columnspan=2, padx=5, pady=15)
        ttk.Button(general_frame, text="Delete Statistics", command=self.delete_statistics).grid(
            row=len(labels) + 1, column=0, columnspan=2, padx=5, pady=15)
        daily_frame = ttk.Frame(daily_tab)
        daily_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        columns = ("date", "keys", "mouse", "left_click", "right_click", "middle_click",
                   "scroll_up", "scroll_down", "distance")
        self.daily_tree = ttk.Treeview(daily_frame, columns=columns, show="headings")
        headings = [
            ("date", "Date", 100),
            ("keys", "Keyboard", 80),
            ("mouse", "Mouse Total", 80),
            ("left_click", "Left", 60),
            ("right_click", "Right", 60),
            ("middle_click", "Middle", 60),
            ("scroll_up", "Scroll Up", 70),
            ("scroll_down", "Scroll Down", 70),
            ("distance", "Distance (m)", 90)
        ]
        for col, text, width in headings:
            self.daily_tree.heading(col, text=text)
            self.daily_tree.column(col, width=width)
        scrollbar = ttk.Scrollbar(daily_frame, orient=tk.VERTICAL, command=self.daily_tree.yview)
        self.daily_tree.configure(yscroll=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.daily_tree.pack(fill=tk.BOTH, expand=True)
        self.create_keyboard_heatmap(keyboard_tab)
        self.create_keys_stats_view(keys_tab)
        self.create_mouse_stats_view(mouse_tab)
        self.update_gui()
        self.root.after(1000, self.update_running_time)

    def delete_statistics(self):
        if tk.messagebox.askyesno("Delete Statistics",
                                  "Are you sure you want to delete all statistics? This action cannot be undone."):
            self.reset_stats()
            self.save_data()
            self.update_gui()

    def reset_stats(self):
        """Сброс статистики до начального состояния"""
        self.stats = {
            "keyboard": {"total_count": 0, "keys": {}, "daily": {}},
            "mouse": {"total_count": 0, "left_click": 0, "right_click": 0, "middle_click": 0,
                      "scroll_up": 0, "scroll_down": 0, "distance_meters": 0, "movements": 0, "daily": {}}
        }
        self.save_data()
    def create_mouse_stats_view(self, parent):
        frame = ttk.LabelFrame(parent, text="Mouse Usage Statistics")
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        period_frame = ttk.Frame(frame)
        period_frame.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(period_frame, text="Period:").pack(side=tk.LEFT, padx=5)
        self.mouse_period_var = tk.StringVar(value="all")
        ttk.Radiobutton(period_frame, text="All Time", variable=self.mouse_period_var, value="all",
                        command=self.update_mouse_stats).pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(period_frame, text="Today", variable=self.mouse_period_var, value="today",
                        command=self.update_mouse_stats).pack(side=tk.LEFT, padx=5)
        stats_frame = ttk.Frame(frame)
        stats_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.mouse_total_var = tk.StringVar(value="0")
        self.mouse_left_var = tk.StringVar(value="0 (0%)")
        self.mouse_right_var = tk.StringVar(value="0 (0%)")
        self.mouse_middle_var = tk.StringVar(value="0 (0%)")
        self.mouse_scroll_up_var = tk.StringVar(value="0 (0%)")
        self.mouse_scroll_down_var = tk.StringVar(value="0 (0%)")
        self.mouse_distance_var = tk.StringVar(value="0.00 m")
        self.mouse_movements_var = tk.StringVar(value="0")
        labels = [
            ("Total mouse actions:", self.mouse_total_var),
            ("Left button:", self.mouse_left_var),
            ("Right button:", self.mouse_right_var),
            ("Middle button:", self.mouse_middle_var),
            ("Scroll up:", self.mouse_scroll_up_var),
            ("Scroll down:", self.mouse_scroll_down_var),
            ("Distance moved:", self.mouse_distance_var),
            ("Movement count:", self.mouse_movements_var)
        ]
        for i, (text, var) in enumerate(labels):
            ttk.Label(stats_frame, text=text).grid(row=i, column=0, padx=5, pady=5, sticky=tk.W)
            ttk.Label(stats_frame, textvariable=var).grid(row=i, column=1, padx=5, pady=5, sticky=tk.W)
        self.mouse_canvas = tk.Canvas(frame, width=500, height=200, bg="white")
        self.mouse_canvas.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    def update_mouse_stats(self):
        if self.mouse_period_var.get() == "all":
            total = self.stats["mouse"]["total_count"]
            left = self.stats["mouse"]["left_click"]
            right = self.stats["mouse"]["right_click"]
            middle = self.stats["mouse"]["middle_click"]
            scroll_up = self.stats["mouse"].get("scroll_up", 0)
            scroll_down = self.stats["mouse"].get("scroll_down", 0)
            distance = self.stats["mouse"].get("distance_meters", 0)
            movements = self.stats["mouse"].get("movements", 0)
        else:
            today = self.get_today_str()
            if today in self.stats["mouse"]["daily"]:
                mouse_data = self.stats["mouse"]["daily"][today]
                total = mouse_data.get("total", 0)
                left = mouse_data.get("left_click", 0)
                right = mouse_data.get("right_click", 0)
                middle = mouse_data.get("middle_click", 0)
                scroll_up = mouse_data.get("scroll_up", 0)
                scroll_down = mouse_data.get("scroll_down", 0)
                distance = mouse_data.get("distance_meters", 0)
                movements = mouse_data.get("movements", 0)
            else:
                total, left, right, middle, scroll_up, scroll_down, distance, movements = 0, 0, 0, 0, 0, 0, 0, 0
        self.mouse_total_var.set(str(total))
        self.mouse_left_var.set(f"{left} ({(left / total * 100):.1f}%)" if total > 0 else "0 (0%)")
        self.mouse_right_var.set(f"{right} ({(right / total * 100):.1f}%)" if total > 0 else "0 (0%)")
        self.mouse_middle_var.set(f"{middle} ({(middle / total * 100):.1f}%)" if total > 0 else "0 (0%)")
        self.mouse_scroll_up_var.set(f"{scroll_up} ({(scroll_up / total * 100):.1f}%)" if total > 0 else "0 (0%)")
        self.mouse_scroll_down_var.set(f"{scroll_down} ({(scroll_down / total * 100):.1f}%)" if total > 0 else "0 (0%)")
        self.mouse_distance_var.set(f"{distance:.2f} m")
        self.mouse_movements_var.set(str(movements))
        self.mouse_canvas.delete("all")
        if total > 0:
            colors = ["#ff6666", "#66ff66", "#6666ff", "#ffff66", "#ff66ff"]
            data = [
                ("Left", left, colors[0]),
                ("Right", right, colors[1]),
                ("Middle", middle, colors[2]),
                ("Scroll Up", scroll_up, colors[3]),
                ("Scroll Down", scroll_down, colors[4])
            ]
            data = sorted(data, key=lambda x: x[1], reverse=True)
            start_angle = 0
            for i, (label, value, color) in enumerate(data):
                if value > 0:
                    angle = 360 * (value / total)
                    self.mouse_canvas.create_arc(50, 50, 200, 200, start=start_angle, extent=angle,
                                                 fill=color, outline="white", width=1)
                    legend_x = 250
                    legend_y = 50 + i * 25
                    self.mouse_canvas.create_rectangle(legend_x, legend_y, legend_x + 15, legend_y + 15, fill=color)
                    self.mouse_canvas.create_text(legend_x + 80, legend_y + 7,
                                                  text=f"{label}: {value} ({(value / total * 100):.1f}%)")
                    start_angle += angle

    def get_heat_color(self, count, max_count):
        if max_count == 0:
            return "#f0f0f0"
        intensity = self.heatmap_settings['intensity']
        normalized = count / max_count * intensity
        normalized = min(1.0, normalized)
        color_scheme = self.heatmap_settings['color_scheme']
        if color_scheme == "red_green":
            hue = (1 - normalized) * 0.333
        elif color_scheme == "blue_yellow":
            hue = 0.666 - (normalized * 0.333)
        elif color_scheme == "purple_cyan":
            hue = 0.833 - (normalized * 0.333)
        else:  # grayscale
            gray = int(255 * (0.5 + normalized * 0.5))
            return f"#{gray:02x}{gray:02x}{gray:02x}"
        saturation = 0.95
        value = 0.9 - 0.3 * normalized
        r, g, b = self.hsv_to_rgb(hue, saturation, value)
        return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"

    def hsv_to_rgb(self, h, s, v):
        """Конвертация HSV в RGB с корректной обработкой"""
        h = h % 1.0
        i = int(h * 6)
        f = h * 6 - i
        p = v * (1 - s)
        q = v * (1 - f * s)
        t = v * (1 - (1 - f) * s)
        r, g, b = {
            0: (v, t, p),
            1: (q, v, p),
            2: (p, v, t),
            3: (p, q, v),
            4: (t, p, v),
            5: (v, p, q)
        }[i % 6]
        return (
            max(0, min(1, r)),
            max(0, min(1, g)),
            max(0, min(1, b))
        )

    def on_heatmap_setting_change(self, event=None):
        """Обработчик изменений настроек тепловой карты"""
        self.heatmap_settings.update({
            'color_scheme': self.color_scheme_var.get(),
            'intensity': self.intensity_var.get(),
            'show_percent': self.show_percent_var.get(),
            'show_count': self.show_count_var.get()
        })
        self.save_heatmap_settings()
        self.update_keyboard_heatmap()

    def create_keyboard_heatmap(self, parent):
        self.keyboard_frame = ttk.LabelFrame(parent, text="Keyboard Heatmap")
        self.keyboard_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.key_buttons = {}
        self.recreate_keyboard_layout()
        settings_frame = ttk.LabelFrame(parent, text="Настройки тепловой карты")
        settings_frame.pack(fill=tk.X, padx=10, pady=10)
        ttk.Label(settings_frame, text="Цветовая схема:").grid(row=0, column=0, padx=5, pady=5)
        self.color_scheme_var = tk.StringVar(value=self.heatmap_settings['color_scheme'])
        color_schemes = ttk.Combobox(settings_frame, textvariable=self.color_scheme_var,
                                     values=["red_green", "blue_yellow", "purple_cyan", "grayscale"])
        color_schemes.grid(row=0, column=1, padx=5, pady=5)
        color_schemes.bind("<<ComboboxSelected>>", self.on_heatmap_setting_change)
        ttk.Label(settings_frame, text="Интенсивность:").grid(row=1, column=0, padx=5, pady=5)
        self.intensity_var = tk.DoubleVar(value=self.heatmap_settings['intensity'])
        intensity_scale = ttk.Scale(settings_frame, from_=0.1, to=3.0,
                                    variable=self.intensity_var, command=self.on_heatmap_setting_change)
        intensity_scale.grid(row=1, column=1, padx=5, pady=5)
        self.show_percent_var = tk.BooleanVar(value=self.heatmap_settings['show_percent'])
        self.show_count_var = tk.BooleanVar(value=self.heatmap_settings['show_count'])
        ttk.Checkbutton(settings_frame, text="Показывать проценты",
                        variable=self.show_percent_var,
                        command=self.on_heatmap_setting_change).grid(
            row=2, column=0, padx=5, pady=5)
        ttk.Checkbutton(settings_frame, text="Показывать количество",
                        variable=self.show_count_var,
                        command=self.on_heatmap_setting_change).grid(
            row=2, column=1, padx=5, pady=5)

    def recreate_keyboard_layout(self):
        for widget in self.keyboard_frame.winfo_children():
            widget.destroy()
        self.key_buttons = {}
        key_grid = ttk.Frame(self.keyboard_frame)
        key_grid.pack(pady=5)
        self.key_rows = []
        for row_idx, row_name in enumerate(sorted(self.keyboard_layout.keys())):
            row_frame = ttk.Frame(key_grid)
            row_frame.grid(row=row_idx, column=0, sticky='w')
            self.key_rows.append(row_frame)
        self.key_positions = {}
        for row_idx, row_name in enumerate(sorted(self.keyboard_layout.keys())):
            row_keys = self.keyboard_layout[row_name]
            row_frame = self.key_rows[row_idx]
            if row_name == "row7" or row_name == "row8":
                numpad_frame = ttk.Frame(row_frame)
                numpad_frame.pack(side=tk.RIGHT, padx=5)
                for key in row_keys:
                    self.add_key_button(numpad_frame, key)
                continue
            for key in row_keys:
                if not key:
                    continue
                self.add_key_button(row_frame, key)

    def add_key_button(self, parent, key):
        display_name = self.display_names.get(key, key.upper())
        key_width = 4
        if key in ["backspace", "caps_lock", "shift_r", "num_lock", "numpad_enter"]:
            key_width = 10
        elif key in ["tab", "shift", "enter"]:
            key_width = {
                "tab": 8,
                "shift": 12,
                "enter": 12
            }.get(key, 10)
        elif key == "space":
            key_width = 45
        elif key == "\\":
            key_width = 7
        elif key.startswith("numpad"):
            key_width = 3 if key != "numpad_enter" else 4
        btn = tk.Button(
            parent,
            text=f"{display_name}\n0",
            width=key_width,
            height=2,
            relief=tk.RAISED,
            font=("Segoe UI", 9, "bold"),
            bd=2,
            borderwidth=3,
            highlightthickness=2,
            highlightbackground="#a0a0a0",
            activebackground="#d0d0d0",
            anchor="center",
            justify="center",
            command=partial(self.show_key_info, key)
        )
        btn.pack(side=tk.LEFT, padx=2, pady=2)
        self.key_buttons[key] = btn

    def reset_key_color(self, button, key):
        """Сброс цвета кнопки без изменения основного цвета тепловой карты"""
        if key not in self.tracked_keys:
            button.config(bg="#f0f0f0")

    def show_key_info(self, key):
        key_name = key
        count = self.stats["keyboard"]["keys"].get(key, 0)
        total = self.stats["keyboard"]["total_count"]
        percent = (count / total * 100) if total > 0 else 0
        info = f"{self.display_names.get(key, key)}\n"
        info += f"Total presses: {count}\n"
        info += f"Percentage: {percent:.2f}%"
        tk.messagebox.showinfo("Key Info", info)

    def create_keys_stats_view(self, parent):
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        columns = ("key", "count", "percent")
        self.keys_tree = ttk.Treeview(frame, columns=columns, show="headings")
        for col, text, width in [("key", "Key", 100), ("count", "Press Count", 150), ("percent", "Percentage", 150)]:
            self.keys_tree.heading(col, text=text)
            self.keys_tree.column(col, width=width)
        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.keys_tree.yview)
        self.keys_tree.configure(yscroll=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.keys_tree.pack(fill=tk.BOTH, expand=True)
        period_frame = ttk.Frame(parent)
        period_frame.pack(fill=tk.X, padx=10, pady=5)
        ttk.Label(period_frame, text="Period:").pack(side=tk.LEFT, padx=5)
        self.period_var = tk.StringVar(value="all")
        ttk.Radiobutton(period_frame, text="All Time", variable=self.period_var, value="all",
                        command=self.update_keys_tree).pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(period_frame, text="Today", variable=self.period_var, value="today",
                        command=self.update_keys_tree).pack(side=tk.LEFT, padx=5)

    def update_running_time(self):
        if self.root:
            running_time = datetime.now() - self.start_time
            hours, remainder = divmod(running_time.total_seconds(), 3600)
            minutes, seconds = divmod(remainder, 60)
            self.running_time_var.set(f"{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}")
            self.root.after(1000, self.update_running_time)

    def update_keyboard_heatmap(self):
        period = self.period_var.get()
        keys_stats = self.stats["keyboard"]["keys"] if period == "all" else self.stats["keyboard"]["daily"].get(
            self.get_today_str(), {}).get("keys", {})
        if period == "all":
            total_count = self.stats["keyboard"]["total_count"]
        else:
            total_count = sum(keys_stats.values())  # Сумма нажатий за сегодня
        max_count = max(keys_stats.values(), default=1)
        for key, button in self.key_buttons.items():
            base_key = key.split("_")[0].lower() if "_" in key else key.lower()
            count = keys_stats.get(base_key, 0)
            if count > 0:
                display_name = self.display_names.get(key, key.upper())
                text_lines = [display_name]
                if self.heatmap_settings['show_count']:
                    text_lines.append(f"{count}")
                if self.heatmap_settings['show_percent'] and total_count > 0:
                    percent = (count / total_count * 100)
                    text_lines.append(f"{percent:.1f}%")
                color = self.get_heat_color(count, max_count)
                text_color = "#000000" if count / max_count < 0.5 else "#ffffff"
                button.config(
                    text="\n".join(text_lines),
                    bg=color,
                    fg=text_color,
                    highlightbackground="#444444"
                )
            else:
                button.config(
                    text=f"{self.display_names.get(key, key.upper())}\n0",
                    bg="#f0f0f0",
                    fg="#888888",
                    highlightbackground="#cccccc"
                )

    def update_keys_tree(self):
        for item in self.keys_tree.get_children():
            self.keys_tree.delete(item)
        if self.period_var.get() == "all":
            keys_stats = self.stats["keyboard"]["keys"]
            total_count = self.stats["keyboard"]["total_count"]
        else:
            today = self.get_today_str()
            if today in self.stats["keyboard"]["daily"]:
                keys_stats = self.stats["keyboard"]["daily"][today].get("keys", {})
                total_count = self.stats["keyboard"]["daily"][today].get("total", 0)
            else:
                keys_stats, total_count = {}, 0
        key_counts = sorted([(k, v) for k, v in keys_stats.items()], key=lambda x: x[1], reverse=True)
        for key_name, count in key_counts:
            percent = (count / total_count * 100) if total_count > 0 else 0
            display_name = self.display_names.get(key_name, key_name.upper())
            self.keys_tree.insert("", tk.END, values=(display_name, count, f"{percent:.2f}%"))

    def update_gui(self):
        if not self.root or not self.root.winfo_exists():
            return
        self.update_daily_stats()
        today = self.get_today_str()
        self.last_save_var.set(self.last_save_time.strftime("%H:%M:%S"))
        self.total_key_count_var.set(str(self.stats["keyboard"]["total_count"]))
        self.total_mouse_count_var.set(str(self.stats["mouse"]["total_count"]))
        self.today_key_count_var.set(str(self.stats["keyboard"]["daily"].get(today, {}).get("total", 0)))
        today_mouse = self.stats["mouse"]["daily"].get(today, {"total": 0})
        self.today_mouse_count_var.set(str(today_mouse.get("total", 0)))
        self.today_left_click_var.set(str(today_mouse.get("left_click", 0)))
        self.today_right_click_var.set(str(today_mouse.get("right_click", 0)))
        self.today_middle_click_var.set(str(today_mouse.get("middle_click", 0)))
        self.today_scroll_up_var.set(str(today_mouse.get("scroll_up", 0)))
        self.today_scroll_down_var.set(str(today_mouse.get("scroll_down", 0)))
        self.today_distance_var.set(f"{today_mouse.get('distance_meters', 0):.2f}")
        self.total_distance_var.set(f"{self.stats['mouse'].get('distance_meters', 0):.2f}")
        self.avg_speed_var.set(f"{self.get_average_speed_mps():.2f}")
        for item in self.daily_tree.get_children():
            self.daily_tree.delete(item)
        all_dates = set(self.stats["keyboard"]["daily"].keys()) | set(self.stats["mouse"]["daily"].keys())
        for date in sorted(all_dates, reverse=True):
            key_count = self.stats["keyboard"]["daily"].get(date, {}).get("total", 0)
            mouse_data = self.stats["mouse"]["daily"].get(date, {})
            self.daily_tree.insert("", tk.END, values=(
                date,
                key_count,
                mouse_data.get("total", 0),
                mouse_data.get("left_click", 0),
                mouse_data.get("right_click", 0),
                mouse_data.get("middle_click", 0),
                mouse_data.get("scroll_up", 0),
                mouse_data.get("scroll_down", 0),
                f"{mouse_data.get('distance_meters', 0):.2f}"
            ))
        self.update_keyboard_heatmap()
        self.update_keys_tree()
        self.update_mouse_stats()
        self.root.title("Keypresses: " + str(self.stats["keyboard"]["total_count"]) + "                                                                         Konstr's Key and Mouse Tracker 1.2")

    def on_close(self):
        """Свернуть окно в трей вместо закрытия"""
        if hasattr(self, 'stats'):
            self.save_data()
        self.root.withdraw()  # Скрыть окно

    def start_listeners(self):
        keyboard_thread = threading.Thread(target=self.start_keyboard_listener)
        keyboard_thread.daemon = True
        keyboard_thread.start()
        mouse_thread = threading.Thread(target=self.start_mouse_listener)
        mouse_thread.daemon = True
        mouse_thread.start()

    def start_keyboard_listener(self):
        self.keyboard_listener = keyboard.Listener(
            on_press=self.on_key_press,
            on_release=self.on_key_release
        )
        self.keyboard_listener.start()
        self.keyboard_listener.join()

    def start_mouse_listener(self):
        self.mouse_listener = mouse.Listener(
            on_click=self.on_mouse_click,
            on_scroll=self.on_mouse_scroll,
            on_move=self.on_mouse_move
        )
        self.mouse_listener.start()
        self.mouse_listener.join()

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    app = KeyMouseTracker()
    app.run()
