from collections import deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import combinations
from random import Random


def load_map(path):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not lines:
        raise ValueError("Файл карты пуст.")

    grid = []
    width = len(lines[0].split())

    for row_number, line in enumerate(lines, start=1):
        try:
            row = [int(value) for value in line.split()]
        except ValueError as error:
            raise ValueError(f"В строке {row_number} есть нецелое значение.") from error

        if len(row) != width:
            raise ValueError(f"В строке {row_number} должно быть {width} клеток.")
        if any(value not in range(5) for value in row):
            raise ValueError(f"В строке {row_number} допустимы только числа от 0 до 4.")
        grid.append(row)

    if len(grid) < 30 or width < 30:
        raise ValueError("Размер карты должен быть не меньше 30 × 30.")

    return grid


def find_cells(grid, target):
    return [
        (x, y)
        for y, row in enumerate(grid)
        for x, value in enumerate(row)
        if value == target
    ]


ACTIONS = {
    "w": (0, -1),
    "a": (-1, 0),
    "s": (0, 1),
    "d": (1, 0),
    ".": (0, 0),
}


# Проверка хода и обновление позиции и направления агента
def move_agent(grid, position, direction, action):
    x, y = position
    dx, dy = ACTIONS[action]
    next_x, next_y = x + dx, y + dy

    if not (0 <= next_y < len(grid) and 0 <= next_x < len(grid[0])):
        return None
    if grid[next_y][next_x] == 1:
        return None

    if (dx, dy) != (0, 0):
        direction = (dx, dy)

    return (next_x, next_y), direction


@dataclass
class Bot:
    position: tuple[int, int]
    steps_left: int
    direction: tuple[int, int] = (0, 0)
    must_reverse: bool = False


def step_bot(grid, position, direction, must_reverse, rng):
    moves = {}
    for action, offset in ACTIONS.items():
        if offset == (0, 0):
            continue
        movement = move_agent(grid, position, direction, action)
        if movement is not None:
            moves[offset] = movement[0]
    if not moves:
        return position, direction, False
    if direction == (0, 0):
        chosen = rng.choice(list(moves))
        return moves[chosen], chosen, False
    reverse = (-direction[0], -direction[1])
    if must_reverse and reverse in moves:
        return moves[reverse], reverse, False
    forward = [offset for offset in moves if offset != reverse]
    if not forward:
        return moves[reverse], reverse, False
    if len(forward) == 1:
        chosen = forward[0]
    else:
        if rng.random() < 0.10:
            return position, direction, True
        chosen = rng.choice(forward)
    return moves[chosen], chosen, False


def spawn_bots(bots, spawn_points, agent_position, next_id, probability, rng):
    occupied = {bot.position for bot in bots.values()}
    occupied.add(agent_position)
    for position in spawn_points:
        if position not in occupied and rng.random() < probability:
            bots[next_id] = Bot(position, rng.randint(15, 150))
            occupied.add(position)
            next_id += 1
    return next_id


def find_crashes(before, after):
    crashed = set()
    for first, second in combinations(before, 2):
        same_cell = after[first] == after[second]
        swapped_cells = (
            before[first] == after[second] and before[second] == after[first]
        )
        if same_cell or swapped_cells:
            crashed.update((first, second))
    return crashed


# Расчёт расстояний от клеток дороги до доставки
def build_distances(grid, destination):
    distances = {destination: 0}
    queue = deque([destination])

    while queue:
        position = queue.popleft()

        for action in ACTIONS:
            if action == ".":
                continue

            movement = move_agent(grid, position, (0, 0), action)
            if movement is None:
                continue

            neighbor, _ = movement
            if neighbor not in distances:
                distances[neighbor] = distances[position] + 1
                queue.append(neighbor)

    return distances


# Выбор хода агента в зависимости от стратегии
def choose_agent_move(grid, position, direction, must_reverse, strategy, distances, rng):
    moves = {}

    for action, offset in ACTIONS.items():
        if action == ".":
            continue

        movement = move_agent(grid, position, direction, action)
        if movement is not None:
            moves[offset] = movement[0]

    if not moves:
        return position, direction, False

    dx, dy = direction
    reverse = (-dx, -dy)

    if must_reverse and reverse in moves:
        return moves[reverse], reverse, False

    if strategy == "shortest":
        reachable = [offset for offset, cell in moves.items() if cell in distances]
        if not reachable:
            return position, direction, False
        chosen = min(reachable, key=lambda offset: distances[moves[offset]])
        return moves[chosen], chosen, False

    forward = [offset for offset in moves if offset != reverse]
    if not forward:
        return moves[reverse], reverse, False

    if len(forward) == 1:
        chosen = forward[0]
    elif strategy == "weighted" and reverse in moves:
        if rng.random() < 0.05:
            return position, direction, True

        turn_weights = {(-dy, dx): 40, direction: 30, (dy, -dx): 25}
        weights = [turn_weights[offset] for offset in forward]
        chosen = rng.choices(forward, weights=weights, k=1)[0]
    else:
        chosen = rng.choice(forward)

    return moves[chosen], chosen, False


