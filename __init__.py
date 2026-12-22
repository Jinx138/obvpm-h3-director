from .nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

WEB_DIRECTORY = "./web"

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]

from .refmod_context import NODE_CLASS_MAPPINGS as _ref_classes, NODE_DISPLAY_NAME_MAPPINGS as _ref_names
from .character_context import H3DirectorCharacterContext
from .context_prepare import H3DirectorContextPrepare, H3DirectorContextPrepareBundle
NODE_CLASS_MAPPINGS.update(_ref_classes)
NODE_DISPLAY_NAME_MAPPINGS.update(_ref_names)
NODE_CLASS_MAPPINGS.update(H3DirectorCharacterContext=H3DirectorCharacterContext, H3DirectorContextPrepare=H3DirectorContextPrepare, H3DirectorContextPrepareBundle=H3DirectorContextPrepareBundle)
NODE_DISPLAY_NAME_MAPPINGS.update(H3DirectorCharacterContext='H3 Director Character Context (obvpm)', H3DirectorContextPrepare='H3 Director Context Prepare', H3DirectorContextPrepareBundle='H3 Director Context Prepare · Bundle (obvpm)')

from .vision_budget import H3DirectorVisionBudget
NODE_CLASS_MAPPINGS["H3DirectorVisionBudget"] = H3DirectorVisionBudget
NODE_DISPLAY_NAME_MAPPINGS["H3DirectorVisionBudget"] = "H3 Director Vision Budget"

from .project_history import register_routes as _register_project_history_routes
_register_project_history_routes()
