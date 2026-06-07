from __future__ import annotations

import time

from ..app.schemas import TripRequest
from ..app.orchestrator.pipeline import TravelAssistantPipeline


def main() -> None:

    pipeline = TravelAssistantPipeline()

    request = TripRequest(
        user_id='hr_1',
        session_id='2026_06_22',
        city="杭州",
        start_date="2026-06-26",
        end_date="2026-06-28",
        travel_days=3,
        transportation="地铁+步行",
        accommodation="经济型",
        preferences=["历史文化", "美食"],
        free_text_input="希望安排步行友好的动线",
    )

    result = pipeline.run(request)
    print(result['planner_parsed'])


if __name__ == "__main__":
    main()
