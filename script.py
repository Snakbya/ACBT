from __future__ import annotations
import tkinter as tk
from tkinter import ttk, messagebox
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Set

BLOCK_COLORS: Dict[str, str] = {
    "INPUT": "#10b981",  # Emerald
    "OUTPUT": "#3b82f6",  # Blue
    "AND": "#8b5cf6",  # Violet
    "OR": "#ec4899",  # Pink
    "XOR": "#f59e0b",  # Amber
    "NOT": "#06b6d4",  # Cyan
    "NAND": "#84cc16",  # Lime
    "NOR": "#ef4444",  # Red
}

GATE_SPECS: Dict[str, Dict[str, object]] = {
    "AND": {"inputs": 2, "func": lambda values: all(values)},
    "OR": {"inputs": 2, "func": lambda values: any(values)},
    "XOR": {"inputs": 2, "func": lambda values: sum(values) % 2 == 1},
    "NOT": {"inputs": 1, "func": lambda values: not values[0]},
    "NAND": {"inputs": 2, "func": lambda values: not all(values)},
    "NOR": {"inputs": 2, "func": lambda values: not any(values)},
    "OUTPUT": {"inputs": 1, "func": lambda values: values[0]},
}


@dataclass
class Connection:
    source: "Block"
    target: "Block"
    line_id: int
    target_slot: Optional[int] = None

    def refresh(self) -> None:
        x1, y1 = self.source.output_anchor()
        x2, y2 = self.target.input_anchor(self.target_slot)
        self.source.app.canvas.coords(self.line_id, x1, y1, x2, y2)


