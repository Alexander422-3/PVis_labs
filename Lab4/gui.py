from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from queue import Empty, SimpleQueue
from threading import Event
import tkinter as tk
from tkinter import ttk

from experiments import STRATEGIES, collect_statistics
from simulation import Simulation


STRATEGY_CHOICES = {label: key for key, label in STRATEGIES.items()}
CELL_SIZE = 15
TICK_MS = 140
CELL_COLORS = {0: "#dce6f1", 1: "#25354b", 2: "#8dcdb6", 3: "#edc480", 4: "#ed9cc0"}
AGENT_COLOR = "#24e59a"
BOT_COLOR = "#ff951f"


# Окно управления и визуализации симуляции
class SimulationWindow:
    def __init__(self, root, grid, starts, destination, spawn_points, agent_pool, bot_pool, results_dir):
        self.root = root
        self.grid = grid
        self.starts = starts
        self.destination = destination
        self.spawn_points = spawn_points
        self.agent_pool = agent_pool
        self.bot_pool = bot_pool
        self.results_dir = results_dir
        self.frames = []
        self.statistics_executor = ThreadPoolExecutor(max_workers=1)
        self.statistics_future = None
        self.statistics_timer = None
        self.statistics_cancel = Event()
        self.statistics_progress = SimpleQueue()
        self.simulation = None
        self.timer = None
        self.running = False

        self.start_choice = tk.StringVar()
        self.strategy_choice = tk.StringVar(value="По кратчайшему пути")
        self.probability = tk.StringVar(value="0.02")
        self.status = tk.StringVar()
        self.counters = tk.StringVar()

        root.title("Доставка груза · Томск")
        content = ttk.Frame(root, padding=16)
        content.grid(sticky="nsew")
        ttk.Label(content, text="Дорожная сеть Томска", font=("Segoe UI", 19, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )

        self.canvas = tk.Canvas(
            content, width=len(grid[0]) * CELL_SIZE, height=len(grid) * CELL_SIZE,
            background=CELL_COLORS[1], highlightthickness=0
        )
        self.canvas.grid(row=1, column=0, sticky="nw")

        controls = ttk.Frame(content, padding=(18, 0, 0, 0))
        controls.grid(row=1, column=1, sticky="nw")

        ttk.Label(controls, text="Старт агента").grid(row=0, column=0, sticky="w")
        options = [f"Старт {index}  ({x}, {y})" for index, (x, y) in enumerate(starts, 1)]
        self.start_box = ttk.Combobox(
            controls, textvariable=self.start_choice, values=options, state="readonly", width=23
        )
        self.start_box.current(0)
        self.start_box.grid(row=1, column=0, sticky="ew", pady=(4, 12))
        self.start_box.bind("<<ComboboxSelected>>", self.preview_start)

        ttk.Label(controls, text="Стратегия").grid(row=2, column=0, sticky="w")
        self.strategy_box = ttk.Combobox(
            controls, textvariable=self.strategy_choice, values=tuple(STRATEGY_CHOICES),
            state="readonly", width=23
        )
        self.strategy_box.grid(row=3, column=0, sticky="ew", pady=(4, 12))

        ttk.Label(controls, text="Вероятность выезда бота").grid(row=4, column=0, sticky="w")
        self.probability_entry = ttk.Entry(controls, textvariable=self.probability, width=23)
        self.probability_entry.grid(row=5, column=0, sticky="ew", pady=(4, 16))

        self.start_button = ttk.Button(controls, text="Запустить", command=self.start)
        self.start_button.grid(row=6, column=0, sticky="ew", pady=(0, 5))
        self.pause_button = ttk.Button(controls, text="Пауза", command=self.pause)
        self.pause_button.grid(row=7, column=0, sticky="ew", pady=(0, 5))
        self.reset_button = ttk.Button(controls, text="Сбросить", command=self.reset)
        self.reset_button.grid(row=8, column=0, sticky="ew", pady=(0, 12))

        self.frames_button = ttk.Button(
            controls, text="Сохранить кадры", command=self.save_frames
        )
        self.frames_button.grid(row=9, column=0, sticky="ew", pady=(0, 5))
        self.statistics_button = ttk.Button(
            controls, text="Собрать статистику", command=self.start_statistics
        )
        self.statistics_button.grid(row=10, column=0, sticky="ew", pady=(0, 12))
        ttk.Label(controls, textvariable=self.counters).grid(row=11, column=0, sticky="w")
        ttk.Label(controls, textvariable=self.status, wraplength=198).grid(
            row=12, column=0, sticky="w", pady=(5, 14)
        )

        legend = (
            ("Агент", AGENT_COLOR), ("Бот", BOT_COLOR),
            ("Старт", CELL_COLORS[2]), ("Выезд ботов", CELL_COLORS[3]),
            ("Доставка", CELL_COLORS[4]),
        )
        for row, (label, color) in enumerate(legend, 13):
            item = ttk.Frame(controls)
            item.grid(row=row, column=0, sticky="w", pady=2)
            tk.Canvas(item, width=12, height=12, background=color, highlightthickness=0).pack(
                side="left", padx=(0, 6)
            )
            ttk.Label(item, text=label).pack(side="left")

        self.draw_map()
        self.reset()
        root.protocol("WM_DELETE_WINDOW", self.close)

    # Отрисовка неподвижной сетки
    def draw_map(self):
        for y, row in enumerate(self.grid):
            for x, value in enumerate(row):
                left, top = x * CELL_SIZE, y * CELL_SIZE
                self.canvas.create_rectangle(
                    left, top, left + CELL_SIZE, top + CELL_SIZE,
                    fill=CELL_COLORS[value], outline="#3b4d63", width=1
                )

    # Отрисовка агента и ботов
    def draw_vehicles(self, position, bots, agent_crashed=False):
        self.canvas.delete("vehicles")

        for bot in bots.values():
            self.draw_vehicle(bot.position, BOT_COLOR)

        if not agent_crashed:
            self.draw_vehicle(position, AGENT_COLOR, agent=True)

    # Отрисовка одной машины внутри клетки
    def draw_vehicle(self, position, color, agent=False):
        x, y = position
        center_x = x * CELL_SIZE + CELL_SIZE / 2
        center_y = y * CELL_SIZE + CELL_SIZE / 2
        radius = CELL_SIZE / 2 - 0.5
        style = dict(fill=color, outline="#111827", width=2, tags="vehicles")

        if agent:
            self.canvas.create_polygon(
                center_x, center_y - radius,
                center_x + radius, center_y,
                center_x, center_y + radius,
                center_x - radius, center_y,
                **style
            )
        else:
            self.canvas.create_oval(
                center_x - radius, center_y - radius,
                center_x + radius, center_y + radius,
                **style
            )

    # Предпросмотр стартовой позиции
    def preview_start(self, _event=None):
        if self.simulation is None:
            self.draw_vehicles(self.starts[self.start_box.current()], {})

    # Создание или возобновление эпизода
    def start(self):
        if self.running or self.statistics_future is not None:
            return

        if self.simulation is None or self.simulation.result is not None:
            try:
                probability = float(self.probability.get().replace(",", "."))
                if not 0 <= probability <= 1:
                    raise ValueError
            except ValueError:
                self.status.set("Введите вероятность от 0 до 1.")
                return

            self.simulation = Simulation(
                self.starts[self.start_box.current()], self.destination,
                self.spawn_points, STRATEGY_CHOICES[self.strategy_choice.get()],
                self.agent_pool, self.bot_pool, probability=probability
            )
            self.draw_vehicles(self.simulation.position, self.simulation.bots)
            self.counters.set("Шагов: 0 · Ботов: 0")
            self.frames = [(self.simulation.position, ())]

        self.running = True
        self.status.set("В пути")
        self.configure_controls(settings_enabled=False)
        self.timer = self.root.after(TICK_MS, self.tick)

    # Выполнение шага и обновление окна
    def tick(self):
        self.timer = None
        if not self.running:
            return

        simulation = self.simulation
        simulation.advance()
        self.draw_vehicles(
            simulation.position, simulation.bots, agent_crashed=simulation.result == "авария"
        )
        self.frames.append((
            None if simulation.result == "авария" else simulation.position,
            tuple(bot.position for bot in simulation.bots.values()),
        ))
        self.counters.set(f"Шагов: {simulation.step_count} · Ботов: {len(simulation.bots)}")

        if simulation.result is not None:
            messages = {
                "доставка": "Груз доставлен",
                "авария": "Агент попал в аварию",
                "лимит шагов": "Достигнут лимит шагов",
            }
            self.running = False
            self.status.set(messages[simulation.result])
            self.configure_controls(settings_enabled=True)
        else:
            self.timer = self.root.after(TICK_MS, self.tick)

    # Остановка таймера с сохранением эпизода
    def pause(self):
        self.running = False
        self.cancel_timer()
        self.status.set("Пауза")
        self.configure_controls(settings_enabled=False)

    # Возврат к выбранной стартовой клетке
    def reset(self):
        self.frames = []
        self.running = False
        self.cancel_timer()
        self.simulation = None
        self.counters.set("Шагов: 0 · Ботов: 0")
        self.status.set("Готово к запуску")
        self.configure_controls(settings_enabled=True)
        self.preview_start()

    # Настройка доступности параметров и кнопок
    def configure_controls(self, settings_enabled):
        busy = self.statistics_future is not None
        self.start_box.configure(state="readonly" if settings_enabled else "disabled")
        self.strategy_box.configure(state="readonly" if settings_enabled else "disabled")
        self.probability_entry.configure(state="normal" if settings_enabled else "disabled")
        paused = self.simulation is not None and not self.running and self.simulation.result is None
        self.start_button.configure(
            state="disabled" if self.running or busy else "normal",
            text="Продолжить" if paused else "Запустить"
        )
        self.pause_button.configure(state="normal" if self.running else "disabled")
        self.reset_button.configure(state="disabled" if busy else "normal")
        self.statistics_button.configure(state="disabled" if self.running or busy else "normal")
        self.frames_button.configure(
            state="normal" if len(self.frames) > 1 and not self.running and not busy else "disabled"
        )

    # Фоновый запуск серий. Tkinter продолжает обрабатывать события окна.
    def start_statistics(self):
        if self.running or self.statistics_future is not None:
            return

        self.statistics_cancel.clear()
        self.statistics_future = self.statistics_executor.submit(
            collect_statistics, self.grid, self.starts, self.destination,
            self.spawn_points, self.results_dir, self.statistics_progress, self.statistics_cancel
        )
        self.configure_controls(settings_enabled=False)
        self.status.set("Запуск серии эпизодов…")
        self.statistics_timer = self.root.after(120, self.poll_statistics)

    # Чтение прогресса и результата в главном потоке Tkinter
    def poll_statistics(self):
        self.statistics_timer = None
        try:
            while True:
                completed, total = self.statistics_progress.get_nowait()
                self.status.set(f"Сбор статистики: {completed} из {total}")
        except Empty:
            pass

        if not self.statistics_future.done():
            self.statistics_timer = self.root.after(120, self.poll_statistics)
            return

        try:
            folder = self.statistics_future.result()
            self.status.set(f"CSV и TXT сохранены в results/{folder.name}")
        except Exception as error:
            self.status.set(f"Ошибка сбора статистики: {error}")
        finally:
            self.statistics_future = None
            self.configure_controls(
                settings_enabled=self.simulation is None or self.simulation.result is not None
            )

    # Сохранение прогона по кадрам от начального состояния до последней итерации
    def save_frames(self):
        if len(self.frames) < 2:
            return

        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
        folder = self.results_dir / f"frames_{stamp}"
        try:
            folder.mkdir(parents=True, exist_ok=False)
            image = tk.PhotoImage(master=self.root, width=len(self.grid[0]), height=len(self.grid))
            base = [[CELL_COLORS[value] for value in row] for row in self.grid]
            for index, (agent, bots) in enumerate(self.frames):
                pixels = [row.copy() for row in base]
                for x, y in bots:
                    pixels[y][x] = BOT_COLOR
                if agent is not None:
                    x, y = agent
                    pixels[y][x] = AGENT_COLOR
                image.put(" ".join("{" + " ".join(row) + "}" for row in pixels))
                image.zoom(12).write(str(folder / f"frame_{index:04d}.png"), format="png")
        except (OSError, tk.TclError) as error:
            self.status.set(f"Ошибка сохранения кадров: {error}")
            return

        self.status.set(f"Кадров: {len(self.frames)}. Папка results/{folder.name}")

    # Отмена запланированной итерации
    def cancel_timer(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None

    # Закрытие окна с остановкой таймера
    def close(self):
        self.cancel_timer()
        self.statistics_cancel.set()
        if self.statistics_timer is not None:
            self.root.after_cancel(self.statistics_timer)
        self.statistics_executor.shutdown(wait=True, cancel_futures=True)
        self.root.destroy()

