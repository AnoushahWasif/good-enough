"""The one question every model gets. Changing it means asking every model again."""

import hashlib

from good_enough.weakness import OTHER

# Plain names, because the official ones are long and small models lose track of numbers and
# letters that stand for them.
NAMES = {
    "CWE-190": "integer overflow",
    "CWE-22": "path traversal",
    "CWE-295": "improper certificate validation",
    "CWE-306": "missing authentication",
    "CWE-352": "cross-site request forgery",
    "CWE-416": "use after free",
    "CWE-476": "null pointer dereference",
    "CWE-502": "unsafe deserialization",
    "CWE-601": "open redirect",
    "CWE-770": "no limit on resource use",
    "CWE-78": "OS command injection",
    "CWE-787": "out-of-bounds write",
    "CWE-79": "cross-site scripting",
    "CWE-125": "out-of-bounds read",
    "CWE-862": "missing authorization",
    "CWE-863": "incorrect authorization",
    "CWE-89": "SQL injection",
    "CWE-908": "use of uninitialized memory",
    "CWE-918": "server-side request forgery",
    "CWE-94": "code injection",
    OTHER: OTHER,
}
# By name, so that the order says nothing about which answer is common. "other" comes last.
CHOICES = [*sorted(n for n in NAMES.values() if n != OTHER), OTHER]

NONE_OF_THESE = f"{OTHER} (none of the above)"

INSTRUCTIONS = "\n".join(
    (
        "You label security reports. Name the one weakness that caused the hole.",
        "Choose from this list:",
        *(f"- {name}" for name in CHOICES[:-1]),
        f"- {NONE_OF_THESE}",
        "Answer with the name only.",
    )
)
VERSION = hashlib.sha256(INSTRUCTIONS.encode()).hexdigest()[:12]