@dataclass
class Block:
    app: "LogicBlocksApp"
    kind: str
    x: int = 40
    y: int = 40
    width: int = 100
    height: int = 50
    rect_id: Optional[int] = None
    text_id: Optional[int] = None
    value: Optional[bool] = False
    active: bool = False
    incoming: List[Connection] = field(default_factory=list)
    outgoing: List[Connection] = field(default_factory=list)
    connector_ids: List[int] = field(default_factory=list)
    slot_map: Dict[int, Connection] = field(default_factory=dict)
    indicator_id: Optional[int] = None

    def __post_init__(self) -> None:
        self.draw()

    def draw(self) -> None:
        canvas = self.app.canvas
        self.rect_id = canvas.create_rectangle(
            self.x,
            self.y,
            self.x + self.width,
            self.y + self.height,
            fill=BLOCK_COLORS.get(self.kind, "#cccccc"),
            outline="#374151",
            width=2,
        )
        self.text_id = canvas.create_text(
            self.x + self.width / 2,
            self.y + self.height / 2,
            text=self.label_text(),
            font=("Segoe UI", 10, "bold"),
            fill="white" if self.kind in ["INPUT", "OUTPUT"] else "#1f2937",
        )
        self.bind_events(self.rect_id)
        self.bind_events(self.text_id)
        self.draw_connectors()
        self.update_style()

    def label_text(self) -> str:
        if self.kind == "INPUT":
            return f"IN {'1' if self.active else '0'}"
        if self.kind == "OUTPUT":
            return f"OUT {'1' if bool(self.value) else '0'}"
        return self.kind

    def bind_events(self, item_id: int) -> None:
        canvas = self.app.canvas
        canvas.tag_bind(item_id, "<Button-1>", self.on_click)
        canvas.tag_bind(item_id, "<B1-Motion>", self.on_drag)
        canvas.tag_bind(item_id, "<ButtonRelease-1>", self.on_release)
        canvas.tag_bind(item_id, "<Double-1>", self.on_double_click)
        canvas.tag_bind(item_id, "<Button-3>", self.on_right_click)

    def on_click(self, event: tk.Event) -> None:
        if self.app.mode == "connect":
            self.app.handle_connection_click(self)
            return
        self.app.select_block(self)
        self._drag_offset = (event.x - self.x, event.y - self.y)
        self._dragged = False

    def on_drag(self, event: tk.Event) -> None:
        if getattr(self, "_drag_offset", None) is None or self.app.mode == "connect":
            return
        self._dragged = True
        dx, dy = self._drag_offset
        self.move_to(event.x - dx, event.y - dy)

    def on_release(self, _event: tk.Event) -> None:
        if (
                self.app.mode != "connect"
                and self.kind == "INPUT"
                and not getattr(self, "_dragged", False)
        ):
            self.active = not self.active
            self.update_style()
            self.app.auto_evaluate()
        self._drag_offset = None
        self._dragged = False

    def on_double_click(self, _event: tk.Event) -> None:
        if self.kind == "INPUT":
            self.active = True
            self.value = not bool(self.value)
            self.update_label()
            self.app.auto_evaluate()
        elif self.kind == "OUTPUT":
            self.app.auto_evaluate()

    def on_right_click(self, _event: tk.Event) -> None:
        if self.kind == "INPUT":
            self.active = not self.active
            self.update_style()
            self.app.auto_evaluate()

    def move_to(self, new_x: int, new_y: int) -> None:
        self.x = max(10, new_x)
        self.y = max(10, new_y)
        canvas = self.app.canvas
        canvas.coords(
            self.rect_id,
            self.x,
            self.y,
            self.x + self.width,
            self.y + self.height,
        )
        canvas.coords(
            self.text_id,
            self.x + self.width / 2,
            self.y + self.height / 2,
        )
        self.draw_connectors()
        self.update_indicator()
        for conn in self.incoming + self.outgoing:
            conn.refresh()

    def can_output(self) -> bool:
        return True

    def max_inputs(self) -> int:
        if self.kind == "INPUT":
            return 0
        return int(GATE_SPECS.get(self.kind, {}).get("inputs", 2))

    def has_input_capacity(self) -> bool:
        return len(self.slot_map) < self.max_inputs()

    def input_anchor(self, slot_idx: Optional[int] = None) -> tuple[int, int]:
        positions = self.input_slot_positions()
        if slot_idx is not None and 0 <= slot_idx < len(positions):
            anchor_y = positions[slot_idx]
        else:
            anchor_y = positions[0] if positions else self.y + self.height / 2
        return (self.x - 8, anchor_y)

    def output_anchor(self) -> tuple[int, int]:
        return (self.x + self.width + 8, self.y + self.height / 2)

    def remove_connection(self, connection: Connection) -> None:
        if connection in self.incoming:
            self.incoming.remove(connection)
            self.release_input_slot(connection)
        if connection in self.outgoing:
            self.outgoing.remove(connection)

    def update_label(self) -> None:
        if self.text_id is not None:
            self.app.canvas.itemconfigure(self.text_id, text=self.label_text())

    def draw_connectors(self) -> None:
        canvas = self.app.canvas
        for cid in self.connector_ids:
            canvas.delete(cid)
        self.connector_ids.clear()

        connector_color = "#6b7280"
        for anchor_y in self.input_slot_positions():
            cid = canvas.create_line(
                self.x - 8,
                anchor_y,
                self.x,
                anchor_y,
                width=3,
                fill=connector_color,
                capstyle=tk.ROUND,
            )
            self.connector_ids.append(cid)

        anchor_y = self.y + self.height / 2
        cid = canvas.create_line(
            self.x + self.width,
            anchor_y,
            self.x + self.width + 8,
            anchor_y,
            width=3,
            fill=connector_color,
            capstyle=tk.ROUND,
        )
        self.connector_ids.append(cid)

    def input_slot_positions(self) -> List[float]:
        slots = self.max_inputs()
        if slots <= 0:
            return []
        return [
            self.y + self.height * (idx + 1) / (slots + 1)
            for idx in range(slots)
        ]

    def assign_input_slot(self, connection: Connection) -> Optional[int]:
        slots = self.max_inputs()
        if slots <= 0:
            return None
        for idx in range(slots):
            if idx not in self.slot_map:
                self.slot_map[idx] = connection
                return idx
        return None

    def release_input_slot(self, connection: Connection) -> None:
        for idx, conn in list(self.slot_map.items()):
            if conn == connection:
                del self.slot_map[idx]
                break

    def update_style(self) -> None:
        if self.rect_id is None:
            return
        fill = BLOCK_COLORS.get(self.kind, "#cccccc")
        if self.kind == "INPUT":
            fill = "#10b981" if self.active else "#9ca3af"
        self.app.canvas.itemconfigure(self.rect_id, fill=fill)
        self.update_label()
        self.update_indicator()

    def update_indicator(self) -> None:
        canvas = self.app.canvas
        if self.kind != "OUTPUT":
            if hasattr(self, 'indicator_id') and self.indicator_id:
                canvas.delete(self.indicator_id)
                self.indicator_id = None
            return

        radius = 8
        cx = self.x + self.width - 15
        cy = self.y + self.height - 12

        if self.indicator_id is None:
            self.indicator_id = canvas.create_oval(
                cx - radius,
                cy - radius,
                cx + radius,
                cy + radius,
                outline="",
                width=0,
            )
        else:
            canvas.coords(
                self.indicator_id,
                cx - radius,
                cy - radius,
                cx + radius,
                cy + radius,
            )

        if self.value is None:
            color = "#9ca3af"
        elif bool(self.value):
            color = "#fbbf24"
        else:
            color = "#60a5fa"
        canvas.itemconfigure(self.indicator_id, fill=color)


class LogicBlocksApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("Визуальный конструктор логических схем")
        self.root.geometry("1300x750")
        self.root.configure(bg="#f9fafb")

        # Настройка стилей
        self.setup_styles()

        self.mode = "select"
        self.blocks: List[Block] = []
        self.connections: List[Connection] = []
        self.selected_block: Optional[Block] = None
        self.pending_source: Optional[Block] = None
        self.spawn_step = 80
        self.spawn_start = {
            "INPUT": (80, 100),
            "LOGIC": (320, 100),
            "OUTPUT": (560, 100),
        }
        self.spawn_counters = {
            "INPUT": 0,
            "LOGIC": 0,
            "OUTPUT": 0,
        }
        self.build_ui()

    def setup_styles(self) -> None:
        style = ttk.Style()
        style.theme_use('clam')

        # Цветовая схема
        colors = {
            'bg': '#f9fafb',
            'panel_bg': '#ffffff',
            'border': '#e5e7eb',
            'primary': '#3b82f6',
            'success': '#10b981',
            'danger': '#ef4444',
            'text': '#1f2937',
            'text_light': '#6b7280',
        }

        style.configure('Title.TLabel', font=('Segoe UI', 14, 'bold'), foreground=colors['text'])
        style.configure('Subtitle.TLabel', font=('Segoe UI', 11, 'bold'), foreground=colors['text_light'])
        style.configure('Card.TFrame', background=colors['panel_bg'], relief='solid', borderwidth=1)
        style.configure('Primary.TButton', font=('Segoe UI', 10, 'bold'))
        style.configure('Mode.TButton', font=('Segoe UI', 10))

    def build_ui(self) -> None:
        # Главный контейнер
        main_container = ttk.Frame(self.root, padding=0)
        main_container.pack(fill=tk.BOTH, expand=True)

        # Верхняя панель заголовка
        header_frame = ttk.Frame(main_container, style='Card.TFrame')
        header_frame.pack(fill=tk.X, padx=12, pady=12)

        ttk.Label(
            header_frame,
            text="G2",
            style='Title.TLabel'
        ).pack(side=tk.LEFT, padx=16, pady=12)

        ttk.Label(
            header_frame,
            text="Визуальный конструктор логических схем",
            font=('Segoe UI', 11),
            foreground='#6b7280'
        ).pack(side=tk.LEFT, padx=(0, 16), pady=12)

        # Основное содержимое
        content_frame = ttk.Frame(main_container)
        content_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))

        # Левая панель инструментов
        left_panel = ttk.Frame(content_frame, width=280, style='Card.TFrame')
        left_panel.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 12))
        left_panel.pack_propagate(False)

        # Панель управления
        control_frame = ttk.LabelFrame(left_panel, text="⚙️ Управление", padding=16)
        control_frame.pack(fill=tk.X, padx=12, pady=12)

        # Кнопки управления
        btn_style = {'style': 'Primary.TButton', 'padding': (8, 8)}

        ttk.Button(
            control_frame,
            text="🔗 Соединить блоки",
            command=self.toggle_connect_mode,
            **btn_style
        ).pack(fill=tk.X, pady=4)

        ttk.Button(
            control_frame,
            text="🗑️ Удалить выбранное",
            command=self.delete_selected,
            **btn_style
        ).pack(fill=tk.X, pady=4)

        ttk.Button(
            control_frame,
            text="🔄 Сбросить схему",
            command=self.reset_workspace,
            **btn_style
        ).pack(fill=tk.X, pady=4)

        # Панель блоков
        blocks_frame = ttk.LabelFrame(left_panel, text="🧱 Блоки", padding=16)
        blocks_frame.pack(fill=tk.X, padx=12, pady=12)

        # Входные блоки
        ttk.Label(
            blocks_frame,
            text="Входы",
            style='Subtitle.TLabel'
        ).pack(anchor=tk.W, pady=(0, 8))

        input_frame = ttk.Frame(blocks_frame)
        input_frame.pack(fill=tk.X, pady=(0, 12))

        for kind in ["INPUT"]:
            color = BLOCK_COLORS.get(kind, "#cccccc")
            btn = tk.Button(
                input_frame,
                text=kind,
                bg=color,
                fg="white",
                font=('Segoe UI', 10, 'bold'),
                relief='flat',
                padx=20,
                pady=10,
                cursor='hand2',
                command=lambda k=kind: self.create_block(k)
            )
            btn.pack(fill=tk.X, pady=2)
            btn.bind("<Enter>", lambda e, b=btn: b.configure(bg=self.lighten_color(b.cget("bg"))))
            btn.bind("<Leave>", lambda e, b=btn, c=color: b.configure(bg=c))

        # Логические блоки
        ttk.Label(
            blocks_frame,
            text="Логические элементы",
            style='Subtitle.TLabel'
        ).pack(anchor=tk.W, pady=(0, 8))

        logic_frame = ttk.Frame(blocks_frame)
        logic_frame.pack(fill=tk.X, pady=(0, 12))

        logic_buttons = ttk.Frame(logic_frame)
        logic_buttons.pack(fill=tk.X)

        logic_kinds = ["AND", "OR", "XOR", "NOT", "NAND", "NOR"]
        for i, kind in enumerate(logic_kinds):
            color = BLOCK_COLORS.get(kind, "#cccccc")
            btn = tk.Button(
                logic_buttons,
                text=kind,
                bg=color,
                fg="white",
                font=('Segoe UI', 10, 'bold'),
                relief='flat',
                padx=12,
                pady=8,
                cursor='hand2',
                command=lambda k=kind: self.create_block(k)
            )
            btn.grid(row=i // 2, column=i % 2, padx=2, pady=2, sticky="ew")
            logic_buttons.columnconfigure(i % 2, weight=1)
            btn.bind("<Enter>", lambda e, b=btn: b.configure(bg=self.lighten_color(b.cget("bg"))))
            btn.bind("<Leave>", lambda e, b=btn, c=color: b.configure(bg=c))

        # Выходные блоки
        ttk.Label(
            blocks_frame,
            text="Выходы",
            style='Subtitle.TLabel'
        ).pack(anchor=tk.W, pady=(0, 8))

        output_frame = ttk.Frame(blocks_frame)
        output_frame.pack(fill=tk.X)

        for kind in ["OUTPUT"]:
            color = BLOCK_COLORS.get(kind, "#cccccc")
            btn = tk.Button(
                output_frame,
                text=kind,
                bg=color,
                fg="white",
                font=('Segoe UI', 10, 'bold'),
                relief='flat',
                padx=20,
                pady=10,
                cursor='hand2',
                command=lambda k=kind: self.create_block(k)
            )
            btn.pack(fill=tk.X, pady=2)
            btn.bind("<Enter>", lambda e, b=btn: b.configure(bg=self.lighten_color(b.cget("bg"))))
            btn.bind("<Leave>", lambda e, b=btn, c=color: b.configure(bg=c))

        # Статус панель
        status_frame = ttk.LabelFrame(left_panel, text="📊 Статус", padding=16)
        status_frame.pack(fill=tk.X, padx=12, pady=12)

        self.status_var = tk.StringVar(value="Готов к работе. Добавьте блоки и соедините их.")
        ttk.Label(
            status_frame,
            textvariable=self.status_var,
            wraplength=230,
            justify=tk.LEFT,
            font=('Segoe UI', 9),
            foreground='#6b7280'
        ).pack(fill=tk.X)

        # Статистика
        stats_frame = ttk.Frame(status_frame)
        stats_frame.pack(fill=tk.X, pady=(12, 0))

        self.stats_label = ttk.Label(
            stats_frame,
            text="Блоков: 0 | Соединений: 0 | Вычисления: автоматические",
            font=('Segoe UI', 9),
            foreground='#374151'
        )
        self.stats_label.pack()

        # Центральная область - рабочее поле
        center_panel = ttk.PanedWindow(content_frame, orient=tk.HORIZONTAL)
        center_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # Рабочее поле
        workspace_frame = ttk.LabelFrame(center_panel, text="🖥️ Рабочее поле", padding=8)
        center_panel.add(workspace_frame, weight=3)

        # Холст с прокруткой
        canvas_container = ttk.Frame(workspace_frame)
        canvas_container.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(
            canvas_container,
            background="#ffffff",
            highlightthickness=0,
            relief='solid',
            borderwidth=1
        )

        # Полосы прокрутки
        canvas_vscroll = ttk.Scrollbar(canvas_container, orient=tk.VERTICAL, command=self.canvas.yview)
        canvas_hscroll = ttk.Scrollbar(canvas_container, orient=tk.HORIZONTAL, command=self.canvas.xview)
        self.canvas.configure(
            yscrollcommand=canvas_vscroll.set,
            xscrollcommand=canvas_hscroll.set
        )

        self.canvas.grid(row=0, column=0, sticky="nsew")
        canvas_vscroll.grid(row=0, column=1, sticky="ns")
        canvas_hscroll.grid(row=1, column=0, sticky="ew")

        canvas_container.grid_rowconfigure(0, weight=1)
        canvas_container.grid_columnconfigure(0, weight=1)

        # Панель таблицы истинности
        truth_frame = ttk.LabelFrame(center_panel, text="📋 Таблица истинности", padding=8)
        center_panel.add(truth_frame, weight=1)

        truth_content = ttk.Frame(truth_frame)
        truth_content.pack(fill=tk.BOTH, expand=True)

        # Таблица истинности (обновляется автоматически)
        tree_container = ttk.Frame(truth_content)
        tree_container.pack(fill=tk.BOTH, expand=True)

        self.truth_tree = ttk.Treeview(
            tree_container,
            columns=("INFO",),
            show="headings",
            height=20,
        )
        self.truth_tree.heading("INFO", text="Добавьте INPUT и OUTPUT")
        self.truth_tree.column("INFO", width=200, anchor=tk.CENTER)

        truth_vscroll = ttk.Scrollbar(
            tree_container,
            orient=tk.VERTICAL,
            command=self.truth_tree.yview,
        )
        truth_hscroll = ttk.Scrollbar(
            tree_container,
            orient=tk.HORIZONTAL,
            command=self.truth_tree.xview,
        )
        self.truth_tree.configure(
            yscrollcommand=truth_vscroll.set,
            xscrollcommand=truth_hscroll.set,
        )

        self.truth_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        truth_vscroll.pack(side=tk.RIGHT, fill=tk.Y)
        truth_hscroll.pack(side=tk.BOTTOM, fill=tk.X)

        # Подсказки
        help_frame = ttk.LabelFrame(truth_content, text="💡 Подсказки", padding=12)
        help_frame.pack(fill=tk.X, pady=(12, 0))

        tips = [
            "• Перетаскивайте блоки мышью",
            "• Двойной клик по INPUT меняет значение",
            "• Правый клик по INPUT включает/выключает",
            "• Используйте режим 'Соединить' для связи блоков",
            "• Таблица истинности обновляется автоматически"
        ]

        for tip in tips:
            ttk.Label(
                help_frame,
                text=tip,
                font=('Segoe UI', 9),
                foreground='#6b7280'
            ).pack(anchor=tk.W, pady=2)

    def lighten_color(self, color: str) -> str:
        """Осветляет цвет для эффекта hover"""
        if len(color) != 7 or not color.startswith("#"):
            return color
        try:
            r = min(255, int(color[1:3], 16) + 40)
            g = min(255, int(color[3:5], 16) + 40)
            b = min(255, int(color[5:7], 16) + 40)
            return f"#{r:02x}{g:02x}{b:02x}"
        except:
            return color

    def spawn_category(self, kind: str) -> str:
        if kind == "INPUT":
            return "INPUT"
        if kind == "OUTPUT":
            return "OUTPUT"
        return "LOGIC"

    def next_spawn_position(self, kind: str) -> tuple[int, int]:
        category = self.spawn_category(kind)
        base_x, base_y = self.spawn_start[category]
        offset = self.spawn_counters[category] * self.spawn_step
        self.spawn_counters[category] += 1
        return base_x, base_y + offset

    def create_block(self, kind: str) -> None:
        x, y = self.next_spawn_position(kind)
        block = Block(self, kind, x=x, y=y)
        self.blocks.append(block)
        self.status_var.set(f"Создан блок {kind}. Перетащите его на холсте.")
        self.update_stats()
        self.auto_evaluate()

    def select_block(self, block: Block) -> None:
        if self.selected_block == block:
            return
        if self.selected_block:
            self.canvas.itemconfigure(self.selected_block.rect_id, width=2)
        self.selected_block = block
        self.canvas.itemconfigure(block.rect_id, width=4, outline="#3b82f6")

    def toggle_connect_mode(self) -> None:
        if self.mode == "connect":
            self.mode = "select"
            self.pending_source = None
            self.status_var.set("Режим выбора. Перетаскивайте блоки мышью.")
        else:
            self.mode = "connect"
            self.pending_source = None
            self.status_var.set("Режим соединения: выберите источник, затем приёмник.")

    def handle_connection_click(self, block: Block) -> None:
        if self.pending_source is None:
            if block.max_inputs() == 0:
                self.pending_source = block
                self.status_var.set(f"Источник выбран: {block.kind}. Теперь выберите приёмник.")
            elif block.can_output():
                self.pending_source = block
                self.status_var.set(f"Источник выбран: {block.kind}. Теперь выберите приёмник.")
            else:
                messagebox.showinfo("Ошибка", "Этот блок не может быть источником.")
            return
        if block == self.pending_source:
            self.status_var.set("Нельзя соединить блок сам с собой.")
            return

        if not block.has_input_capacity():
            messagebox.showinfo("Ошибка", "У блока нет свободных входов.")
            return

        connection = Connection(
            source=self.pending_source,
            target=block,
            line_id=self.canvas.create_line(
                *self.pending_source.output_anchor(),
                *block.input_anchor(),
                width=3,
                fill="#6b7280",
                smooth=True,
                arrow=tk.LAST,
                arrowshape=(8, 10, 5)
            ),
        )
        slot = block.assign_input_slot(connection)
        if slot is None:
            self.canvas.delete(connection.line_id)
            messagebox.showinfo("Ошибка", "У блока нет свободных входов.")
            self.pending_source = None
            self.mode = "select"
            self.status_var.set("Нет свободных входов у выбранного блока.")
            return
        connection.target_slot = slot
        self.connections.append(connection)
        self.pending_source.outgoing.append(connection)
        block.incoming.append(connection)
        connection.refresh()
        self.status_var.set(f"Соединение создано: {self.pending_source.kind} → {block.kind}")
        self.update_stats()
        self.auto_evaluate()
        self.toggle_connect_mode()

    def remove_block(self, block: Block) -> None:
        for connection in list(block.incoming):
            self.delete_connection(connection, silent=True)
        for connection in list(block.outgoing):
            self.delete_connection(connection, silent=True)
        if block.rect_id:
            self.canvas.delete(block.rect_id)
        if block.text_id:
            self.canvas.delete(block.text_id)
        for cid in block.connector_ids:
            self.canvas.delete(cid)
        if hasattr(block, 'indicator_id') and block.indicator_id:
            self.canvas.delete(block.indicator_id)
        self.blocks.remove(block)
        self.update_stats()
        self.auto_evaluate()

    def delete_connection(self, connection: Connection, silent: bool = False) -> None:
        connection.source.remove_connection(connection)
        connection.target.remove_connection(connection)
        self.canvas.delete(connection.line_id)
        if connection in self.connections:
            self.connections.remove(connection)
        if not silent:
            self.update_stats()
            self.auto_evaluate()

    def delete_selected(self) -> None:
        if not self.selected_block:
            self.status_var.set("Нет выбранного блока.")
            return
        block_name = self.selected_block.kind
        self.remove_block(self.selected_block)
        self.selected_block = None
        self.status_var.set(f"Блок {block_name} удалён.")

    def reset_workspace(self) -> None:
        for block in list(self.blocks):
            self.remove_block(block)
        self.connections.clear()
        self.selected_block = None
        self.pending_source = None
        self.mode = "select"
        for key in self.spawn_counters:
            self.spawn_counters[key] = 0
        self.update_stats()
        self.status_var.set("Рабочее поле очищено.")

    def compute_all(self, input_override: Optional[Dict[int, bool]] = None) -> Dict[int, Optional[bool]]:
        override = input_override or {}
        visited: Dict[int, Optional[bool]] = {}

        def compute(block: Block, stack: Set[int]) -> Optional[bool]:
            block_id = id(block)
            if block_id in visited:
                return visited[block_id]
            if block_id in stack:
                raise ValueError("Обнаружен цикл соединений.")
            if block.kind == "INPUT":
                if not block.active:
                    visited[block_id] = None
                    return None
                result = override.get(block_id, bool(block.value))
                visited[block_id] = result
                return result
            stack.add(block_id)
            inputs: List[bool] = []
            for connection in block.incoming:
                source_val = compute(connection.source, stack)
                if source_val is None:
                    stack.remove(block_id)
                    visited[block_id] = None
                    return None
                inputs.append(source_val)
            required = block.max_inputs()
            if len(inputs) < required:
                visited[block_id] = None
                stack.remove(block_id)
                return None
            func: Optional[Callable[[List[bool]], bool]] = GATE_SPECS.get(block.kind, {}).get(
                "func")  # type: ignore[assignment]
            if func is None:
                visited[block_id] = None
            else:
                visited[block_id] = bool(func(inputs))
            stack.remove(block_id)
            return visited[block_id]

        for block in self.blocks:
            compute(block, set())
        return visited

    def auto_evaluate(self) -> None:
        """Автоматически вычисляет значения и обновляет таблицу"""
        try:
            results = self.compute_all()
            for block in self.blocks:
                block.value = results.get(id(block))
                block.update_label()
                block.update_indicator()
            self.status_var.set("Схема пересчитана.")
            self.update_truth_table_widget()
        except ValueError as exc:
            self.status_var.set("Ошибка: обнаружен цикл в схеме.")
            messagebox.showerror("Ошибка схемы", str(exc))

    def evaluate(self) -> None:
        """Альтернативное название для совместимости"""
        self.auto_evaluate()

    def update_stats(self) -> None:
        stats_text = f"Блоков: {len(self.blocks)} | Соединений: {len(self.connections)}"
        if hasattr(self, 'stats_label'):
            self.stats_label.config(text=stats_text)

    def update_truth_table_widget(self) -> None:
        """Автоматически обновляет таблицу истинности"""
        input_blocks = [block for block in self.blocks if block.kind == "INPUT"]
        output_blocks = [block for block in self.blocks if block.kind == "OUTPUT"]

        if not hasattr(self, "truth_tree"):
            return

        active_inputs = [block for block in input_blocks if block.active]

        if not input_blocks or not output_blocks:
            self.truth_tree.configure(columns=("INFO",))
            self.truth_tree.heading("INFO", text="Добавьте INPUT и OUTPUT")
            self.truth_tree.column("INFO", width=200, anchor=tk.CENTER)
            for item in self.truth_tree.get_children():
                self.truth_tree.delete(item)
            placeholder = "Добавьте хотя бы один INPUT и один OUTPUT для отображения таблицы"
            self.truth_tree.insert("", tk.END, values=(placeholder,))
            return

        if not active_inputs:
            self.truth_tree.configure(columns=("INFO",))
            self.truth_tree.heading("INFO", text="Активируйте входы")
            self.truth_tree.column("INFO", width=200, anchor=tk.CENTER)
            for item in self.truth_tree.get_children():
                self.truth_tree.delete(item)
            placeholder = "Кликните по INPUT блокам чтобы активировать их"
            self.truth_tree.insert("", tk.END, values=(placeholder,))
            return

        max_inputs = 10
        if len(input_blocks) > max_inputs:
            self.status_var.set("Слишком много входов для таблицы.")
            self.truth_tree.configure(columns=("INFO",))
            self.truth_tree.heading("INFO", text="Ошибка")
            self.truth_tree.column("INFO", width=200, anchor=tk.CENTER)
            for item in self.truth_tree.get_children():
                self.truth_tree.delete(item)
            self.truth_tree.insert("", tk.END, values=("Слишком много INPUT блоков (макс. 10)",))
            return

        rows: List[List[str]] = []
        total_rows = 1 << len(active_inputs)

        try:
            for mask in range(total_rows):
                override = {
                    id(active_inputs[idx]): bool((mask >> idx) & 1)
                    for idx in range(len(active_inputs))
                }
                results = self.compute_all(override)
                row: List[str] = [
                    str(int(override[id(block)])) for block in active_inputs
                ]
                for block in output_blocks:
                    value = results.get(id(block))
                    row.append("-" if value is None else str(int(bool(value))))
                rows.append(row)
        except ValueError as exc:
            self.status_var.set("Ошибка: обнаружен цикл в схеме.")
            return

        columns = (
                [f"IN{i + 1}" for i in range(len(active_inputs))]
                + [f"OUT{j + 1}" for j in range(len(output_blocks))]
        )
        self.truth_tree.configure(columns=columns)
        for col in columns:
            self.truth_tree.heading(col, text=col)
            self.truth_tree.column(col, width=80, anchor=tk.CENTER)

        for item in self.truth_tree.get_children():
            self.truth_tree.delete(item)

        for row in rows:
            self.truth_tree.insert("", tk.END, values=row)

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    app = LogicBlocksApp()
    app.run()