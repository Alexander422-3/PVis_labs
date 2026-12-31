import asyncio
from random import Random

from aiohttp import web


# Для каждого API задаём задержку, вероятность ошибки и её HTTP-код.
SCENARIOS = {
    "a": {
        "api-1": (0.05, 0.0, 500),
        "api-2": (0.10, 0.0, 500),
        "api-3": (0.15, 0.0, 500),
    },
    "b": {
        "api-1": (0.05, 0.0, 500),
        "api-2": (4.00, 0.0, 500),
        "api-3": (0.15, 0.0, 500),
    },
    "c": {
        "api-1": (0.05, 0.0, 500),
        "api-2": (0.10, 0.35, 500),
        "api-3": (0.15, 0.45, 503),
    },
}

API_DATA = {
    "api-1": (
        "Погода",
        {"city": "Томск", "temperature_c": -12, "humidity_percent": 78},
    ),
    "api-2": (
        "Транспорт",
        {"route": "4", "stop": "Площадь Ленина", "next_arrival_min": 7},
    ),
    "api-3": (
        "Афиша",
        {"events": [{"title": "Выставка фотографий", "venue": "Городской музей"}]},
    ),
}


# Создание приложения с локальными эмуляторами API
def create_app(seed=None):
    rng = Random(seed)

    rng_by_api = {
        (scenario, api): Random(rng.getrandbits(64))
        for scenario, apis in SCENARIOS.items()
        for api in apis
    }

    # Эмуляция задержки и ответа конкретного API
    async def get_mock_response(request):
        scenario = request.match_info["scenario"].lower()
        api_name = request.match_info["api_name"]

        api_settings = SCENARIOS.get(scenario, {}).get(api_name)
        if api_settings is None:
            return web.json_response({"error": "Эмулятор не найден"}, status=404)

        delay, error_rate, error_status = api_settings
        await asyncio.sleep(delay)

        if error_rate > 0 and rng_by_api[scenario, api_name].random() < error_rate:
            return web.json_response(
                {"api": api_name, "error": "Смоделированный сбой"},
                status=error_status,
            )

        service_name, payload = API_DATA[api_name]
        return web.json_response({
            "api": api_name,
            "name": service_name,
            "scenario": scenario.upper(),
            "status": "ok",
            "data": payload,
        })

    app = web.Application()
    app.router.add_get("/mock/{scenario}/{api_name}", get_mock_response)
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host="127.0.0.1", port=8081)
