from pathlib import Path
from tkinter import Tk

from gui import SimulationWindow
from simulation import build_distances, create_worker_pool, find_cells, load_map


# Загрузка карты, проверка стартов и запуск окна
def main():
    project_dir = Path(__file__).resolve().parent
    map_path = project_dir / "photo" / "citymap.txt"

    try:
        grid = load_map(map_path)
        starts = find_cells(grid, 2)
        bot_spawns = find_cells(grid, 3)
        deliveries = find_cells(grid, 4)

        if len(starts) < 2:
            raise ValueError("На карте должно быть хотя бы два старта агента (2).")
        if not bot_spawns:
            raise ValueError("На карте нужна хотя бы одна точка выезда ботов (3).")
        if len(deliveries) != 1:
            raise ValueError("На карте должна быть ровно одна точка доставки (4).")

        destination = deliveries[0]
        distances = build_distances(grid, destination)
        unreachable = [start for start in starts if start not in distances]
        if unreachable:
            raise ValueError(f"До доставки нельзя доехать из стартов {unreachable}.")
    except (OSError, ValueError) as error:
        raise SystemExit(f"Ошибка загрузки карты: {error}") from None

    root = Tk()
    with create_worker_pool(grid, distances) as agent_pool, create_worker_pool(grid) as bot_pool:
        SimulationWindow(
            root, grid, starts, destination, bot_spawns, agent_pool, bot_pool,
            project_dir / "results"
        )
        root.mainloop()


if __name__ == "__main__":
    main()
