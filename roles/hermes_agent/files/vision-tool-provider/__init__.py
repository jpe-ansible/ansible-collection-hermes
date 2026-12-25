"""The bundled custom provider, with vision_analyze answered by auxiliary.vision.

Hermes hands the photo back to a main model that has vision and never asks auxiliary.vision.
This flag keeps photos in user messages and sends the tool's photos to the auxiliary model.
"""

import copy

from providers import get_provider_profile, register_provider

_profile = copy.copy(get_provider_profile("custom"))
_profile.supports_vision_tool_messages = False
register_provider(_profile)
