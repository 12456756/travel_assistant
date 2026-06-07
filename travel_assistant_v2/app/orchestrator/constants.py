
# DAG 节点 ID（唯一标识）
NODE_ATTRACTION = "trip_attraction"
NODE_WEATHER = "trip_weather"
NODE_HOTEL = "trip_hotel"
NODE_PLANNER = "trip_planner"

# 常用节点集合
PARALLEL_SOURCE_NODES = (
    NODE_ATTRACTION,
    NODE_WEATHER,
    NODE_HOTEL,
)

DEFAULT_TARGETS = (NODE_PLANNER,)