# Настройка двух однопроцессных пулов: один для агента, второй для ботов
def create_worker_pool(grid, distances=None):
    return ProcessPoolExecutor(
        max_workers=1, initializer=initialize_worker, initargs=(grid, distances)
    )


# Карта и расстояния загружаются один раз при старте рабочего процесса
def initialize_worker(grid, distances):
    global worker_grid, worker_distances, worker_rng
    worker_grid = grid
    worker_distances = distances
    worker_rng = Random()


# Расчёт хода агента в отдельном процессе
def plan_agent_turn(position, direction, must_reverse, strategy, seed):
    if seed is not None:
        worker_rng.seed(seed)

    return choose_agent_move(
        worker_grid, position, direction, must_reverse, strategy, worker_distances, worker_rng
    )


# Создание ботов и расчёт их ходов в отдельном процессе
def plan_bot_turns(bots, spawn_points, agent_position, next_id, probability, seed):
    if seed is not None:
        worker_rng.seed(seed)

    next_id = spawn_bots(bots, spawn_points, agent_position, next_id, probability, worker_rng)
    moved_bots = {}

    for bot_id, bot in bots.items():
        position, direction, must_reverse = step_bot(
            worker_grid, bot.position, bot.direction, bot.must_reverse, worker_rng
        )
        moved_bots[bot_id] = Bot(
            position, bot.steps_left - 1, direction, must_reverse
        )

    return next_id, {bot_id: bot.position for bot_id, bot in bots.items()}, moved_bots


# Обработка всех рассчитанных ходов и столкновений
def resolve_iteration(agent_position, next_agent_position, bot_positions, moved_bots):
    before = {0: agent_position} | bot_positions
    after = {0: next_agent_position}
    after.update({bot_id: bot.position for bot_id, bot in moved_bots.items()})

    crashed = find_crashes(before, after)
    surviving_bots = {
        bot_id: bot
        for bot_id, bot in moved_bots.items()
        if bot_id not in crashed and bot.steps_left > 0
    }

    return surviving_bots, crashed


# Состояние эпизода и выполнение одной итерации
class Simulation:
    def __init__(
        self, start, destination, spawn_points, strategy,
        agent_pool, bot_pool, probability=0.02, max_steps=500, seed=42
    ):
        self.position = start
        self.destination = destination
        self.spawn_points = spawn_points
        self.strategy = strategy
        self.agent_pool = agent_pool
        self.bot_pool = bot_pool
        self.probability = probability
        self.max_steps = max_steps
        self.direction = (0, 0)
        self.must_reverse = False
        self.bots = {}
        self.next_id = 1
        self.step_count = 0
        self.result = None
        self.seed = seed

    # Расчёт ходов в двух процессах и обновление состояния
    def advance(self):
        if self.result is not None:
            return

        agent_seed = self.seed if self.step_count == 0 else None
        traffic_seed = self.seed + 1 if self.step_count == 0 else None
        agent_future = self.agent_pool.submit(
            plan_agent_turn, self.position, self.direction, self.must_reverse,
            self.strategy, agent_seed
        )
        bot_future = self.bot_pool.submit(
            plan_bot_turns, self.bots, self.spawn_points, self.position,
            self.next_id, self.probability, traffic_seed
        )

        next_position, self.direction, self.must_reverse = agent_future.result()
        self.next_id, bot_positions, moved_bots = bot_future.result()
        self.bots, crashed = resolve_iteration(
            self.position, next_position, bot_positions, moved_bots
        )
        self.position = next_position
        self.step_count += 1

        if 0 in crashed:
            self.result = "авария"
        elif self.position == self.destination:
            self.result = "доставка"
        elif self.step_count >= self.max_steps:
            self.result = "лимит шагов"


# Запуск эпизода без графического интерфейса
def run_simulation(
    start, destination, spawn_points, strategy,
    agent_pool, bot_pool, probability=0.02, max_steps=500, seed=42
):
    simulation = Simulation(
        start, destination, spawn_points, strategy,
        agent_pool, bot_pool, probability, max_steps, seed
    )
    while simulation.result is None:
        simulation.advance()
    return simulation.result, simulation.step_count

