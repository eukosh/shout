"""What Meta's platforms share: the Graph transport and Meta's error codes."""

from ..core import redact

# Facebook tokens start EAA, Instagram's IG and Threads' TH; long enough that no word matches.
redact.token_shape(r"\b(?:EAA[A-Za-z0-9]{20,}|(?:IG|TH)[A-Za-z0-9]{38,})\b")
