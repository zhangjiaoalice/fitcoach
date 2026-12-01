"""
所有工具在这里import一遍，触发 register_tool
Loop 只要 import app.agent.tools 就能拿到所有工具
"""

from app.agent.tools import query_user_profile # noqa: F401
from app.agent.tools import query_diet_by_date # noqa: F401
from app.agent.tools import query_workout_by_date # noqa: F401
from app.agent.tools import query_weight_trend # noqa: F401
from app.agent.tools import log_diet # noqa: F401
from app.agent.tools import log_workout # noqa: F401
from app.agent.tools import log_weight # noqa: F401
from app.agent.tools import search_knowledge # noqa: F401
from app.agent.tools import log_water # noqa: F401
from app.agent.tools import web_search # noqa: F401
from app.agent.tools import generate_plan # noqa: F401